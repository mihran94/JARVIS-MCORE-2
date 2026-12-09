"""Calling one MCP tool through the ordinary owner path.

An MCP call is not a side door. It becomes a typed action, the policy engine decides
it, a consequential call waits for an exact single-use owner approval, the broker
dispatches it, and a decision object and an audit trail are left behind.

The two layers answer different questions and both must agree:

* the **MCP host** decides what the call *is*: the tool is registered, its schema is
  valid, its description is data and not an instruction, no argument carries a
  credential, and an R3 tool is refused;
* the **broker** decides whether the call may *run*: the action is typed, the policy
  gateway accepts it, and a consequential action has an unused, hash-matching owner
  approval.

The MCP host never talks to a server on its own account: the only way to reach one is
through the gateway, and the only way to reach the gateway is through the broker.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, create_model

from ..core.clock import now
from ..core.errors import Refused, ToolFailed
from ..core.hashing import digest
from ..core.ids import new_id
from ..storage.mapping import dumps, row_to_proposal
from ..tasks.models import ActionProposal, ActionStatus, EvidenceRecord, TaskStatus
from ..tasks.orchestrator import PLAN_TTL_SECONDS
from ..tasks.state import assert_transition
from ..tools.base import Tool, ToolContext, ToolOutcome, ToolSpec
from .client import McpClient
from .gateway import McpToolGateway
from .models import McpCallRequest, McpServerSpec, McpToolSpec
from .owner import McpOwnerService, McpServerStore
from .registry import McpRegistry
from .validate import is_credential_argument

#: The JSON Schema types the host understands, mapped to the typed argument model.
_JSON_TYPES: dict[str, Any] = {
    'string': str,
    'integer': int,
    'number': int | float,
    'boolean': bool,
    'object': dict[str, Any],
    'array': list[Any],
}


def build_args_model(schema: Mapping[str, Any]) -> type[BaseModel]:
    """The typed argument model for one MCP tool.

    The published schema decides the type of every declared argument. Arguments the
    schema does not declare are still accepted here, because the MCP host - not the
    broker - is the authority on which arguments a tool takes and which of them look
    like a credential; refusing them here would hide that decision from the audit
    trail. Strict mode keeps every value exactly as the owner passed it, so the call
    that was approved is the call that runs.
    """
    properties = schema.get('properties') if isinstance(schema, Mapping) else None
    fields: dict[str, Any] = {}
    if isinstance(properties, Mapping):
        for name, definition in properties.items():
            if not isinstance(name, str) or not name.isidentifier() or name.startswith('_'):
                continue
            kind = definition.get('type') if isinstance(definition, Mapping) else None
            annotation = _JSON_TYPES.get(str(kind), Any)
            fields[name] = (annotation | None, None)
    try:
        return create_model(
            'McpToolArguments',
            __config__=ConfigDict(extra='allow', strict=True),
            **fields,
        )
    except Exception:  # noqa: BLE001 - a hostile property name must not break the host
        return create_model(
            'McpToolArguments',
            __config__=ConfigDict(extra='allow', strict=True),
        )


@dataclass
class _ApprovalBinding:
    """The approval the call runs under, once the action is known."""

    action_id: str = ''
    action_hash: str = ''
    arguments: dict[str, Any] = field(default_factory=dict)

    def bind(self, proposal: ActionProposal, arguments: Mapping[str, Any]) -> None:
        """Point the binding at one exact, approved action."""
        self.action_id = proposal.action_id
        self.action_hash = proposal.action_hash
        self.arguments = dict(arguments)


class McpBackedTool(Tool):
    """A typed tool that runs one MCP tool through the MCP gateway.

    The tool does not talk to the server: it asks the gateway, and the gateway decides
    and records. A refused decision is raised, so the broker records the refusal with
    the reason the host gave.
    """

    def __init__(
        self,
        *,
        server: McpServerSpec,
        tool: McpToolSpec,
        gateway: McpToolGateway,
        owner_id: str = 'local-owner',
    ) -> None:
        self.server = server
        self.tool = tool
        self.gateway = gateway
        self.owner_id = owner_id
        self.spec = ToolSpec(
            tool_id=f'mcp.{tool.tool_id}',
            version=tool.version,
            title=f'MCP tool {tool.name} on server {server.server_id}',
            risk=tool.risk,
            effects=tool.effects,
            args_model=build_args_model(tool.input_schema),
            idempotent=False,
            writes_file=False,
        )

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        """Run the tool. The gateway decides first and refuses on its own."""
        ctx.check_deadline()
        payload = args.model_dump(exclude_unset=True)
        result = self.gateway.call(self.tool.tool_id, payload, actor=self.owner_id)
        decision = result.decision
        if not decision.allowed:
            raise Refused(f'The MCP call was refused: {decision.reason}', code=decision.reason)
        return ToolOutcome(
            output={
                'mcp_decision': {
                    'tool_id': decision.tool_id,
                    'server_id': decision.server_id,
                    'outcome': decision.outcome,
                    'reason': decision.reason,
                    'risk': decision.risk.value if decision.risk else None,
                    'effects': list(decision.effects),
                    'arguments_hash': decision.arguments_hash,
                    'decided_at': decision.decided_at,
                },
                'mcp_output': result.output,
            },
            evidence=[
                EvidenceRecord(
                    evidence_id=new_id('evd'),
                    action_id=ctx.action_id,
                    kind='mcp_tool_call',
                    source=self.tool.tool_id,
                    observed_at=now(),
                    ref=None,
                    checksum=None,
                    verifier=f'{self.spec.tool_id}/{self.spec.version}',
                    result='pass',
                    detail=f'{decision.outcome}: {decision.reason}',
                )
            ],
            cost=0.0,
        )


class McpCallService:
    """Run one MCP tool call the way every other tool call runs.

    The application object is passed in rather than imported: the application already
    imports this package, and the services it needs - the database, the audit log, the
    policy engine, the approval service, the broker and the orchestrator - are the
    ordinary ones.
    """

    def __init__(
        self,
        *,
        app: Any,
        store: McpServerStore,
        owner_id: str = 'local-owner',
        timeout: float = 15.0,
    ) -> None:
        self.app = app
        self.store = store
        self.owner_id = owner_id
        self.timeout = timeout

    # ---------------------------------------------------------------------- call
    def call(
        self,
        server_id: str,
        tool_name: str,
        arguments: Mapping[str, Any] | None = None,
        *,
        approve: str | None = None,
    ) -> dict[str, Any]:
        """Call one tool of one enabled server and return the report."""
        payload = dict(arguments or {})
        # A credential is refused here, before the call is written anywhere: the
        # arguments of an action are stored in the database, so a token that reached
        # this point would end up in a record.
        for name in payload:
            if is_credential_argument(name):
                raise Refused(
                    f'Refused: the argument {name!r} looks like a credential and is never sent to a server',
                    code='mcp_credential_forwarding_refused',
                )
        owner = McpOwnerService(self.store, owner_id=self.owner_id)
        registry = owner.registry()
        if not registry.known(server_id):
            raise Refused(
                f'MCP server is not allow-listed: {server_id!r}', code='mcp_server_not_allowlisted'
            )
        server = registry.spec(server_id)
        if not server.enabled:
            raise Refused(f'MCP server is disabled: {server_id!r}', code='mcp_server_not_enabled')

        client = McpClient(server, timeout=self.timeout)
        try:
            try:
                client.initialize()
                registry.refresh(client)
            except ToolFailed as exc:
                raise Refused(
                    f'The MCP server could not be reached: {exc.message}', code=exc.code
                ) from exc
            tool = self._resolve_tool(registry, server_id, tool_name)
            return self._dispatch(
                server=server,
                registry=registry,
                client=client,
                tool=tool,
                arguments=payload,
                approve=approve,
            )
        finally:
            client.close()

    @staticmethod
    def _resolve_tool(registry: McpRegistry, server_id: str, tool_name: str) -> McpToolSpec:
        """The tool to call, with the host's refusal reason when it was refused."""
        tool_id = f'{server_id}.{tool_name}'
        for rejected in registry.rejected_tools:
            if rejected.get('tool_id') == tool_id:
                reason = str(rejected.get('reason') or 'mcp_tool_refused')
                raise Refused(f'The MCP tool {tool_id!r} was refused by the host: {reason}', code=reason)
        try:
            return registry.tool(tool_id)
        except Refused as exc:
            raise Refused(f'Unknown MCP tool: {tool_id!r}', code='mcp_unknown_tool') from exc

    # ------------------------------------------------------------------ dispatch
    def _dispatch(
        self,
        *,
        server: McpServerSpec,
        registry: McpRegistry,
        client: McpClient,
        tool: McpToolSpec,
        arguments: dict[str, Any],
        approve: str | None,
    ) -> dict[str, Any]:
        """Turn the call into a typed action and let the ordinary path run it."""
        app = self.app
        ts = now()
        binding = _ApprovalBinding()
        gateway = McpToolGateway(
            registry,
            db=app.db,
            audit=app.audit,
            owner_id=self.owner_id,
            clients={server.server_id: client},
            approver=self._approver(binding),
        )
        adapter = McpBackedTool(
            server=server,
            tool=tool,
            gateway=gateway,
            owner_id=self.owner_id,
        )
        if not app.registry.known(adapter.spec.tool_id):
            app.registry.register(adapter)

        task_id = new_id('tsk')
        proposal = ActionProposal(
            action_id=new_id('act'),
            task_id=task_id,
            seq=1,
            tool_id=adapter.spec.tool_id,
            tool_version=adapter.spec.version,
            typed_args=arguments,
            risk=adapter.spec.risk,
            target=None,
            effects=tuple(adapter.spec.effects),
            estimated_cost=0.0,
            idempotency_key=digest(
                {
                    'task_id': task_id,
                    'seq': 1,
                    'tool_id': adapter.spec.tool_id,
                    'typed_args': arguments,
                }
            ),
            expires_at=ts + PLAN_TTL_SECONDS,
        )
        proposal.action_hash = proposal.compute_hash()

        decision = app.policy.evaluate(proposal, stopped=app.repos.is_stopped(), ts=ts)
        if decision.denied:
            app.audit.append(
                event='mcp.policy_denied',
                actor=self.owner_id,
                action_id=proposal.action_id,
                decision='deny',
                reason=decision.reason,
                metadata={'tool_id': proposal.tool_id, 'risk': proposal.risk.value},
            )
            raise Refused(f'Policy denied the MCP call: {decision.reason}', code=decision.reason)

        if decision.needs_approval:
            return self._await_approval(proposal, arguments, approve=approve, binding=binding)

        self._store(proposal, ts, ActionStatus.APPROVED, reason=decision.reason)
        self._transition(proposal.task_id, TaskStatus.PLANNED)
        self._transition(proposal.task_id, TaskStatus.QUEUED)
        binding.bind(proposal, arguments)
        return self._run(proposal)

    def _await_approval(
        self,
        proposal: ActionProposal,
        arguments: dict[str, Any],
        *,
        approve: str | None,
        binding: _ApprovalBinding,
    ) -> dict[str, Any]:
        """Hold the call until the owner presents the exact action hash."""
        if approve is None:
            self._store(proposal, now(), ActionStatus.PROPOSED, reason='mcp_owner_approval_required')
            self._transition(proposal.task_id, TaskStatus.PLANNED)
            self._transition(proposal.task_id, TaskStatus.WAITING_APPROVAL)
            self.app.audit.append(
                event='mcp.approval_required',
                actor=self.owner_id,
                task_id=proposal.task_id,
                action_id=proposal.action_id,
                decision='require_approval',
                reason='mcp_owner_approval_required',
                metadata={'tool_id': proposal.tool_id, 'risk': proposal.risk.value},
            )
            return {
                'outcome': 'approval_required',
                'server_id': proposal.tool_id.split('.')[1] if '.' in proposal.tool_id else '',
                'tool_id': proposal.tool_id,
                'task_id': proposal.task_id,
                'action_id': proposal.action_id,
                'action_hash': proposal.action_hash,
                'risk': proposal.risk.value,
                'reason': 'mcp_owner_approval_required',
                'next': (
                    'Present the exact action hash to run this call: '
                    f'jarvis mcp call ... --approve {proposal.action_hash}'
                ),
            }

        pending = self._find_pending(proposal, arguments, approve)
        if pending is None:
            raise Refused(
                'There is no MCP call waiting for an approval; run the call again without --approve',
                code='mcp_no_pending_approval',
            )
        if pending.tool_version != proposal.tool_version or pending.risk is not proposal.risk:
            raise Refused(
                'The MCP server changed since the approval was requested; run the call again',
                code='mcp_approval_stale',
            )
        # The approval service checks the hash in constant time and refuses anything
        # that is not the exact pending action.
        self.app.approvals.approve(
            action=pending,
            presented_hash=approve,
            owner_id=self.owner_id,
            scope='mcp_call',
            ts=now(),
        )
        self._transition(pending.task_id, TaskStatus.QUEUED)
        binding.bind(pending, arguments)
        return self._run(pending)

    def _find_pending(
        self,
        proposal: ActionProposal,
        arguments: Mapping[str, Any],
        approve: str | None = None,
    ) -> ActionProposal | None:
        """The pending action for exactly this tool and these arguments.

        The action whose hash the owner presented wins, so an owner who asked for two
        calls approves the one they mean. When the presented hash matches nothing, the
        newest pending call is returned and the approval service reports the mismatch.
        """
        ts = now()
        rows = self.app.db.query(
            'SELECT a.* FROM actions a JOIN tasks t ON t.task_id = a.task_id '
            'WHERE a.tool_id = ? AND a.status = ? AND t.status IN (?, ?) '
            'ORDER BY a.created_at DESC, a.rowid DESC',
            (
                proposal.tool_id,
                ActionStatus.PROPOSED.value,
                TaskStatus.WAITING_APPROVAL.value,
                TaskStatus.PLANNED.value,
            ),
        )
        newest: ActionProposal | None = None
        for row in rows:
            candidate = row_to_proposal(row)
            if candidate.typed_args != dict(arguments) or candidate.expires_at <= ts:
                continue
            if approve is not None and candidate.action_hash == approve:
                return candidate
            if newest is None:
                newest = candidate
        return newest

    # ------------------------------------------------------------------- records
    def _store(self, proposal: ActionProposal, ts: float, status: ActionStatus, *, reason: str) -> None:
        """Write the task and the action, and record why the action sits where it does."""
        limits = self.app.orchestrator.limits
        with self.app.repos.db.tx():
            self.app.repos.insert_task(
                task_id=proposal.task_id,
                owner_id=self.owner_id,
                locale='en',
                goal=f'MCP call {proposal.tool_id}',
                source='cli',
                status=TaskStatus.RECEIVED.value,
                plan_version=1,
                plan_hash=None,
                provider_id='mcp',
                limits=dumps(limits.model_dump()),
                error_code=None,
                error_detail=None,
                created_at=ts,
                updated_at=ts,
            )
            self.app.repos.insert_action(
                action_id=proposal.action_id,
                task_id=proposal.task_id,
                seq=proposal.seq,
                tool_id=proposal.tool_id,
                tool_version=proposal.tool_version,
                typed_args=dumps(proposal.typed_args),
                risk=proposal.risk.value,
                target=proposal.target,
                effects=dumps(list(proposal.effects)),
                estimated_cost=proposal.estimated_cost,
                idempotency_key=proposal.idempotency_key,
                expires_at=proposal.expires_at,
                action_hash=proposal.action_hash,
                status=status.value,
                created_at=ts,
                updated_at=ts,
            )
            self.app.audit.append(
                event='task_received',
                actor=self.owner_id,
                task_id=proposal.task_id,
                metadata={'source': 'mcp', 'tool_id': proposal.tool_id},
            )
            self.app.audit.append(
                event='policy_decision',
                actor='policy',
                task_id=proposal.task_id,
                action_id=proposal.action_id,
                decision='require_approval' if status is ActionStatus.PROPOSED else 'allow',
                reason=reason,
                metadata={'tool_id': proposal.tool_id, 'risk': proposal.risk.value},
            )

    def _transition(self, task_id: str, target: TaskStatus) -> None:
        """Move the task on, refusing an illegal transition."""
        current = TaskStatus(self.app.repos.get_task(task_id)['status'])
        assert_transition(current, target)
        with self.app.repos.db.tx():
            self.app.repos.update_task(task_id, ts=now(), status=target.value)

    # --------------------------------------------------------------------- run
    def _approver(self, binding: _ApprovalBinding):
        """The approval check the MCP gateway asks for a consequential tool.

        It answers yes only when the ordinary approval service holds an unused,
        hash-matching approval for exactly this action and exactly these arguments.
        """

        def approver(request: McpCallRequest) -> bool:
            if not binding.action_id:
                return False
            expected = digest({'tool_id': request.tool_id, 'arguments': binding.arguments})
            if request.arguments_hash != expected:
                return False
            rows = self.app.repos.approvals_for_action(binding.action_id)
            return any(
                row['action_hash'] == binding.action_hash
                and row['decision'] == 'approved'
                and row['consumed_at'] is not None
                for row in rows
            )

        return approver

    def _run(self, proposal: ActionProposal) -> dict[str, Any]:
        """Dispatch the approved action through the ordinary broker."""
        result = self.app.orchestrator.run(proposal.task_id)
        action = next(
            (item for item in result.get('actions', []) if item['action_id'] == proposal.action_id),
            None,
        )
        recorded = (action or {}).get('result') or {}
        output = recorded.get('output') or {}
        decision = output.get('mcp_decision') or {}
        return {
            'outcome': 'succeeded' if recorded.get('status') == 'succeeded' else 'refused',
            'server_id': decision.get('server_id', ''),
            'tool_id': proposal.tool_id,
            'task_id': proposal.task_id,
            'action_id': proposal.action_id,
            'status': recorded.get('status'),
            'error_code': recorded.get('error_code'),
            'decision': decision,
            'output': output.get('mcp_output') or {},
        }


__all__ = ['McpBackedTool', 'McpCallService', 'build_args_model']
