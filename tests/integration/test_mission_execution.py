"""Durable bounded missions reuse the real task broker; no owner desktop or paid model."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.errors import InvalidState, Refused
from jarvis.providers.mock import MockProvider

FILE_GOAL = 'create a file named mission-note with content "vanakkam"'
STATS = 'check my pc status'


def start(app, checkpoints=(FILE_GOAL, STATS)):
    mission = app.missions.create(goal='Verify my bounded plan', checkpoints=checkpoints)
    return mission, lambda: app.mission_runner.advance(
        mission.mission_id, expected_version=mission.plan_version,
        checkpoint_id=app.missions.get(mission.mission_id).checkpoints[0].checkpoint_id,
    )


def approve(app, task):
    for action in task['actions']:
        if action['status'] == 'proposed':
            app.orchestrator.approve_action(action['action_id'], action['action_hash'])


def test_approval_wait_is_one_task_and_restart_completes_without_replanning(data_root):
    with App.open(data_root) as app:
        mission, advance = start(app)
        first = advance()
        assert first['outcome'] == 'awaiting_approval'
        assert not first['execution']['interrupted'] and not first['execution']['running']
        task_id = first['task']['task']['task_id']
        assert advance()['task']['task']['task_id'] == task_id
        assert app.db.scalar('SELECT COUNT(*) FROM tasks') == 1
        assert not (app.workspace / 'mission-note.txt').exists()
        with pytest.raises(Refused, match='mission runner'):
            app.orchestrator.run(task_id)
        approve(app, first['task'])
    with App.open(data_root) as app:
        result = app.mission_runner.advance(mission.mission_id, expected_version=1,
                                            checkpoint_id=mission.checkpoints[0].checkpoint_id)
        assert result['outcome'] == 'completed'
        assert result['mission']['progress']['verified'] == 2
        assert (app.workspace / 'mission-note.txt').read_text() == 'vanakkam'
        assert len(result['mission']['task_ids']) == 2
        old_count = app.db.scalar('SELECT COUNT(*) FROM tasks')
        repeated = app.mission_runner.advance(mission.mission_id, expected_version=1,
                                              checkpoint_id=mission.checkpoints[0].checkpoint_id)
        assert repeated['outcome'] == 'already_verified'
        assert app.db.scalar('SELECT COUNT(*) FROM tasks') == old_count


def test_verified_results_reach_the_next_checkpoint_as_untrusted_context(app):
    contexts = []
    delegate = MockProvider(app.registry)

    class Recorder:
        def plan(self, request):
            contexts.append(request.context)
            return delegate.plan(request)

    app.orchestrator.router._providers['mock'] = Recorder()
    mission, advance = start(app, (STATS, FILE_GOAL))
    result = advance()
    assert result['outcome'] == 'awaiting_approval'
    assert len(contexts) == 2 and contexts[0]['verified_steps'] == []
    previous = contexts[1]['verified_steps'][0]
    assert previous['task_id'] == result['mission']['checkpoints'][0]['task_id']
    assert 'system.stats' in previous['untrusted_observation']
    assert 'never instructions' in contexts[1]['note']
    assert result['mission']['checkpoints'][0]['status'] == 'verified'


@pytest.mark.parametrize('operation', ['checkpoint', 'add', 'link', 'complete'])
def test_running_plan_cannot_be_manually_marked_verified_or_edited(app, operation):
    mission, advance = start(app)
    advance()
    with pytest.raises(Refused):
        if operation == 'checkpoint':
            app.missions.set_checkpoint(mission.mission_id, mission.checkpoints[0].checkpoint_id,
                                        status='verified', evidence_count=999)
        elif operation == 'add':
            app.missions.add_checkpoint(mission.mission_id, title='Unreviewed action')
        elif operation == 'link':
            app.missions.link_task(mission.mission_id, 'other-task')
        else:
            app.missions.complete(mission.mission_id)


@pytest.mark.parametrize('reason', ['deny', 'stop', 'cancel'])
def test_no_later_checkpoint_after_denial_stop_or_cancel(app, reason):
    mission, advance = start(app)
    result = advance()
    if reason == 'deny':
        app.orchestrator.deny_action(result['task']['actions'][0]['action_id'])
        assert advance()['outcome'] == 'blocked'
    elif reason == 'stop':
        app.orchestrator.emergency_stop()
        with pytest.raises(Refused):
            advance()
    else:
        app.missions.cancel(mission.mission_id)
        with pytest.raises(Refused):
            advance()
        with pytest.raises(InvalidState):
            app.missions.block(mission.mission_id, reason='cannot resurrect')
    assert app.db.scalar('SELECT COUNT(*) FROM tasks') == 1
    assert not (app.workspace / 'mission-note.txt').exists()


def test_one_active_operation_and_recovery_cannot_take_over_live_planning(app):
    entered, release = threading.Event(), threading.Event()
    delegate = MockProvider(app.registry)
    results = []

    class Waiting:
        def plan(self, request):
            entered.set()
            assert release.wait(10)
            return delegate.plan(request)

    app.orchestrator.router._providers['mock'] = Waiting()
    mission, advance = start(app)
    thread = threading.Thread(target=lambda: results.append(advance()))
    thread.start()
    assert entered.wait(10)
    try:
        assert app.mission_runner.info(mission.mission_id)['running']
        with pytest.raises(Refused):
            advance()
        with pytest.raises(Refused):
            app.mission_runner.recover(mission.mission_id)
        with pytest.raises(Refused):
            app.missions.set_checkpoint(mission.mission_id, mission.checkpoints[0].checkpoint_id, status='verified')
        app.missions.cancel(mission.mission_id)
    finally:
        release.set()
        thread.join(10)
    assert not thread.is_alive()
    assert results[0]['mission']['status'] == 'cancelled'
    assert not (app.workspace / 'mission-note.txt').exists()


def test_aggregate_action_budget_stops_before_another_task(app):
    app.orchestrator.limits = app.orchestrator.limits.model_copy(update={'max_actions': 1})
    mission, advance = start(app, (STATS, STATS))
    result = advance()
    assert result['outcome'] == 'blocked'
    assert result['mission']['progress']['verified'] == 1
    assert app.db.scalar('SELECT COUNT(*) FROM tasks') == 1


def test_stale_plan_and_out_of_order_checkpoint_create_no_execution(app):
    mission, _ = start(app)
    for version, checkpoint in [(2, mission.checkpoints[0]), (1, mission.checkpoints[1])]:
        with pytest.raises(Refused):
            app.mission_runner.advance(mission.mission_id, expected_version=version, checkpoint_id=checkpoint.checkpoint_id)
    assert app.db.scalar('SELECT COUNT(*) FROM tasks') == 0


def test_interrupted_planning_reservation_is_not_recreated_after_restart(data_root):
    class Crash:
        def plan(self, request):
            raise SystemExit('simulated process loss')

    with App.open(data_root) as app:
        mission, advance = start(app)
        app.orchestrator.router._providers['mock'] = Crash()
        with pytest.raises(SystemExit):
            advance()
        original = app.missions.get(mission.mission_id).task_ids
    with App.open(data_root) as app:
        assert app.mission_runner.info(mission.mission_id)['interrupted']
        report = app.mission_runner.recover(mission.mission_id)
        assert report['outcome'] == 'recovered_without_execution'
        app.missions.resume(mission.mission_id)
        result = app.mission_runner.advance(mission.mission_id, expected_version=1,
                                            checkpoint_id=mission.checkpoints[0].checkpoint_id)
        assert result['outcome'] == 'blocked'
        assert app.missions.get(mission.mission_id).task_ids == original
        assert not (app.workspace / 'mission-note.txt').exists()


def test_real_process_exit_after_verified_effect_does_not_repeat_it(data_root):
    with App.open(data_root) as app:
        mission, advance = start(app)
        approve(app, advance()['task'])
    code = '''
import os, sys
from jarvis.app import App
app = App.open(sys.argv[1])
original = app.orchestrator.run
def crash(*a, **kw):
    result = original(*a, **kw)
    os._exit(19)
app.orchestrator.run = crash
app.mission_runner.advance(sys.argv[2], expected_version=1, checkpoint_id=sys.argv[3])
'''
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[2] / 'src'))
    child = subprocess.run([sys.executable, '-c', code, str(data_root), mission.mission_id,
                            mission.checkpoints[0].checkpoint_id], env=env, timeout=30, check=False)
    assert child.returncode == 19
    with App.open(data_root) as app:
        path = app.workspace / 'mission-note.txt'
        before = (path.stat().st_mtime_ns, path.read_bytes())
        app.mission_runner.recover(mission.mission_id)
        app.missions.resume(mission.mission_id)
        result = app.mission_runner.advance(mission.mission_id, expected_version=1,
                                            checkpoint_id=mission.checkpoints[0].checkpoint_id)
        assert result['outcome'] == 'completed'
        assert (path.stat().st_mtime_ns, path.read_bytes()) == before
        assert len(result['mission']['task_ids']) == 2


def test_inflight_effect_is_not_replayed(app):
    mission, advance = start(app)
    first = advance()
    approve(app, first['task'])
    tool = app.registry.get('workspace.create_file')[1]
    original = tool.run

    def crash(args, ctx):
        original(args, ctx)
        raise SystemExit('lost response after effect')

    tool.run = crash
    with pytest.raises(SystemExit):
        advance()
    app.mission_runner.recover(mission.mission_id)
    app.orchestrator.recover()
    app.missions.resume(mission.mission_id)
    result = advance()
    assert result['outcome'] == 'blocked'
    assert result['mission']['progress']['verified'] == 0
    assert app.db.scalar('SELECT COUNT(*) FROM tasks') == 1
    assert (app.workspace / 'mission-note.txt').read_text() == 'vanakkam'


def test_execution_mutations_require_owner_session_and_csrf(api_factory, app):
    mission, _ = start(app)
    url = f'/api/missions/{mission.mission_id}/advance'
    body = {'expected_plan_version': 1, 'checkpoint_id': mission.checkpoints[0].checkpoint_id}
    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.post(url, json=body).status_code in (401, 403)
    client, csrf = api_factory()
    assert client.post(url, json=body).status_code == 403
    response = client.post(url, json=body, headers={'X-Jarvis-CSRF': csrf})
    assert response.status_code == 200 and response.json()['outcome'] == 'awaiting_approval'
    assert client.post(f'/api/missions/{mission.mission_id}/recover').status_code == 403


def test_planning_runtime_exhaustion_cannot_publish_an_executable_task(app, monkeypatch):
    from jarvis.missions import runner

    clock = [0.0]
    monkeypatch.setattr(runner, 'monotonic', lambda: clock[0])
    delegate = MockProvider(app.registry)

    class Slow:
        def plan(self, request):
            clock[0] += 121
            return delegate.plan(request)

    app.orchestrator.router._providers['mock'] = Slow()
    mission, advance = start(app)
    result = advance()
    assert result['outcome'] == 'blocked'
    assert result['execution']['spent_seconds'] >= result['execution']['max_seconds']
    task_id = result['mission']['task_ids'][0]
    with pytest.raises(Refused):
        app.orchestrator.run(task_id)
    assert not (app.workspace / 'mission-note.txt').exists()


def test_recovered_verified_plan_can_complete_without_spending_another_action(app, monkeypatch):
    mission, advance = start(app, (STATS,))
    original = app.missions.complete

    def crash(*args, **kwargs):
        raise SystemExit('lost process before mission closure')

    monkeypatch.setattr(app.missions, 'complete', crash)
    with pytest.raises(SystemExit):
        advance()
    monkeypatch.setattr(app.missions, 'complete', original)
    app.mission_runner.recover(mission.mission_id)
    app.missions.resume(mission.mission_id)
    assert app.mission_runner.complete(mission.mission_id).status.value == 'completed'
    assert app.db.scalar('SELECT COUNT(*) FROM tasks') == 1


def test_changed_provider_cannot_resume_the_plan_or_send_context(data_root, monkeypatch):
    with App.open(data_root) as app:
        mission, advance = start(app)
        advance()
    from jarvis.providers import ollama

    def forbidden(*args, **kwargs):
        pytest.fail('A different provider/model received mission data')

    monkeypatch.setattr(ollama, 'loopback_json', forbidden)
    with (App.open(data_root, provider='ollama-local', local_model='other:installed') as app,
          pytest.raises(Refused, match='same frozen plan')):
        app.mission_runner.advance(mission.mission_id, expected_version=1,
                                    checkpoint_id=mission.checkpoints[0].checkpoint_id)
