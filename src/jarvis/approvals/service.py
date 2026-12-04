"""Single-use, hash-bound, expiring owner approvals."""

from __future__ import annotations

from ..audit.log import AuditLog
from ..core.errors import Refused
from ..core.hashing import constant_time_eq
from ..core.ids import new_id, new_nonce
from ..storage.repositories import Repositories
from ..tasks.models import ActionProposal, ActionStatus, Approval


class ApprovalService:
    """An approval authorises exactly one normalised action, once, before it expires.

    It is bound to the action hash, so it cannot be moved to a different destination,
    tool or argument set. Consumption is a single conditional UPDATE, so a replay or a
    concurrent second consumer both lose.
    """

    DEFAULT_TTL = 300.0

    def __init__(self, repos: Repositories, audit: AuditLog):
        self.repos = repos
        self.audit = audit

    def approve(
        self,
        *,
        action: ActionProposal,
        presented_hash: str,
        owner_id: str,
        scope: str,
        ts: float,
    ) -> Approval:
        if action.status is not ActionStatus.PROPOSED:
            raise Refused('Action is not awaiting approval')
        if action.expires_at <= ts:
            raise Refused('Action proposal expired; create a new plan')
        if not constant_time_eq(presented_hash, action.action_hash):
            self.audit.append(
                event='approval_rejected',
                actor=owner_id,
                task_id=action.task_id,
                action_id=action.action_id,
                decision='deny',
                reason='hash_mismatch',
            )
            raise Refused('Approval hash does not match the pending action')

        approval = Approval(
            approval_id=new_id('apr'),
            action_id=action.action_id,
            owner_id=owner_id,
            action_hash=action.action_hash,
            scope=scope,
            nonce=new_nonce(),
            decision='approved',
            created_at=ts,
            expires_at=min(ts + self.DEFAULT_TTL, action.expires_at),
        )
        with self.repos.db.tx():
            self.repos.insert_approval(**approval.model_dump())
            self.repos.update_action(action.action_id, ts=ts, status=ActionStatus.APPROVED.value)
            self.audit.append(
                event='action_approved',
                actor=owner_id,
                task_id=action.task_id,
                action_id=action.action_id,
                decision='allow',
                reason='owner_approval',
                metadata={'scope': scope, 'expires_at': approval.expires_at},
            )
        return approval

    def deny(self, *, action: ActionProposal, owner_id: str, ts: float) -> None:
        if action.status not in (ActionStatus.PROPOSED, ActionStatus.APPROVED):
            raise Refused('Action is not pending')
        with self.repos.db.tx():
            self.repos.update_action(action.action_id, ts=ts, status=ActionStatus.DENIED.value)
            self.audit.append(
                event='action_denied',
                actor=owner_id,
                task_id=action.task_id,
                action_id=action.action_id,
                decision='deny',
                reason='owner_denial',
            )

    def consume(self, *, action_id: str, task_id: str, action_hash: str, actor: str, ts: float) -> None:
        """Atomically consume the approval for ``action_id``. Raises if none is valid."""
        consumed = self.repos.consume_approval(action_id=action_id, action_hash=action_hash, ts=ts)
        if not consumed:
            self.audit.append(
                event='approval_consume_failed',
                actor=actor,
                task_id=task_id,
                action_id=action_id,
                decision='deny',
                reason='no_valid_unused_approval',
            )
            raise Refused('No valid unused approval for this action')
        self.audit.append(
            event='approval_consumed',
            actor=actor,
            task_id=task_id,
            action_id=action_id,
            decision='allow',
            reason='single_use_consumed',
        )
