"""Durability, restart recovery and idempotency (CORE-02)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.errors import InvalidState
from jarvis.tasks.models import TaskStatus
from support import REPORT_GOAL, STATS_GOAL, action_by_tool, approve_all


def test_queued_task_survives_a_restart(data_root: Path):
    with App.open(data_root) as app:
        task = app.orchestrator.submit(REPORT_GOAL)
        task = approve_all(app.orchestrator, task)
        task_id = task['task']['task_id']
        assert task['task']['status'] == TaskStatus.QUEUED.value

    with App.open(data_root) as app:
        recovered = app.orchestrator.recover()
        assert task_id in recovered['resumable']
        assert recovered['reconciled'] == []
        result = app.orchestrator.run(task_id)
        assert result['task']['status'] == TaskStatus.SUCCEEDED.value
        assert Path(action_by_tool(result, 'system.report')['result']['output']['path']).is_file()


def test_completed_task_and_evidence_survive_a_restart(data_root: Path):
    with App.open(data_root) as app:
        task = approve_all(app.orchestrator, app.orchestrator.submit(REPORT_GOAL))
        task_id = task['task']['task_id']
        first = app.orchestrator.run(task_id)
        checksum = action_by_tool(first, 'system.report')['result']['output']['sha256']

    with App.open(data_root) as app:
        second = app.orchestrator.get_task(task_id)
        assert second['task']['status'] == TaskStatus.SUCCEEDED.value
        assert action_by_tool(second, 'system.report')['result']['output']['sha256'] == checksum
        assert app.audit.verify_chain()['intact'] is True


def test_in_flight_task_is_reconciled_never_redispatched(data_root: Path):
    with App.open(data_root) as app:
        task = approve_all(app.orchestrator, app.orchestrator.submit(REPORT_GOAL))
        task_id = task['task']['task_id']
        with app.db.tx() as cur:
            cur.execute("UPDATE tasks SET status = 'RUNNING' WHERE task_id = ?", (task_id,))

    with App.open(data_root) as app:
        recovered = app.orchestrator.recover()
        assert task_id in recovered['reconciled']
        assert recovered['resumed'] == []

        view = app.orchestrator.get_task(task_id)
        assert view['task']['status'] == TaskStatus.NEEDS_RECONCILIATION.value
        assert view['task']['error_code'] == 'interrupted_by_restart'
        assert 'no automatic re-dispatch' in view['task']['error_detail']

        with pytest.raises(InvalidState):
            app.orchestrator.run(task_id)
        assert list(app.workspace.iterdir()) == []


def test_verify_phase_task_is_also_reconciled(data_root: Path):
    with App.open(data_root) as app:
        task = app.orchestrator.submit(STATS_GOAL)
        task_id = task['task']['task_id']
        with app.db.tx() as cur:
            cur.execute("UPDATE tasks SET status = 'VERIFYING' WHERE task_id = ?", (task_id,))

    with App.open(data_root) as app:
        app.orchestrator.recover()
        assert app.orchestrator.get_task(task_id)['task']['status'] == TaskStatus.NEEDS_RECONCILIATION.value


def test_claimed_action_is_not_dispatched_again(app, orchestrator, queued_report_task):
    """A crash after the claim must leave the action uncertain, not re-runnable."""
    action = action_by_tool(queued_report_task, 'system.report')
    task_id = queued_report_task['task']['task_id']
    with app.db.tx() as cur:
        cur.execute("UPDATE actions SET status = 'running' WHERE action_id = ?", (action['action_id'],))
        cur.execute("UPDATE tasks SET status = 'RUNNING' WHERE task_id = ?", (task_id,))

    result = app.broker.dispatch(action_id=action['action_id'], deadline_seconds=30)
    assert result['status'] == 'uncertain'
    assert result['error_code'] == 'already_claimed'
    assert not Path(action['target']).exists()
    assert orchestrator.get_task(task_id)['actions'][1]['status'] == 'uncertain'


def test_action_with_a_recorded_result_is_not_re_executed(app, orchestrator, queued_report_task):
    task_id = queued_report_task['task']['task_id']
    finished = orchestrator.run(task_id)
    action = action_by_tool(finished, 'system.report')
    before = app.repos.get_result(action['action_id'])

    replay = app.broker.dispatch(action_id=action['action_id'], deadline_seconds=30)
    assert replay['replayed'] is True

    after = app.repos.get_result(action['action_id'])
    assert after['started_at'] == before['started_at']
    assert after['finished_at'] == before['finished_at']
    assert len(list(orchestrator.workspace.iterdir())) == 1


def test_recovery_scan_is_audited(data_root: Path):
    with App.open(data_root) as app:
        app.orchestrator.recover()
        events = [entry['event'] for entry in app.audit.recent(10)]
        assert 'recovery_scan' in events


def test_control_state_survives_a_restart(data_root: Path):
    with App.open(data_root) as app:
        app.orchestrator.emergency_stop()

    with App.open(data_root) as app:
        assert app.repos.is_stopped() is True
        assert app.orchestrator.status()['stopped'] is True
