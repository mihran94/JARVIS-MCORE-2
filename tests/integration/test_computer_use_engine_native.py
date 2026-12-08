import pytest

from jarvis.control.agent import AgentStep, ComputerUseAgent
from jarvis.control.sdk import ComputerUseEngine
from jarvis.core.errors import Refused


def test_agent_uses_real_task_broker_and_verifies_simulator_text(app):
    engine = ComputerUseEngine(app.control, adapter_id='simulator', orchestrator=app.orchestrator)
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('text', 'window'))
    target = engine.list_windows()[0]
    steps = iter([AgentStep(operation='type_text', text='Tamil தமிழ்', expected_text='Tamil தமிழ்'), AgentStep(operation='done')])

    class Planner:
        network = False

        def next_step(self, goal, observation):
            return next(steps)

    report = ComputerUseAgent(engine, Planner()).run(target, goal='type owner text', expected_text='Tamil தமிழ்')
    assert report['status'] == 'verified'
    assert report['steps'][0]['result']['status'] == 'succeeded'
    assert app.control.sessions.current().actions_used == 1


def test_observation_api_requires_owner_csrf_and_scoped_window_session(app, api_factory):
    endpoint = '/api/control/engine/observe'
    target = app.control.adapter('simulator').list_targets()[0].model_dump(mode='json')
    body = {'adapter_id': 'simulator', 'target': target, 'operation': 'inspect'}
    anon, _ = api_factory(authenticated=False)
    assert anon.post(endpoint, json=body).status_code == 401
    client, csrf = api_factory()
    assert client.post(endpoint, json=body).status_code == 403
    headers = {'X-Jarvis-CSRF': csrf}
    assert client.post(endpoint, json=body, headers=headers).status_code == 403
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
    assert client.post(endpoint, json=body, headers=headers).status_code == 200
    app.orchestrator.emergency_stop()
    assert client.post(endpoint, json=body, headers=headers).status_code == 403


def test_capture_revoked_during_native_read_is_discarded(app, tmp_path, monkeypatch):
    engine = ComputerUseEngine(app.control, adapter_id='simulator', orchestrator=app.orchestrator)
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
    target = engine.list_windows()[0]
    artifact = tmp_path / 'owned-native-capture.png'

    def capture(hwnd):
        artifact.write_bytes(b'fixture')
        app.control.emergency_stop(actor='test')
        return {'method': 'windows_graphics_capture', 'path': str(artifact)}

    monkeypatch.setattr(app.control.adapter('simulator'), 'capture_window_wgc', capture, raising=False)
    with pytest.raises(Refused):
        engine.capture_window(target)
    assert not artifact.exists()


def test_hud_emergency_stop_ends_the_control_lease_and_resume_does_not_reopen_it(app, api_factory):
    client, csrf = api_factory()
    headers = {'X-Jarvis-CSRF': csrf}
    body = {'allowed_apps': ['notepad'], 'allowed_categories': ['window']}
    assert client.post('/api/control/session', json=body, headers=headers).status_code == 201
    assert app.control.sessions.lease.holder is not None

    assert client.post('/api/emergency-stop', headers=headers).status_code == 200
    assert app.control.sessions.lease.holder is None
    assert app.control.sessions.current().state == 'stopped'
    assert client.post('/api/control/session', json=body, headers=headers).status_code == 403
    assert client.post('/api/control/session/resume', headers=headers).status_code == 403

    assert client.post('/api/emergency-resume', headers=headers).status_code == 200
    target = app.control.adapter('simulator').list_targets()[0].model_dump(mode='json')
    request = {'adapter_id': 'simulator', 'target': target, 'operation': 'inspect'}
    assert client.post('/api/control/engine/observe', json=request, headers=headers).status_code == 403
    assert client.post('/api/control/session', json=body, headers=headers).status_code == 201
    assert client.post('/api/control/engine/observe', json=request, headers=headers).status_code == 200
