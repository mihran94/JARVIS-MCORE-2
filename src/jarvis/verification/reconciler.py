"""Reconciling an effect whose outcome was never known.

When an action may have applied an effect, the honest answer is "uncertain", and
an uncertain action is never re-dispatched automatically. That is the safe half.
The other half is to leave the owner with an answer instead of a shrug, and this
module is that half.

A receipt probe is a callable that can answer one question: did the effect for
this idempotency key land, and how many times? A vendor receipt endpoint, a
local sink, or a query against the owner's own data can all answer it.

The reconciler never performs the effect. It only reads a receipt and records what
it found:

* the receipt says the effect landed exactly once, so the action becomes
  succeeded and the receipt is written as evidence;
* the receipt says the effect did not land, so the report says the action is safe
  to retry - and it still does not retry it, because that is the owner's call;
* the receipt cannot answer, so nothing changes and the action stays uncertain;
* the receipt says the effect landed more than once, so the outcome is
  duplicated: that is a defect and it is reported as one, not smoothed over.

Every decision is appended to the audit log, so the record of what was found
survives a restart.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..audit.log import AuditLog
from ..core.clock import now as clock_now
from ..core.errors import InvalidState, NotFound
from ..core.ids import new_id
from ..storage.repositories import Repositories
from ..tasks.models import ActionStatus


class ReconciliationOutcome(StrEnum):
    """What the receipt said."""

    #: The effect landed exactly once. The action is settled.
    ALREADY_APPLIED = 'already_applied'
    #: The effect did not land. The action may be retried by the owner.
    NOT_APPLIED = 'not_applied'
    #: The receipt could not answer. Nothing changes.
    STILL_UNCERTAIN = 'still_uncertain'
    #: The effect landed more than once. That is a defect.
    DUPLICATED = 'duplicated'


@dataclass(frozen=True)
class EffectReceipt:
    """What the probe found for one idempotency key."""

    effect_id: str
    idempotency_key: str
    applied: bool
    count: int
    detail: str
    checked_at: float

    def as_dict(self) -> dict[str, Any]:
        return {
            'effect_id': self.effect_id,
            'idempotency_key': self.idempotency_key,
            'applied': self.applied,
            'count': self.count,
            'detail': self.detail,
            'checked_at': self.checked_at,
        }


@dataclass(frozen=True)
class ReconciliationReport:
    """The outcome of one reconciliation."""

    action_id: str
    task_id: str
    outcome: ReconciliationOutcome
    detail: str
    receipt: EffectReceipt | None = None
    #: True only when the receipt says the effect never landed.
    safe_to_retry: bool = False
    evidence_ids: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            'action_id': self.action_id,
            'task_id': self.task_id,
            'outcome': self.outcome.value,
            'detail': self.detail,
            'receipt': self.receipt.as_dict() if self.receipt else None,
            'safe_to_retry': self.safe_to_retry,
            'evidence_ids': list(self.evidence_ids),
        }


#: A probe answers one question about one idempotency key.
ReceiptProbe = Callable[[str], EffectReceipt]


class EffectReconciler:
    """Settles uncertain effects from a receipt, without ever repeating one."""

    def __init__(
        self,
        repos: Repositories,
        *,
        audit: AuditLog | None = None,
        actor: str = 'local-owner',
        clock: Callable[[], float] = clock_now,
    ):
        self.repos = repos
        self.audit = audit
        self.actor = actor
        self.clock = clock

    def reconcile(self, action_id: str, probe: ReceiptProbe) -> ReconciliationReport:
        """Ask the probe what happened and record the answer.

        Only an action whose recorded result is uncertain can be reconciled. An
        action that succeeded, failed or was cancelled is left exactly as it is.
        """
        result = self.repos.get_result(action_id)
        if result is None:
            raise NotFound(f'No result is recorded for action {action_id}')
        if result['status'] != 'uncertain':
            raise InvalidState(
                f'Action {action_id} is {result["status"]}, not uncertain; there is nothing '
                'to reconcile'
            )
        action = self.repos.get_action(action_id)
        key = action['idempotency_key']
        stamp = self.clock()

        try:
            receipt = probe(key)
        except Exception as exc:  # noqa: BLE001 - a probe that cannot answer is an answer
            receipt = EffectReceipt(
                effect_id=action_id,
                idempotency_key=key,
                applied=False,
                count=0,
                detail=f'the receipt probe could not answer: {type(exc).__name__}: {exc}',
                checked_at=stamp,
            )
            outcome = ReconciliationOutcome.STILL_UNCERTAIN
        else:
            outcome = _outcome_for(receipt)

        evidence_id = self._record_evidence(action_id, receipt, outcome, stamp)
        detail = _detail_for(outcome, receipt)

        if outcome is ReconciliationOutcome.ALREADY_APPLIED:
            self._settle_as_succeeded(action_id, receipt, stamp)
        elif outcome is ReconciliationOutcome.DUPLICATED:
            self._record_duplication(action_id, receipt, stamp)

        if self.audit is not None:
            self.audit.append(
                event='effect_reconciled',
                actor=self.actor,
                task_id=action['task_id'],
                action_id=action_id,
                decision=outcome.value,
                reason=receipt.detail,
                metadata={
                    'idempotency_key': key,
                    'applied': receipt.applied,
                    'count': receipt.count,
                    'evidence_id': evidence_id,
                },
            )

        return ReconciliationReport(
            action_id=action_id,
            task_id=action['task_id'],
            outcome=outcome,
            detail=detail,
            receipt=receipt,
            safe_to_retry=outcome is ReconciliationOutcome.NOT_APPLIED,
            evidence_ids=(evidence_id,),
        )

    # ------------------------------------------------------------------ internal
    def _record_evidence(
        self, action_id: str, receipt: EffectReceipt, outcome: ReconciliationOutcome, stamp: float
    ) -> str:
        evidence_id = new_id('evd')
        self.repos.insert_evidence(
            evidence_id=evidence_id,
            action_id=action_id,
            kind='reconciliation',
            source='effect_reconciler',
            observed_at=stamp,
            ref=receipt.effect_id,
            checksum=None,
            verifier='effect_reconciler',
            result='pass' if outcome is ReconciliationOutcome.ALREADY_APPLIED else 'fail',
            detail=receipt.detail,
        )
        return evidence_id

    def _settle_as_succeeded(self, action_id: str, receipt: EffectReceipt, stamp: float) -> None:
        """The effect landed exactly once, so the action is settled.

        The result keeps its original start time and records that it was settled by
        a receipt rather than by a response that was never received.
        """
        existing = self.repos.get_result(action_id)
        started = float(existing['started_at']) if existing else stamp
        with self.repos.db.tx():
            self.repos.upsert_result(
                action_id=action_id,
                status='succeeded',
                started_at=started,
                finished_at=stamp,
                output=(
                    '{"reconciled": "already_applied", "effect_count": ' + str(receipt.count) + '}'
                ),
                evidence_ids='[]',
                cost=0.0,
                provider_id='mock',
                error_code=None,
                retryable=0,
            )
            self.repos.update_action(action_id, ts=stamp, status=ActionStatus.SUCCEEDED.value)

    def _record_duplication(self, action_id: str, receipt: EffectReceipt, stamp: float) -> None:
        """The effect landed more than once. That is recorded as a failure."""
        existing = self.repos.get_result(action_id)
        started = float(existing['started_at']) if existing else stamp
        with self.repos.db.tx():
            self.repos.upsert_result(
                action_id=action_id,
                status='failed',
                started_at=started,
                finished_at=stamp,
                output=(
                    '{"reconciled": "duplicated", "effect_count": ' + str(receipt.count) + '}'
                ),
                evidence_ids='[]',
                cost=0.0,
                provider_id='mock',
                error_code='duplicated_effect',
                retryable=0,
            )
            self.repos.update_action(action_id, ts=stamp, status=ActionStatus.FAILED.value)


def _outcome_for(receipt: EffectReceipt) -> ReconciliationOutcome:
    """Turn a receipt into an outcome."""
    if receipt.count > 1:
        return ReconciliationOutcome.DUPLICATED
    if receipt.applied and receipt.count == 1:
        return ReconciliationOutcome.ALREADY_APPLIED
    if not receipt.applied:
        return ReconciliationOutcome.NOT_APPLIED
    return ReconciliationOutcome.STILL_UNCERTAIN


def _detail_for(outcome: ReconciliationOutcome, receipt: EffectReceipt) -> str:
    """One sentence, in the owner's words."""
    if outcome is ReconciliationOutcome.ALREADY_APPLIED:
        return (
            f'The effect was applied exactly once (receipt {receipt.effect_id}). '
            'The action is settled and was not repeated.'
        )
    if outcome is ReconciliationOutcome.NOT_APPLIED:
        return (
            f'The effect was not applied (receipt {receipt.effect_id}). '
            'The action may be retried by the owner; nothing was retried here.'
        )
    if outcome is ReconciliationOutcome.DUPLICATED:
        return (
            f'The effect was applied {receipt.count} times (receipt {receipt.effect_id}). '
            'That is a duplicate and is reported as one.'
        )
    return f'The outcome is still unknown (receipt {receipt.effect_id}).'


__all__ = [
    'EffectReceipt',
    'EffectReconciler',
    'ReceiptProbe',
    'ReconciliationOutcome',
    'ReconciliationReport',
]
