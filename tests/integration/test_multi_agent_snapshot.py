"""Production entry point: use the same session API as the desktop HUD."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Barrier

import pytest

from jarvis.app import App
from jarvis.core.errors import InvalidState, Refused
from jarvis.tasks.specialists import SNAPSHOT_TOOL

GOAL = 'Check my PC and save a verified system snapshot'


def request(client, csrf, path, body=None):
    return client.post(path, headers={'X-Jarvis-CSRF': csrf}, json=body)


def approve(client, csrf, action):
    return request(client, csrf, f"/api/actions/{action['action_id']}/approve", {'action_hash': action['action_hash']})


@pytest.mark.parametrize('goal', [
    GOAL,
    'PC check panni verified system snapshot save pannu!',
    'கணினியைச் சரிபார்த்து உறுதிசெய்த கணினி நிலையைச் சேமி',
])
def test_local_owner_gates_verified_specialist_handoff(api_client, goal):
    client, csrf = api_client
    response = request(client, csrf, '/api/tasks', {'goal': goal})
    assert response.status_code == 201
    value = response.json()
    task_id = value['task']['task_id']
    assert value['task']['status'] == 'WAITING_APPROVAL'
    assert value['task']['provider_id'] == 'local-workflow'
    read, workspace, write = value['actions']
    assert [action['specialist'] for action in value['actions']] == [
        'Local diagnostics', 'Workspace inspection', 'File management',
    ]
    assert write['tool_id'] == SNAPSHOT_TOOL
    assert write['typed_args']['observation_id'] == read['action_id']
    assert write['typed_args']['workspace_observation_id'] == workspace['action_id']
    destination = Path(write['target'])
    assert not destination.exists()
    assert request(client, csrf, f'/api/tasks/{task_id}/run').status_code >= 400
    assert request(client, csrf, f"/api/actions/{write['action_id']}/approve", {'action_hash': '0' * 64}).status_code >= 400
    assert not destination.exists()

    assert approve(client, csrf, write).status_code == 200
    finished = request(client, csrf, f'/api/tasks/{task_id}/run').json()
    assert finished['task']['status'] == 'SUCCEEDED'
    read, workspace, write = finished['actions']
    assert write['approvals'][0]['consumed_at'] is not None
    assert write['result']['output']['verified'] is True
    assert json.loads(destination.read_text(encoding='utf-8')) == {
        **read['result']['output'], **workspace['result']['output'],
    }
    assert all(action['evidence'][0]['result'] == 'pass' for action in (read, workspace, write))
    assert request(client, csrf, f'/api/tasks/{task_id}/run').status_code >= 400


def test_emergency_stop_then_fast_resume_never_dispatches_second_specialist(app, monkeypatch):
    workflow = app.orchestrator.submit(GOAL)
    write = workflow['actions'][-1]
    app.orchestrator.approve_action(write['action_id'], write['action_hash'])
    _, observer = app.registry.get('system.stats')
    original = observer.run

    def stop_after_observation(args, ctx):
        outcome = original(args, ctx)
        app.orchestrator.emergency_stop()
        app.orchestrator.emergency_resume()
        return outcome

    monkeypatch.setattr(observer, 'run', stop_after_observation)
    finished = app.orchestrator.run(workflow['task']['task_id'])
    assert finished['task']['status'] == 'CANCELLED'
    assert finished['task']['error_code'] == 'emergency_stop'
    assert finished['actions'][0]['result']['status'] == 'succeeded'
    assert finished['actions'][-1]['status'] == 'cancelled'
    assert not Path(write['target']).exists()


def test_snapshot_writer_rejects_direct_caller_and_unverified_result(app, monkeypatch):
    with pytest.raises(Refused, match='pinned system snapshot'):
        app.orchestrator.submit_typed_action(
            tool_id=SNAPSHOT_TOOL, typed_args={'name': 'bad', 'observation_id': 'act_other'},
        )
    workflow = app.orchestrator.submit(GOAL)
    write = workflow['actions'][-1]
    app.orchestrator.approve_action(write['action_id'], write['action_hash'])
    _, observer = app.registry.get('system.stats')
    original = observer.run

    def without_evidence(args, ctx):
        result = original(args, ctx)
        result.evidence.clear()
        return result

    monkeypatch.setattr(observer, 'run', without_evidence)
    finished = app.orchestrator.run(workflow['task']['task_id'])
    assert finished['task']['status'] == 'BLOCKED'
    blocked = finished['actions'][-1]
    assert blocked['result']['error_code'] == 'observation_missing'
    assert blocked['approvals'][0]['consumed_at'] is None
    assert not Path(write['target']).exists()


def test_only_independent_reads_overlap_and_writer_waits(app, monkeypatch):
    workflow = app.orchestrator.submit(GOAL)
    write = workflow['actions'][-1]
    app.orchestrator.approve_action(write['action_id'], write['action_hash'])
    pending = Barrier(2, timeout=5)

    def synchronized(original):
        def probe(args, ctx):
            pending.wait()
            assert not Path(write['target']).exists()
            return original(args, ctx)
        return probe

    for tool_id in ('system.stats', 'workspace.health'):
        _, specialist = app.registry.get(tool_id)
        monkeypatch.setattr(specialist, 'run', synchronized(specialist.run))
    finished = app.orchestrator.run(workflow['task']['task_id'])
    assert finished['task']['status'] == 'SUCCEEDED'
    assert Path(write['target']).is_file()


def test_verified_snapshot_and_approval_survive_restart_without_replay(data_root):
    with App.open(data_root) as app:
        workflow = app.orchestrator.submit(GOAL)
        task_id = workflow['task']['task_id']
        write = workflow['actions'][-1]
        app.orchestrator.approve_action(write['action_id'], write['action_hash'])

    with App.open(data_root) as app:
        assert task_id in app.orchestrator.recover()['resumable']
        assert not Path(write['target']).exists()
        finished = app.orchestrator.run(task_id)
        assert finished['task']['status'] == 'SUCCEEDED'
        checksum = finished['actions'][-1]['result']['output']['sha256']

    with App.open(data_root) as app:
        assert app.orchestrator.get_task(task_id)['actions'][-1]['result']['output']['sha256'] == checksum
        with pytest.raises(InvalidState):
            app.orchestrator.run(task_id)


@pytest.mark.parametrize('goal', ['/system-status', 'Show my PC status?', 'PC status sollu!', 'கணினி நிலையைச் சொல்'])
def test_local_status_runs_one_verified_observation_without_model_or_file(api_client, app, monkeypatch, goal):
    def forbidden(*args, **kwargs):
        pytest.fail('A local status check must not call a model')

    monkeypatch.setattr(app.orchestrator.router, 'plan', forbidden)
    client, csrf = api_client
    before = set(app.workspace.iterdir())
    response = request(client, csrf, '/api/tasks', {'goal': goal, 'locale': 'auto'})
    assert response.status_code == 201
    value = response.json()
    assert value['task']['status'] == 'SUCCEEDED'
    assert value['task']['provider_id'] == 'local-workflow'
    action, = value['actions']
    assert action['tool_id'] == 'system.stats'
    assert action['risk'] == 'R0' and not action['approvals']
    assert any(item['verifier'] == 'system.stats/1' and item['result'] == 'pass' for item in action['evidence'])
    assert action['result']['output']['stats']['logical_cpus'] >= 1
    assert set(app.workspace.iterdir()) == before


def test_local_status_respects_stop_and_does_not_partial_run_compound_requests(api_client, app):
    client, csrf = api_client
    app.orchestrator.emergency_stop()
    assert request(client, csrf, '/api/tasks', {'goal': '/system-status'}).status_code >= 400
    app.orchestrator.emergency_resume()
    result = request(client, csrf, '/api/tasks', {'goal': 'Check my PC status and email it'}).json()
    assert result['task']['status'] == 'BLOCKED'
    assert not result['actions']


@pytest.mark.parametrize('goal', [
    '/agent-check', 'PC and workspace check pannu!', 'கணினியையும் வேலை கோப்பகத்தையும் சரிபார்',
])
def test_agent_check_runs_only_two_verified_local_reads(api_client, goal):
    client, csrf = api_client
    response = request(client, csrf, '/api/tasks', {'goal': goal})
    assert response.status_code == 201
    value = response.json()
    assert value['task']['provider_id'] == 'local-workflow'
    assert value['task']['status'] == 'SUCCEEDED'
    assert [(a['tool_id'], a['specialist'], a['risk'], a['target']) for a in value['actions']] == [
        ('system.stats', 'Local diagnostics', 'R0', None),
        ('workspace.health', 'Workspace inspection', 'R0', None),
    ]
    assert all(a['result']['status'] == 'succeeded' and a['evidence'][0]['result'] == 'pass'
               for a in value['actions'])
    assert value['actions'][1]['result']['output']['workspace_health']['directory_observed'] is True
