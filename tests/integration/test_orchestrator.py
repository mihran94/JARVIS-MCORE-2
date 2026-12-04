"""End-to-end orchestrator behaviour in mock mode (blueprint section 12)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from jarvis.core.errors import InvalidState, Refused, ValidationFailed
from jarvis.tasks.models import TaskStatus
from support import CREATE_FILE_GOAL, REPORT_GOAL, STATS_GOAL, action_by_tool, approve_all, pending_actions


# ------------------------------------------------------------------ happy path
def test_full_report_workflow(orchestrator, queued_report_task):
    task_id = queued_report_task['task']['task_id']
    result = orchestrator.run(task_id)

    assert result['task']['status'] == TaskStatus.SUCCEEDED.value
    assert result['task']['error_code'] is None

    report = action_by_tool(result, 'system.report')
    assert report['status'] == 'succeeded'
    assert report['result']['output']['verified'] is True

    path = Path(report['result']['output']['path'])
    assert path.is_file()
    assert path.parent == orchestrator.workspace
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == report['result']['output']['sha256']
    assert len(data) == report['result']['output']['bytes']

    payload = json.loads(data)
    assert payload['provider'] == 'mock'
    assert payload['network_requests'] is False
    assert payload['logical_cpus'] >= 1

    assert all(item['result'] == 'pass' for item in report['evidence'])
    assert any(item['kind'] == 'file' for item in report['evidence'])


def test_read_only_task_skips_approval(orchestrator):
    task = orchestrator.submit(STATS_GOAL)
    assert task['task']['status'] == TaskStatus.QUEUED.value
    assert pending_actions(task) == []
    assert all(a['status'] == 'approved' for a in task['actions'])

    result = orchestrator.run(task['task']['task_id'])
    assert result['task']['status'] == TaskStatus.SUCCEEDED.value
    assert list(orchestrator.workspace.iterdir()) == []


def test_created_file_matches_requested_content(orchestrator):
    task = orchestrator.submit(CREATE_FILE_GOAL)
    task = approve_all(orchestrator, task)
    result = orchestrator.run(task['task']['task_id'])

    assert result['task']['status'] == TaskStatus.SUCCEEDED.value
    action = action_by_tool(result, 'workspace.create_file')
    path = Path(action['result']['output']['path'])
    assert path.name == 'notes.txt'
    assert path.read_text(encoding='utf-8') == 'hello jarvis'


def test_audit_records_the_whole_lifecycle(orchestrator, queued_report_task):
    result = orchestrator.run(queued_report_task['task']['task_id'])
    events = [entry['event'] for entry in result['audit']]
    for expected in (
        'task_received',
        'policy_decision',
        'task_planned',
        'task_gated',
        'action_approved',
        'task_queued',
        'task_started',
        'dispatch_started',
        'approval_consumed',
        'dispatch_result',
        'task_verifying',
        'task_finished',
    ):
        assert expected in events, f'missing audit event {expected}'
    assert orchestrator.audit.verify_chain()['intact'] is True


# ------------------------------------------------------------------- refusals
def test_unsupported_goal_is_blocked(orchestrator):
    task = orchestrator.submit('send an email to my accountant')
    assert task['task']['status'] == TaskStatus.BLOCKED.value
    assert task['task']['error_code'] == 'unsupported_intent'
    assert task['actions'] == []


def test_empty_goal_is_rejected(orchestrator):
    with pytest.raises(ValidationFailed):
        orchestrator.submit('   ')


def test_oversized_goal_is_rejected(orchestrator):
    with pytest.raises(ValidationFailed):
        orchestrator.submit('a' * 2001)


def test_unknown_locale_is_rejected(orchestrator):
    with pytest.raises(ValidationFailed):
        orchestrator.submit(STATS_GOAL, locale='de')


def test_run_requires_a_queued_task(orchestrator, report_task):
    with pytest.raises(InvalidState):
        orchestrator.run(report_task['task']['task_id'])


def test_run_requires_every_action_approved(orchestrator, report_task):
    task_id = report_task['task']['task_id']
    with orchestrator.repos.db.tx() as cur:
        cur.execute("UPDATE tasks SET status = 'QUEUED' WHERE task_id = ?", (task_id,))
    with pytest.raises(Refused):
        orchestrator.run(task_id)
    assert list(orchestrator.workspace.iterdir()) == []


def test_deny_cancels_the_task_and_writes_nothing(orchestrator, report_task):
    pending = pending_actions(report_task)[0]
    result = orchestrator.deny_action(pending['action_id'])

    assert result['task']['status'] == TaskStatus.CANCELLED.value
    assert result['task']['error_code'] == 'action_denied'
    assert all(a['status'] in ('cancelled', 'denied') for a in result['actions'])
    assert list(orchestrator.workspace.iterdir()) == []
    with pytest.raises(InvalidState):
        orchestrator.run(result['task']['task_id'])


def test_approving_with_a_wrong_hash_is_refused(orchestrator, report_task):
    pending = pending_actions(report_task)[0]
    with pytest.raises(Refused):
        orchestrator.approve_action(pending['action_id'], '0' * 64)
    assert orchestrator.get_task(report_task['task']['task_id'])['task']['status'] == 'WAITING_APPROVAL'
    assert list(orchestrator.workspace.iterdir()) == []


def test_approving_an_unknown_action_is_refused(orchestrator):
    from jarvis.core.errors import NotFound

    with pytest.raises(NotFound):
        orchestrator.approve_action('act_' + '0' * 32, '0' * 64)


def test_approve_is_refused_when_the_task_is_not_waiting(orchestrator, queued_report_task):
    action = action_by_tool(queued_report_task, 'system.report')
    with pytest.raises(Refused):
        orchestrator.approve_action(action['action_id'], action['action_hash'])


# ------------------------------------------------------------- emergency stop
def test_emergency_stop_blocks_submit_and_run(orchestrator, queued_report_task):
    task_id = queued_report_task['task']['task_id']
    report = orchestrator.emergency_stop()

    assert report['stopped'] is True
    assert task_id in report['cancelled_tasks']
    assert orchestrator.get_task(task_id)['task']['status'] == TaskStatus.CANCELLED.value

    with pytest.raises(Refused):
        orchestrator.submit(STATS_GOAL)
    with pytest.raises(Refused):
        orchestrator.run(task_id)
    assert list(orchestrator.workspace.iterdir()) == []


def test_emergency_stop_reports_in_flight_tasks(orchestrator, app):
    task = orchestrator.submit(REPORT_GOAL)
    task_id = task['task']['task_id']
    with app.db.tx() as cur:
        cur.execute("UPDATE tasks SET status = 'RUNNING' WHERE task_id = ?", (task_id,))
    report = orchestrator.emergency_stop()
    assert task_id in report['in_flight_tasks']
    assert task_id not in report['cancelled_tasks']
    assert orchestrator.get_task(task_id)['task']['status'] == TaskStatus.RUNNING.value


def test_resume_does_not_resurrect_cancelled_tasks(orchestrator, queued_report_task):
    task_id = queued_report_task['task']['task_id']
    orchestrator.emergency_stop()
    report = orchestrator.emergency_resume()

    assert report['stopped'] is False
    assert orchestrator.get_task(task_id)['task']['status'] == TaskStatus.CANCELLED.value
    with pytest.raises(InvalidState):
        orchestrator.run(task_id)
    assert orchestrator.submit(STATS_GOAL)['task']['status'] == TaskStatus.QUEUED.value


def test_stop_requires_no_confirmation_and_needs_no_prior_approval(orchestrator):
    report = orchestrator.emergency_stop()
    assert report['stopped'] is True
    assert report['audio'] == 'not_configured'


# ------------------------------------------------------------------ cancelling
def test_cancel_a_waiting_task(orchestrator, report_task):
    result = orchestrator.cancel(report_task['task']['task_id'])
    assert result['task']['status'] == TaskStatus.CANCELLED.value
    assert all(a['status'] == 'cancelled' for a in result['actions'])


def test_cancel_a_finished_task_is_refused(orchestrator, queued_report_task):
    task_id = queued_report_task['task']['task_id']
    orchestrator.run(task_id)
    with pytest.raises(Refused):
        orchestrator.cancel(task_id)


# --------------------------------------------------------------------- status
def test_status_reports_real_backend_state(orchestrator, report_task):
    status = orchestrator.status()
    assert status['provider'] == 'mock'
    assert status['stopped'] is False
    assert status['counts']['tasks'] == 1
    assert status['audit']['chain']['intact'] is True
    assert status['voice'] == 'not_configured'
    assert status['browser'] == 'not_configured'
    assert status['memory'] == 'not_configured'
    assert status['workspace'] == str(orchestrator.workspace)


def test_capabilities_lists_pinned_tools(orchestrator):
    caps = orchestrator.capabilities()
    assert caps['phase'] == 1
    tool_ids = {tool['tool_id'] for tool in caps['tools']}
    assert {'system.stats', 'system.report', 'workspace.create_file'} <= tool_ids

    # The CTRL-01 control tools are registered too, with their declared risks.
    control = {tool['tool_id']: tool for tool in caps['tools'] if tool['tool_id'].startswith('control.')}
    assert control['control.type_text']['risk'] == 'R1'
    assert control['control.browser_read']['risk'] == 'R0'
    assert control['control.browser_submit']['risk'] == 'R2'
    assert control['control.click']['effects'] == ['move_pointer', 'click_pointer']

    assert 'voice' in caps['not_configured']
    assert caps['limits']['max_cost'] == 0.0
