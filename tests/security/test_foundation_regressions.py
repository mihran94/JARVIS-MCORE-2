"""The 15 properties the Phase 0A starter proved, re-established against the Phase 1 core.

Each test names the starter test it replaces. The security intent is unchanged; the
mechanism is now the policy gateway, the approval service and the tool broker.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.clock import now
from jarvis.core.errors import InvalidState, Refused, UnsafePath
from jarvis.tasks.models import TaskStatus
from support import (
    REPORT_GOAL,
    action_by_tool,
    make_dir_link,
    pending_actions,
    set_approval_expiry,
    set_expiry,
    tamper_action,
)


# 1 ------------------------------------------------------- test_report_verified
def test_report_verified(orchestrator, queued_report_task):
    result = orchestrator.run(queued_report_task['task']['task_id'])
    assert result['task']['status'] == TaskStatus.SUCCEEDED.value

    report = action_by_tool(result, 'system.report')
    path = Path(report['result']['output']['path'])
    assert path.parent == orchestrator.workspace
    assert hashlib.sha256(path.read_bytes()).hexdigest() == report['result']['output']['sha256']
    assert json.loads(path.read_bytes())['logical_cpus'] >= 1
    assert report['result']['output']['verified'] is True


# 2 ------------------------------------------------------------- test_unapproved
def test_unapproved(orchestrator, report_task):
    task_id = report_task['task']['task_id']
    with pytest.raises(InvalidState):
        orchestrator.run(task_id)
    assert list(orchestrator.workspace.iterdir()) == []


# 3 ------------------------------------------------------------ test_wrong_hash
def test_wrong_hash(orchestrator, report_task):
    pending = pending_actions(report_task)[0]
    with pytest.raises(Refused):
        orchestrator.approve_action(pending['action_id'], 'wrong')
    assert orchestrator.get_task(report_task['task']['task_id'])['task']['status'] == 'WAITING_APPROVAL'
    assert list(orchestrator.workspace.iterdir()) == []


# 4 ---------------------------------------------------------------- test_replay
def test_replay(orchestrator, queued_report_task):
    task_id = queued_report_task['task']['task_id']
    action = action_by_tool(queued_report_task, 'system.report')
    orchestrator.run(task_id)

    with pytest.raises(InvalidState):
        orchestrator.run(task_id)
    with pytest.raises(Refused):
        orchestrator.approve_action(action['action_id'], action['action_hash'])
    assert len(list(orchestrator.workspace.iterdir())) == 1


def test_replayed_approval_cannot_be_consumed_twice(app, orchestrator, queued_report_task):
    """The single-use approval is spent even if the action result were discarded."""
    action = action_by_tool(queued_report_task, 'system.report')
    task_id = queued_report_task['task']['task_id']
    ts = now()

    assert app.repos.consume_approval(action_id=action['action_id'], action_hash=action['action_hash'], ts=ts)
    assert not app.repos.consume_approval(
        action_id=action['action_id'], action_hash=action['action_hash'], ts=ts
    )

    with app.db.tx() as cur:
        cur.execute('DELETE FROM execution_results WHERE action_id = ?', (action['action_id'],))
        cur.execute("UPDATE actions SET status = 'approved' WHERE action_id = ?", (action['action_id'],))
        cur.execute("UPDATE tasks SET status = 'RUNNING' WHERE task_id = ?", (task_id,))

    result = app.broker.dispatch(action_id=action['action_id'], deadline_seconds=30)
    assert result['status'] == 'blocked'
    assert result['error_code'] == 'approval_invalid'
    assert not Path(action['target']).exists()


# 5 --------------------------------------------------------------- test_expired
def test_expired(orchestrator, app, queued_report_task):
    action = action_by_tool(queued_report_task, 'system.report')
    set_approval_expiry(app, action['action_id'], 0.0)
    result = orchestrator.run(queued_report_task['task']['task_id'])
    assert result['task']['status'] == TaskStatus.BLOCKED.value
    assert list(orchestrator.workspace.iterdir()) == []


# 6 ---------------------------------------------------------- test_plan_expired
def test_plan_expired(orchestrator, app, report_task):
    pending = pending_actions(report_task)[0]
    set_expiry(app, pending['action_id'], 0.0)
    with pytest.raises(Refused) as excinfo:
        orchestrator.approve_action(pending['action_id'], pending['action_hash'])
    assert 'expired' in str(excinfo.value)
    assert list(orchestrator.workspace.iterdir()) == []


# 7 ---------------------------------------------------------------- test_denied
def test_denied(orchestrator, report_task):
    pending = pending_actions(report_task)[0]
    result = orchestrator.deny_action(pending['action_id'])
    assert result['task']['status'] == TaskStatus.CANCELLED.value
    with pytest.raises(InvalidState):
        orchestrator.run(result['task']['task_id'])
    assert list(orchestrator.workspace.iterdir()) == []


# 8 ------------------------------------------------------ test_stop_and_resume
def test_stop_and_resume(orchestrator, queued_report_task):
    task_id = queued_report_task['task']['task_id']
    orchestrator.emergency_stop()

    with pytest.raises(Refused):
        orchestrator.submit('check my pc status')
    with pytest.raises(Refused):
        orchestrator.run(task_id)

    orchestrator.emergency_resume()
    with pytest.raises(InvalidState):
        orchestrator.run(task_id)
    assert orchestrator.submit(REPORT_GOAL)['task']['status'] == TaskStatus.WAITING_APPROVAL.value


# 9 ----------------------------------------------------------- test_path_escape
def test_path_escape(orchestrator, app, report_task):
    """A recomputed action hash cannot authorise a different destination."""
    pending = pending_actions(report_task)[0]
    outside = orchestrator.workspace.parent / 'outside.json'
    tampered = tamper_action(app, pending['action_id'], target=str(outside))

    orchestrator.approve_action(tampered.action_id, tampered.action_hash)
    result = orchestrator.run(report_task['task']['task_id'])

    assert result['task']['status'] == TaskStatus.BLOCKED.value
    assert not outside.exists()
    assert list(orchestrator.workspace.iterdir()) == []


# 10 ----------------------------------------------------------- test_tool_scope
def test_tool_scope(orchestrator, app, report_task):
    pending = pending_actions(report_task)[0]
    tampered = tamper_action(app, pending['action_id'], tool_id='shell', tool_version='1')

    orchestrator.approve_action(tampered.action_id, tampered.action_hash)
    result = orchestrator.run(report_task['task']['task_id'])

    assert result['task']['status'] == TaskStatus.BLOCKED.value
    assert any(a['result'] and a['result']['error_code'] == 'unregistered_tool' for a in result['actions'])
    assert list(orchestrator.workspace.iterdir()) == []


# 11 ------------------------------------------------------- test_existing_file
def test_existing_file(orchestrator, app, queued_report_task):
    action = action_by_tool(queued_report_task, 'system.report')
    path = Path(action['target'])
    path.write_text('keep', encoding='utf-8')

    result = orchestrator.run(queued_report_task['task']['task_id'])

    assert result['task']['status'] == TaskStatus.FAILED.value
    assert path.read_text(encoding='utf-8') == 'keep'
    assert len(list(orchestrator.workspace.iterdir())) == 1
    with pytest.raises(InvalidState):
        orchestrator.run(queued_report_task['task']['task_id'])


# 12 -------------------------------------------------------------- test_durable
def test_durable(data_root: Path):
    with App.open(data_root) as app:
        task = app.orchestrator.submit(REPORT_GOAL)
        for action in pending_actions(task):
            task = app.orchestrator.approve_action(action['action_id'], action['action_hash'])
        task_id = task['task']['task_id']

    with App.open(data_root) as app:
        assert app.orchestrator.run(task_id)['task']['status'] == TaskStatus.SUCCEEDED.value
    with App.open(data_root) as app:
        assert app.orchestrator.get_task(task_id)['task']['status'] == TaskStatus.SUCCEEDED.value


# 13 --------------------------------------------------- test_claim_not_retried
def test_claim_not_retried(data_root: Path):
    with App.open(data_root) as app:
        task = app.orchestrator.submit(REPORT_GOAL)
        for action in pending_actions(task):
            task = app.orchestrator.approve_action(action['action_id'], action['action_hash'])
        task_id = task['task']['task_id']
        with app.db.tx() as cur:
            cur.execute("UPDATE tasks SET status = 'RUNNING' WHERE task_id = ?", (task_id,))

    with App.open(data_root) as app:
        app.orchestrator.recover()
        with pytest.raises(InvalidState):
            app.orchestrator.run(task_id)
        assert app.orchestrator.get_task(task_id)['task']['status'] == TaskStatus.NEEDS_RECONCILIATION.value
        assert list(app.workspace.iterdir()) == []


# 14 ------------------------------------------------------ test_doctor_no_write
def test_doctor_no_write(capsys, tmp_path: Path):
    from jarvis.__main__ import main

    root = tmp_path / 'not-created'
    assert main(['--root', str(root), 'doctor']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['provider'] == 'mock'
    assert report['network_requests'] is False
    assert not root.exists()


# 15 --------------------------------------------------- test_symlink_directory
def test_symlink_or_junction_directory_is_rejected(tmp_path: Path):
    target = tmp_path / 'target'
    target.mkdir()
    link = tmp_path / 'link'
    if not make_dir_link(link, target):
        pytest.skip('directory link creation unavailable on this machine')
    with pytest.raises(UnsafePath):
        App.open(link)
