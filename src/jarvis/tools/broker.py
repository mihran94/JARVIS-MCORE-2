"""Central tool broker: the only path from a proposal to an effect.

Gate order, all enforced here in application code at execution time:

1. emergency stop
2. action is dispatchable (not terminal, not already claimed by a crashed run)
3. policy re-evaluated against the *current* proposal
4. single-use approval consumed atomically
5. claim persisted in its own committed transaction **before** any effect
6. tool invoked with a deadline
7. evidence written and the result recorded

Anything that may have produced a partial effect is recorded as ``uncertain`` and is
never re-dispatched automatically.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..approvals.service import ApprovalService
from ..audit.log import AuditLog
from ..core.clock import monotonic, now
from ..core.errors import DeadlineExceeded, Refused, ToolFailed, UncertainEffect, UnsafePath
from ..core.redaction import redact
from ..policy.engine import ActionGrant, PolicyEngine
from ..policy.registry import ToolRegistry
from ..storage.mapping import dumps, row_to_proposal, row_to_result
from ..storage.repositories import Repositories
from ..tasks.models import ActionProposal, ActionStatus, TaskStatus
from ..tasks.specialists import SNAPSHOT_PROVIDER, SNAPSHOT_TOOL, specialist_for
from .base import ToolContext

TERMINAL_ACTION_STATUSES = frozenset(
    {
        ActionStatus.SUCCEEDED,
        ActionStatus.FAILED,
        ActionStatus.UNCERTAIN,
        ActionStatus.CANCELLED,
        ActionStatus.DENIED,
    }
)

RESULT_TO_ACTION_STATUS = {
    'succeeded': ActionStatus.SUCCEEDED,
    'failed': ActionStatus.FAILED,
    'uncertain': ActionStatus.UNCERTAIN,
    'blocked': ActionStatus.CANCELLED,
}


class ToolBroker:
    def __init__(
        self,
        *,
        repos: Repositories,
        audit: AuditLog,
        policy: PolicyEngine,
        approvals: ApprovalService,
        registry: ToolRegistry,
        workspace: Path,
        data_root: Path,
        actor: str = 'local-owner',
        grant: Callable[[], ActionGrant | None] | None = None,
        tool_guard: Callable[[str], None] | None = None,
    ):
        self.repos = repos
        self.audit = audit
        self.policy = policy
        self.approvals = approvals
        self.registry = registry
        self.workspace = Path(workspace)
        self.data_root = Path(data_root)
        self.actor = actor
        self._grant = grant
        self._tool_guard = tool_guard

    # ------------------------------------------------------------------ dispatch
    def dispatch(self, *, action_id: str, deadline_seconds: float, _mission_token: str | None = None,
                 _revoked: Callable[[], bool] | None = None) -> dict[str, Any]:
        """Execute one action. Policy denials are recorded, not raised."""
        started = now()
        from ..missions.guards import task_permitted

        task_id = self.repos.get_action(action_id)['task_id']
        if not task_permitted(self.repos.db, task_id, _mission_token):
            raise Refused('Mission is not active or this execution does not own its operation')

        existing = self.repos.get_result(action_id)
        if existing is not None:
            # Idempotency: an action that already produced a result is never run again.
            self.audit.append(
                event='dispatch_skipped_idempotent',
                actor=self.actor,
                action_id=action_id,
                decision='deny',
                reason='result_already_recorded',
            )
            return {
                'action_id': action_id,
                'task_id': None,
                'status': existing['status'],
                'error_code': existing['error_code'],
                'detail': 'result already recorded; not re-executed',
                'output': {},
                'evidence_ids': [],
                'started_at': existing['started_at'],
                'finished_at': existing['finished_at'],
                'cost': existing['cost'],
                'replayed': True,
            }

        proposal = row_to_proposal(self.repos.get_action(action_id))

        if proposal.status in TERMINAL_ACTION_STATUSES:
            return self._record(
                proposal,
                status='blocked',
                error_code='action_not_dispatchable',
                detail=f'action status is {proposal.status.value}',
                started=started,
                action_status=None,
            )

        if proposal.status is ActionStatus.RUNNING:
            # A previous process claimed this action and died before recording a result.
            return self._record(
                proposal,
                status='uncertain',
                error_code='already_claimed',
                detail='action was already claimed by an interrupted run; reconcile manually',
                started=started,
                action_status=ActionStatus.UNCERTAIN,
            )

        if self.repos.is_stopped() or (_revoked is not None and _revoked()):
            return self._record(
                proposal,
                status='blocked',
                error_code='emergency_stop_active',
                started=started,
                action_status=ActionStatus.CANCELLED,
            )

        task_row = self.repos.get_task(proposal.task_id)
        if task_row['status'] != TaskStatus.RUNNING.value:
            return self._record(
                proposal,
                status='blocked',
                error_code='task_not_running',
                detail=f"task status is {task_row['status']}",
                started=started,
                action_status=ActionStatus.CANCELLED,
            )

        if not self.registry.known(proposal.tool_id):
            return self._record(
                proposal,
                status='blocked',
                error_code='unregistered_tool',
                started=started,
                action_status=ActionStatus.CANCELLED,
            )
        spec, tool = self.registry.get(proposal.tool_id)

        decision = self.policy.evaluate(
            proposal,
            stopped=False,
            ts=now(),
            grant=self._grant() if self._grant else None,
        )
        if decision.denied:
            return self._record(
                proposal,
                status='blocked',
                error_code=decision.reason,
                started=started,
                action_status=ActionStatus.CANCELLED,
            )

        try:
            args = spec.args_model.model_validate(proposal.typed_args)
        except ValidationError:
            return self._record(
                proposal,
                status='failed',
                error_code='invalid_typed_args',
                started=started,
                action_status=ActionStatus.FAILED,
            )

        verified_observation = None
        if spec.tool_id == SNAPSHOT_TOOL:
            verified_observation = self._snapshot_observation(proposal, task_row['provider_id'])
            if verified_observation is None:
                return self._record(
                    proposal, status='blocked', error_code='observation_missing',
                    started=started, action_status=ActionStatus.CANCELLED,
                )

        if decision.needs_approval:
            try:
                self.approvals.consume(
                    action_id=proposal.action_id,
                    task_id=proposal.task_id,
                    action_hash=proposal.action_hash,
                    actor=self.actor,
                    ts=now(),
                )
            except Refused as exc:
                return self._record(
                    proposal,
                    status='blocked',
                    error_code='approval_invalid',
                    detail=str(exc),
                    started=started,
                    action_status=ActionStatus.CANCELLED,
                )

        specialist = specialist_for(proposal.tool_id)

        # Persist the claim in its own committed transaction BEFORE any effect, so a crash
        # can never return a claimed action to the approved pool.
        with self.repos.db.tx() as claim:
            if (self.repos.is_stopped() or (_revoked is not None and _revoked())
                    or not task_permitted(self.repos.db, proposal.task_id, _mission_token)):
                raise Refused('Mission or emergency stop changed before dispatch')
            claim.execute('UPDATE actions SET status = ?, updated_at = ? WHERE action_id = ? AND status = ?',
                          (ActionStatus.RUNNING.value, now(), proposal.action_id, ActionStatus.APPROVED.value))
            if claim.rowcount != 1:
                raise Refused('The action was already claimed or cancelled')
            self.audit.append(
                event='dispatch_started',
                actor=self.actor,
                task_id=proposal.task_id,
                action_id=proposal.action_id,
                decision='allow',
                reason=decision.reason,
                metadata={'tool_id': proposal.tool_id, 'tool_version': proposal.tool_version,
                          'specialist': specialist.name if specialist else None},
            )

        ctx = ToolContext(
            action_id=proposal.action_id,
            task_id=proposal.task_id,
            workspace=self.workspace,
            data_root=self.data_root,
            deadline_monotonic=monotonic() + max(1.0, deadline_seconds),
            approved_target=proposal.target,
            # The tool sends this key with an external request, so a repeat can be
            # refused at the destination and a lost response can be reconciled.
            idempotency_key=proposal.idempotency_key,
            verified_observation=verified_observation,
            revoked=_revoked if spec.tool_id == SNAPSHOT_TOOL else None,
        )

        try:
            if _revoked is not None and _revoked():
                raise Refused('Emergency Stop revoked this action', code='emergency_stop')
            if self._tool_guard is not None:
                self._tool_guard(proposal.tool_id)
            outcome = tool.run(args, ctx)
        except UncertainEffect as exc:
            return self._record(
                proposal,
                status='uncertain',
                error_code='uncertain_effect',
                detail=str(exc),
                started=started,
                action_status=ActionStatus.UNCERTAIN,
            )
        except DeadlineExceeded as exc:
            return self._record(
                proposal,
                status='uncertain' if spec.writes_file else 'failed',
                error_code='deadline_exceeded',
                detail=str(exc),
                started=started,
                action_status=ActionStatus.UNCERTAIN if spec.writes_file else ActionStatus.FAILED,
            )
        except (Refused, ToolFailed, UnsafePath) as exc:
            # By contract these are raised before any effect is applied.
            return self._record(
                proposal,
                status='failed',
                error_code=exc.code,
                detail=str(exc),
                started=started,
                action_status=ActionStatus.FAILED,
            )
        except Exception as exc:  # noqa: BLE001 - an unknown failure may have left an effect
            return self._record(
                proposal,
                status='uncertain' if spec.writes_file else 'failed',
                error_code='unexpected_error',
                detail=f'{type(exc).__name__}: {exc}',
                started=started,
                action_status=ActionStatus.UNCERTAIN if spec.writes_file else ActionStatus.FAILED,
            )

        evidence_failed = any(record.result != 'pass' for record in outcome.evidence)
        if outcome.uncertain or evidence_failed:
            status = 'uncertain' if spec.writes_file else 'failed'
            error_code = 'verification_failed'
        else:
            status = 'succeeded'
            error_code = None

        return self._record(
            proposal,
            status=status,
            error_code=error_code,
            detail=None if status == 'succeeded' else 'evidence did not verify',
            started=started,
            action_status=RESULT_TO_ACTION_STATUS[status],
            output=outcome.output,
            evidence=outcome.evidence,
            cost=outcome.cost,
        )

    def _snapshot_observation(self, proposal: ActionProposal, provider_id: str | None) -> dict[str, Any] | None:
        # This is not general store lookup. Both dependencies must belong to this
        # exact task, match the pinned workflow, and have real verifier evidence.
        if provider_id != SNAPSHOT_PROVIDER or proposal.seq != 3:
            return None
        rows = self.repos.actions_for_task(proposal.task_id)
        if len(rows) != 3:
            return None
        merged = {}
        for row, tool_id, arg, source, field in (
            (rows[0], 'system.stats', 'observation_id', 'local_machine', 'stats'),
            (rows[1], 'workspace.health', 'workspace_observation_id', 'local_workspace', 'workspace_health'),
        ):
            dependency_id = proposal.typed_args[arg]
            if (row['action_id'] != dependency_id or row['tool_id'] != tool_id
                    or row['tool_version'] != '1' or row['status'] != ActionStatus.SUCCEEDED.value):
                return None
            evidence = self.repos.evidence_for_action(dependency_id)
            if (not evidence or not all(item['result'] == 'pass' for item in evidence)
                    or not any(item['verifier'] == f'{tool_id}/1' and item['source'] == source for item in evidence)):
                return None
            result = self.repos.get_result(dependency_id)
            if result is None or result['status'] != 'succeeded':
                return None
            data = row_to_result(result).output.get(field)
            if not isinstance(data, dict) or not data:
                return None
            merged[field] = data
        return merged

    # ------------------------------------------------------------------- recording
    def _record(
        self,
        proposal: ActionProposal,
        *,
        status: str,
        started: float,
        error_code: str | None = None,
        detail: str | None = None,
        action_status: ActionStatus | None = None,
        output: dict[str, Any] | None = None,
        evidence: list[Any] | None = None,
        cost: float = 0.0,
    ) -> dict[str, Any]:
        finished = now()
        records = evidence or []
        safe_output = redact(output or {})
        with self.repos.db.tx():
            for record in records:
                self.repos.insert_evidence(**record.model_dump())
            self.repos.upsert_result(
                action_id=proposal.action_id,
                status=status,
                started_at=started,
                finished_at=finished,
                output=dumps(safe_output),
                evidence_ids=dumps([record.evidence_id for record in records]),
                cost=cost,
                provider_id=self.repos.get_task(proposal.task_id)['provider_id'],
                error_code=error_code,
                retryable=0,
            )
            if action_status is not None:
                self.repos.update_action(proposal.action_id, ts=finished, status=action_status.value)
            self.audit.append(
                event='dispatch_result',
                actor=self.actor,
                task_id=proposal.task_id,
                action_id=proposal.action_id,
                decision=status,
                reason=error_code,
                metadata={'detail': detail, 'tool_id': proposal.tool_id} if detail else {'tool_id': proposal.tool_id},
            )
        return {
            'action_id': proposal.action_id,
            'task_id': proposal.task_id,
            'status': status,
            'error_code': error_code,
            'detail': detail,
            'output': safe_output,
            'evidence_ids': [record.evidence_id for record in records],
            'started_at': started,
            'finished_at': finished,
            'cost': cost,
            'replayed': False,
        }
