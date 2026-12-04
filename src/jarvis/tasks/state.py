"""Bounded task state machine.

``RECEIVED -> PLANNED -> WAITING_APPROVAL -> QUEUED -> RUNNING -> VERIFYING -> SUCCEEDED``
with the blueprint's alternative outcomes. Transitions are validated in application
code *and* constrained by a SQL CHECK on the status column, so a bug in one layer
cannot silently create an impossible state.
"""

from __future__ import annotations

from ..core.errors import InvalidState
from .models import ActionStatus, RiskLevel, TaskStatus

TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.RECEIVED: frozenset({TaskStatus.PLANNED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}),
    TaskStatus.PLANNED: frozenset(
        {TaskStatus.WAITING_APPROVAL, TaskStatus.QUEUED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}
    ),
    TaskStatus.WAITING_APPROVAL: frozenset({TaskStatus.QUEUED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}),
    TaskStatus.QUEUED: frozenset({TaskStatus.RUNNING, TaskStatus.CANCELLED, TaskStatus.BLOCKED}),
    TaskStatus.RUNNING: frozenset(
        {
            TaskStatus.VERIFYING,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.NEEDS_RECONCILIATION,
            TaskStatus.BLOCKED,
        }
    ),
    TaskStatus.VERIFYING: frozenset(
        {
            TaskStatus.SUCCEEDED,
            TaskStatus.FAILED,
            TaskStatus.NEEDS_RECONCILIATION,
            TaskStatus.CANCELLED,
            # An action refused at execution time (policy denial, expired or replayed
            # approval, emergency stop) leaves the task blocked, not failed: nothing ran.
            TaskStatus.BLOCKED,
        }
    ),
    TaskStatus.SUCCEEDED: frozenset(),
    TaskStatus.BLOCKED: frozenset({TaskStatus.CANCELLED}),
    TaskStatus.FAILED: frozenset(),
    TaskStatus.CANCELLED: frozenset(),
    # Reconciliation is deliberately manual: no automatic transition re-dispatches work.
    TaskStatus.NEEDS_RECONCILIATION: frozenset({TaskStatus.CANCELLED, TaskStatus.FAILED}),
}

TERMINAL: frozenset[TaskStatus] = frozenset(
    {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.CANCELLED, TaskStatus.BLOCKED}
)

#: States a restart must never silently re-dispatch: an effect may already have happened.
IN_FLIGHT: frozenset[TaskStatus] = frozenset({TaskStatus.RUNNING, TaskStatus.VERIFYING})

#: States with no effect yet, therefore safe to leave queued across a restart.
SAFE_TO_RESUME: frozenset[TaskStatus] = frozenset(
    {TaskStatus.RECEIVED, TaskStatus.PLANNED, TaskStatus.WAITING_APPROVAL, TaskStatus.QUEUED}
)

#: States an emergency stop cancels outright.
STOP_CANCELLABLE: frozenset[TaskStatus] = frozenset(
    {TaskStatus.RECEIVED, TaskStatus.PLANNED, TaskStatus.WAITING_APPROVAL, TaskStatus.QUEUED}
)

ACTION_TRANSITIONS: dict[ActionStatus, frozenset[ActionStatus]] = {
    ActionStatus.PROPOSED: frozenset({ActionStatus.APPROVED, ActionStatus.DENIED, ActionStatus.CANCELLED}),
    ActionStatus.APPROVED: frozenset(
        {ActionStatus.RUNNING, ActionStatus.DENIED, ActionStatus.CANCELLED, ActionStatus.FAILED}
    ),
    ActionStatus.RUNNING: frozenset({ActionStatus.SUCCEEDED, ActionStatus.FAILED, ActionStatus.UNCERTAIN}),
    ActionStatus.DENIED: frozenset(),
    ActionStatus.SUCCEEDED: frozenset(),
    ActionStatus.FAILED: frozenset(),
    ActionStatus.UNCERTAIN: frozenset(),
    ActionStatus.CANCELLED: frozenset(),
}


def can_transition(current: TaskStatus, target: TaskStatus) -> bool:
    return target in TRANSITIONS.get(current, frozenset())


def assert_transition(current: TaskStatus, target: TaskStatus) -> None:
    if not can_transition(current, target):
        raise InvalidState(f'Illegal task transition {current.value} -> {target.value}')


def assert_action_transition(current: ActionStatus, target: ActionStatus) -> None:
    if target not in ACTION_TRANSITIONS.get(current, frozenset()):
        raise InvalidState(f'Illegal action transition {current.value} -> {target.value}')


def requires_owner_approval(risk: RiskLevel) -> bool:
    """R0 is allowed inside configured scope; R1/R2 need an exact single-use approval."""
    return risk in (RiskLevel.R1, RiskLevel.R2)


def is_terminal(status: TaskStatus) -> bool:
    return status in TERMINAL
