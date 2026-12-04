"""The bounded task state machine rejects every illegal transition."""

from __future__ import annotations

import pytest

from jarvis.core.errors import InvalidState
from jarvis.tasks.models import ActionStatus, RiskLevel, TaskStatus
from jarvis.tasks.state import (
    IN_FLIGHT,
    SAFE_TO_RESUME,
    STOP_CANCELLABLE,
    TERMINAL,
    TRANSITIONS,
    assert_action_transition,
    assert_transition,
    can_transition,
    is_terminal,
    requires_owner_approval,
)


def test_happy_path_is_legal():
    chain = [
        TaskStatus.RECEIVED,
        TaskStatus.PLANNED,
        TaskStatus.WAITING_APPROVAL,
        TaskStatus.QUEUED,
        TaskStatus.RUNNING,
        TaskStatus.VERIFYING,
        TaskStatus.SUCCEEDED,
    ]
    for current, target in zip(chain, chain[1:], strict=False):
        assert can_transition(current, target), f'{current} -> {target} should be legal'


def test_read_only_task_may_skip_approval():
    assert can_transition(TaskStatus.PLANNED, TaskStatus.QUEUED)


@pytest.mark.parametrize(
    ('current', 'target'),
    [
        (TaskStatus.RECEIVED, TaskStatus.RUNNING),
        (TaskStatus.RECEIVED, TaskStatus.SUCCEEDED),
        (TaskStatus.QUEUED, TaskStatus.SUCCEEDED),
        (TaskStatus.WAITING_APPROVAL, TaskStatus.RUNNING),
        (TaskStatus.SUCCEEDED, TaskStatus.RUNNING),
        (TaskStatus.CANCELLED, TaskStatus.QUEUED),
        (TaskStatus.FAILED, TaskStatus.SUCCEEDED),
        (TaskStatus.RUNNING, TaskStatus.QUEUED),
        (TaskStatus.VERIFYING, TaskStatus.QUEUED),
    ],
)
def test_illegal_transitions_are_refused(current: TaskStatus, target: TaskStatus):
    assert not can_transition(current, target)
    with pytest.raises(InvalidState):
        assert_transition(current, target)


def test_truly_final_states_have_no_outgoing_transitions():
    final = {status for status, targets in TRANSITIONS.items() if not targets}
    assert final == {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.CANCELLED}


def test_no_terminal_state_can_reach_an_active_state():
    active = {TaskStatus.QUEUED, TaskStatus.RUNNING, TaskStatus.VERIFYING, TaskStatus.SUCCEEDED}
    for status in TERMINAL:
        assert not (TRANSITIONS[status] & active), f'{status} must not re-enter an active state'
        assert is_terminal(status)


def test_needs_reconciliation_never_returns_to_queued():
    assert TaskStatus.QUEUED not in TRANSITIONS[TaskStatus.NEEDS_RECONCILIATION]
    assert TaskStatus.RUNNING not in TRANSITIONS[TaskStatus.NEEDS_RECONCILIATION]


def test_in_flight_and_safe_sets_are_disjoint():
    assert not (IN_FLIGHT & SAFE_TO_RESUME)
    assert not (IN_FLIGHT & STOP_CANCELLABLE)


def test_stop_cancellable_excludes_in_flight():
    assert not (STOP_CANCELLABLE & IN_FLIGHT)


def test_requires_owner_approval_by_risk():
    assert not requires_owner_approval(RiskLevel.R0)
    assert requires_owner_approval(RiskLevel.R1)
    assert requires_owner_approval(RiskLevel.R2)
    # R3 is not approval-gated: the default policy denies it outright. See test_policy.
    assert not requires_owner_approval(RiskLevel.R3)


def test_action_transitions_reject_replay_paths():
    assert_action_transition(ActionStatus.PROPOSED, ActionStatus.APPROVED)
    assert_action_transition(ActionStatus.APPROVED, ActionStatus.RUNNING)
    assert_action_transition(ActionStatus.RUNNING, ActionStatus.SUCCEEDED)
    with pytest.raises(InvalidState):
        assert_action_transition(ActionStatus.SUCCEEDED, ActionStatus.RUNNING)
    with pytest.raises(InvalidState):
        assert_action_transition(ActionStatus.APPROVED, ActionStatus.SUCCEEDED)
    with pytest.raises(InvalidState):
        assert_action_transition(ActionStatus.DENIED, ActionStatus.APPROVED)
    with pytest.raises(InvalidState):
        assert_action_transition(ActionStatus.UNCERTAIN, ActionStatus.RUNNING)
