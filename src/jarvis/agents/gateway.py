"""The central permission and tool gateway.

Every side effect an agent could cause goes through this one object. The rules are
enforced here, in application code, at the moment of the request:

1. The agent must be registered, and a read-only agent may only read.
2. A request must name a pinned tool the agent is scoped for. The registry and
   typed arguments, never the caller, determine its risk, effects and target.
3. A side effect needs an owner approval bound to the exact immutable intent,
   is unexpired and has not been used before.
4. **An agent may never approve anything.** An approval whose approver is an
   agent, or whose approver is the requesting agent, is refused. The owner is the
   only approver.

The gateway never performs an effect itself. It delegates to the injected
executor, which is expected to be the ordinary tool broker, so the same policy
gateway, approval service and audit log apply.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import RLock
from typing import Any, Protocol

from pydantic import ValidationError

from ..core.clock import now
from ..core.errors import JarvisError, Refused
from ..core.hashing import digest
from ..core.ids import new_id
from ..core.paths import safe_new_file
from ..policy.registry import ToolRegistry
from ..tasks.models import RiskLevel
from .models import AgentSpec, GatewayApproval, GatewayDecision, GatewayRequest

#: How long an owner approval stays usable.
DEFAULT_APPROVAL_TTL = 300.0
#: How many side effects one gateway may let through in total.
DEFAULT_MAX_SIDE_EFFECTS = 32


class AuditSink(Protocol):
    """The append-only audit log, used as it is and never re-implemented."""

    def append(
        self,
        *,
        event: str,
        actor: str = 'system',
        task_id: str | None = None,
        action_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int: ...


class PermissionGateway:
    """The only path from an agent to a side effect."""

    def __init__(
        self,
        *,
        owner_id: str = 'local-owner',
        executor: Callable[[GatewayRequest], dict[str, Any]] | None = None,
        registry: ToolRegistry | None = None,
        workspace: Path | None = None,
        stopped: Callable[[], bool] | None = None,
        stop_marker: Callable[[], int] | None = None,
        audit: AuditSink | None = None,
        max_side_effects: int = DEFAULT_MAX_SIDE_EFFECTS,
        approval_ttl: float = DEFAULT_APPROVAL_TTL,
        clock: Callable[[], float] = now,
    ) -> None:
        if executor is not None and registry is None:
            raise ValueError('An agent executor requires the pinned tool registry')
        self.owner_id = owner_id
        self._executor = executor
        self._registry = registry
        self._workspace = workspace
        self._stopped = stopped
        self._stop_marker = stop_marker
        self._lock = RLock()
        self.audit = audit
        self.max_side_effects = int(max_side_effects)
        self.approval_ttl = float(approval_ttl)
        self.clock = clock
        self._agents: dict[str, AgentSpec] = {}
        self._approvals: dict[str, GatewayApproval] = {}
        self._approved_intents: dict[str, tuple[str, int | None]] = {}
        self._side_effects = 0

    # ------------------------------------------------------------------- registry
    def register_agent(self, spec: AgentSpec) -> AgentSpec:
        """Register an agent. The registry is the gateway's scope list."""
        with self._lock:
            self._agents[spec.agent_id] = spec
        return spec

    def agents(self) -> dict[str, AgentSpec]:
        """Every registered agent."""
        with self._lock:
            return dict(self._agents)

    def is_agent(self, identity: str) -> bool:
        """True when the identity belongs to a registered agent."""
        with self._lock:
            return identity in self._agents

    # ------------------------------------------------------------------ approvals
    def approve(self, request: GatewayRequest, *, approver: str) -> GatewayApproval:
        """Record an owner approval for one exact action.

        Raises Refused when the approver is not the owner, and in particular when
        the approver is an agent: **an agent cannot approve its own action, and
        no agent can approve another agent's action either.**
        """
        request = request.model_copy(deep=True)
        if approver == request.agent_id:
            raise Refused(
                'an agent cannot approve its own action',
                code='agent_cannot_approve_own_action',
            )
        if self.is_agent(approver):
            raise Refused(
                'an agent cannot approve another agent action',
                code='agent_to_agent_approval_refused',
            )
        if approver != self.owner_id:
            raise Refused('only the owner may approve an agent action', code='only_the_owner_may_approve')
        marker = self._current_stop_marker()
        if self._interrupted(marker):
            raise Refused('Emergency Stop blocks agent approvals', code='emergency_stopped')

        stamp = self.clock()
        approval = GatewayApproval(
            approval_id=new_id('gap'),
            request_id=request.request_id,
            action_hash=request.action_hash,
            approved_by=approver,
            created_at=stamp,
            expires_at=stamp + self.approval_ttl,
        )
        with self._lock:
            self._approvals[approval.approval_id] = approval
            self._approved_intents[approval.approval_id] = (self._intent_key(request), marker)
        self._audit(
            'agent_action_approved',
            actor=approver,
            action_id=request.request_id,
            decision='allow',
            reason='owner_approval',
            metadata={'agent_id': request.agent_id, 'tool_id': request.tool_id, 'risk': request.risk.value},
        )
        return approval.model_copy()

    def approvals(self) -> list[GatewayApproval]:
        """Every approval the gateway has issued."""
        with self._lock:
            return [approval.model_copy() for approval in self._approvals.values()]

    # ------------------------------------------------------------------- requests
    def submit(self, request: GatewayRequest) -> GatewayDecision:
        """Decide one agent request, and execute it when it is allowed.

        A refusal is always explicit: the reason names the rule that stopped it.
        """
        request = request.model_copy(deep=True)
        marker = self._current_stop_marker()
        if self._interrupted(marker):
            return self._decide(request, False, 'emergency_stopped')
        spec = self.agents().get(request.agent_id)
        if spec is None:
            return self._decide(request, False, 'unknown_agent')

        original = request
        if self._registry is not None:
            request, reason = self._normalize(request, spec)
            if reason:
                return self._decide(request, False, reason, result={'reason': reason})

        if request.risk is RiskLevel.R0:
            if request.tool_id not in spec.allowed_scopes:
                return self._decide(request, False, 'scope_not_granted')
            if self._interrupted(marker):
                return self._decide(request, False, 'emergency_stopped')
            # A read is delegated to the same executor, so it still goes through the policy
            # gateway, the tool broker and the audit log. It never touches the side-effect
            # budget, because a read is not a side effect.
            read_result: dict[str, Any] = {}
            read_executed = False
            if self._executor is not None:
                read_result = self._executor(request)
                read_executed = (
                    bool(read_result.get('executed', True)) if isinstance(read_result, dict) else True
                )
            return self._decide(
                request,
                True,
                'read_only_within_scope',
                executed=read_executed,
                result=read_result,
            )

        if spec.read_only:
            return self._decide(request, False, 'agent_is_read_only')

        if request.approved_by is not None:
            if request.approved_by == request.agent_id:
                return self._decide(request, False, 'agent_cannot_approve_own_action')
            if self.is_agent(request.approved_by):
                return self._decide(request, False, 'agent_to_agent_approval_refused')

        reason = self._consume_approval(original, marker)
        if reason:
            return self._decide(request, False, reason)

        result: dict[str, Any] = {}
        executed = False
        if self._executor is not None:
            if self._interrupted(marker):
                return self._decide(request, False, 'emergency_stopped')
            result = self._executor(request)
            # An executor may legitimately only *queue* work, for example because the
            # broker still needs the owner's exact approval. It must be able to say so:
            # claiming an effect that did not happen would be a lie in the audit trail.
            executed = bool(result.get('executed', True)) if isinstance(result, dict) else True
        return self._decide(request, True, 'owner_approved', executed=executed, result=result)

    # ------------------------------------------------------------------- internals
    @staticmethod
    def _intent_key(request: GatewayRequest) -> str:
        return digest(request.model_dump(exclude={'approval_id', 'approved_by'}))

    def _current_stop_marker(self) -> int | None:
        return self._stop_marker() if self._stop_marker is not None else None

    def _interrupted(self, marker: int | None) -> bool:
        return ((self._stopped is not None and self._stopped())
                or self._current_stop_marker() != marker)

    def _consume_approval(self, request: GatewayRequest, current_marker: int | None) -> str | None:
        """Check and consume an approval atomically, before leaving for the broker."""
        with self._lock:
            approval = self._approvals.get(request.approval_id or '')
            stamp = self.clock()
            if approval is None:
                return 'approval_required'
            if approval.consumed_at is not None:
                return 'approval_already_used'
            if approval.expires_at <= stamp:
                return 'approval_expired'
            intent, approved_marker = self._approved_intents[approval.approval_id]
            if approved_marker != current_marker or self._interrupted(current_marker):
                return 'approval_revoked_by_stop'
            if approval.action_hash != request.action_hash or intent != self._intent_key(request):
                return 'approval_hash_mismatch'
            if approval.approved_by == request.agent_id:
                return 'agent_cannot_approve_own_action'
            if approval.approved_by in self._agents:
                return 'agent_to_agent_approval_refused'
            if approval.approved_by != self.owner_id:
                return 'only_the_owner_may_approve'
            if self._side_effects >= self.max_side_effects:
                return 'side_effect_budget_exceeded'
            approval.consumed_at = stamp
            self._side_effects += 1
            return None

    def _normalize(self, request: GatewayRequest, agent: AgentSpec) -> tuple[GatewayRequest, str | None]:
        """Derive effective tool metadata and scope from pinned code, then validate."""
        assert self._registry is not None
        if not self._registry.known(request.tool_id):
            return request, 'unregistered_tool'
        tool, _ = self._registry.get(request.tool_id)
        normalized = request.model_copy(update={'risk': tool.risk, 'effects': tool.effects})
        if tool.tool_id not in agent.allowed_scopes:
            return normalized, 'scope_not_granted'
        if tool.risk is RiskLevel.R3:
            return normalized, 'restricted_tool'
        if tool.risk is not RiskLevel.R0 and agent.read_only:
            return normalized, 'agent_is_read_only'
        try:
            args = tool.args_model.model_validate(request.typed_args).model_dump(mode='json')
        except ValidationError:
            return normalized, 'invalid_typed_args'

        try:
            if tool.tool_id.startswith('control.'):
                from ..control.tools import scope_target_for

                target: str | None = scope_target_for(tool.tool_id, args)
            elif tool.tool_id == 'workspace.create_file' and self._workspace is not None:
                target = str(safe_new_file(self._workspace, args['name'], args['suffix']))
            elif tool.writes_file:
                # New file-writing tools must add a trusted target derivation.
                return normalized, 'tool_target_unavailable'
            else:
                target = None
        except (JarvisError, OSError, ValueError):
            return normalized, 'invalid_tool_target'
        if request.target is not None and request.target != target:
            return normalized, 'tool_target_mismatch'
        return normalized.model_copy(update={'target': target, 'typed_args': args}), None

    def _decide(
        self,
        request: GatewayRequest,
        allowed: bool,
        reason: str,
        *,
        executed: bool = False,
        result: dict[str, Any] | None = None,
    ) -> GatewayDecision:
        decision = GatewayDecision(
            request_id=request.request_id,
            allowed=allowed,
            reason=reason,
            risk=request.risk,
            agent_id=request.agent_id,
            executed=executed,
            result=result or {},
        )
        self._audit(
            'agent_gateway_decision',
            actor=f'agent:{request.agent_id}',
            action_id=request.request_id,
            decision='allow' if allowed else 'deny',
            reason=reason,
            metadata={'tool_id': request.tool_id, 'risk': request.risk.value},
        )
        return decision

    def _audit(
        self,
        event: str,
        *,
        actor: str,
        action_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if self.audit is None:
            return
        self.audit.append(
            event=event,
            actor=actor,
            action_id=action_id,
            decision=decision,
            reason=reason,
            metadata=metadata,
        )


__all__ = [
    'DEFAULT_APPROVAL_TTL',
    'DEFAULT_MAX_SIDE_EFFECTS',
    'AuditSink',
    'PermissionGateway',
]
