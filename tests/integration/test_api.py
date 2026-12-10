"""Loopback API behaviour: real backend state, session required, CSRF on writes."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from jarvis.tasks.models import TaskStatus
from support import REPORT_GOAL, STATS_GOAL, action_by_tool, pending_actions

BASE = 'http://127.0.0.1:8765'


def post(client, csrf, path, payload=None):
    return client.post(path, json=payload, headers={'X-Jarvis-CSRF': csrf})


# ------------------------------------------------------------------- public
def test_health_needs_no_session(api_factory):
    client, _ = api_factory(authenticated=False)
    response = client.get('/health')
    assert response.status_code == 200
    body = response.json()
    assert body['status'] == 'ok'
    assert body['provider'] == 'mock'
    assert body['network_requests'] is False
    assert body['phase'] == 1


def test_hud_is_served(api_client):
    """The built React HUD is served at / with its hashed assets under /assets."""
    client, _ = api_client

    # The built HUD is a build artefact and is not committed. Check for it first, so a
    # checkout without a build reports an explicit skip rather than a false failure.
    dist = Path(__file__).resolve().parents[2] / 'apps' / 'hud' / 'dist'
    index = dist / 'index.html'
    if not index.is_file():
        pytest.skip('the HUD has not been built; run `npm run build` in apps/hud')

    response = client.get('/')
    assert response.status_code == 200
    assert 'JARVIS M-CORE 2.0' in response.text

    body = index.read_text(encoding='utf-8')
    asset_paths = re.findall(r'(?:src|href)="(/assets/[^"]+)"', body)
    assert asset_paths, 'the built index must reference its hashed assets'
    for asset in asset_paths:
        served = client.get(asset)
        assert served.status_code == 200, asset
        assert served.content


def test_hud_reports_clearly_when_not_built(app, monkeypatch, tmp_path):
    """A missing build must produce an actionable page, never a blank screen."""
    from fastapi.testclient import TestClient

    from jarvis.api import server as server_module

    monkeypatch.setattr(server_module, 'HUD_ROOT', tmp_path / 'no-hud')
    api = server_module.create_app(app, port=8765, serve_hud=True)
    client = TestClient(api, base_url=BASE)

    response = client.get('/')
    assert response.status_code == 503
    assert 'HUD not built' in response.text
    assert 'npm run build' in response.text


def test_security_headers_are_present(api_client):
    client, _ = api_client
    response = client.get('/api/status')
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    assert response.headers['X-Frame-Options'] == 'DENY'
    assert response.headers['Cache-Control'] == 'no-store'
    assert response.headers['Referrer-Policy'] == 'no-referrer'


# --------------------------------------------------------------------- reads
def test_session_endpoint_returns_csrf_token(api_client):
    client, csrf = api_client
    body = client.get('/api/session').json()
    assert body['owner_id'] == 'local-owner'
    assert body['csrf_token'] == csrf
    assert body['expires_at'] > 0


def test_system_reports_real_measurements(api_client):
    client, _ = api_client
    body = client.get('/api/system').json()
    # The OS is whatever this runner actually is. CI runs this on both Windows and Linux,
    # so asserting a single platform would fail on one of them.
    assert body['os'] in ('Windows', 'Linux', 'Darwin')
    assert body['logical_cpus'] >= 1
    assert body['disk_free_bytes'] > 0
    assert body['network_requests'] is False
    assert body['provider'] == 'mock'
    assert body['profile'] in ('lite', 'hybrid', 'ultra')


def test_system_network_totals_pass_through_without_active_probe(api_client, monkeypatch):
    client, _ = api_client
    totals = {'received_bytes': 12000, 'sent_bytes': 3400, 'sampled_at': 10.0}
    monkeypatch.setattr('jarvis.api.server.network_totals', lambda: totals)
    body = client.get('/api/system').json()
    assert body['network_totals'] == totals
    assert body['network_requests'] is False
    monkeypatch.setattr('jarvis.api.server.network_totals', lambda: None)
    assert client.get('/api/system').json()['network_totals'] is None


def test_capabilities_and_status(api_client):
    client, _ = api_client
    caps = client.get('/api/capabilities').json()
    assert caps['phase'] == 1
    tool_ids = {tool['tool_id'] for tool in caps['tools']}
    assert {'system.stats', 'system.report', 'workspace.create_file'} <= tool_ids
    assert 'control.type_text' in tool_ids
    assert 'control.browser_submit' in tool_ids

    status = client.get('/api/status').json()
    assert status['provider'] == 'mock'
    assert status['stopped'] is False
    assert status['audit']['chain']['intact'] is True


def test_memory_endpoint_is_owner_scoped_and_session_protected(api_client, api_factory):
    client, _ = api_client
    response = client.get('/api/memory')
    assert response.status_code == 200
    payload = response.json()
    assert payload['items'] == []
    assert payload['counts']

    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.get('/api/memory').status_code == 401


def test_openapi_is_generated_but_session_protected(api_client, api_factory):
    client, _ = api_client
    assert client.get('/api/openapi.json').status_code == 200

    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.get('/api/openapi.json').status_code == 401


# -------------------------------------------------------------------- writes
def test_full_workflow_over_http(api_client):
    client, csrf = api_client

    created = post(client, csrf, '/api/tasks', {'goal': REPORT_GOAL, 'locale': 'en', 'source': 'api'})
    assert created.status_code == 201, created.text
    task = created.json()
    task_id = task['task']['task_id']
    assert task['task']['status'] == TaskStatus.WAITING_APPROVAL.value

    pending = pending_actions(task)[0]
    approved = post(
        client, csrf, f"/api/actions/{pending['action_id']}/approve", {'action_hash': pending['action_hash']}
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()['task']['status'] == TaskStatus.QUEUED.value

    ran = post(client, csrf, f'/api/tasks/{task_id}/run')
    assert ran.status_code == 200, ran.text
    final = ran.json()
    assert final['task']['status'] == TaskStatus.SUCCEEDED.value

    report = action_by_tool(final, 'system.report')
    assert report['result']['output']['verified'] is True
    assert Path(report['result']['output']['path']).is_file()

    fetched = client.get(f'/api/tasks/{task_id}')
    assert fetched.status_code == 200
    assert fetched.json()['task']['status'] == TaskStatus.SUCCEEDED.value


def test_read_only_task_runs_without_approval(api_client):
    client, csrf = api_client
    task = post(client, csrf, '/api/tasks', {'goal': STATS_GOAL}).json()
    assert task['task']['status'] == TaskStatus.QUEUED.value
    ran = post(client, csrf, f"/api/tasks/{task['task']['task_id']}/run")
    assert ran.json()['task']['status'] == TaskStatus.SUCCEEDED.value


def test_deny_over_http(api_client):
    client, csrf = api_client
    task = post(client, csrf, '/api/tasks', {'goal': REPORT_GOAL}).json()
    pending = pending_actions(task)[0]
    denied = post(client, csrf, f"/api/actions/{pending['action_id']}/deny")
    assert denied.status_code == 200
    assert denied.json()['task']['status'] == TaskStatus.CANCELLED.value


def test_approve_with_wrong_hash_is_403(api_client):
    client, csrf = api_client
    task = post(client, csrf, '/api/tasks', {'goal': REPORT_GOAL}).json()
    pending = pending_actions(task)[0]
    response = post(
        client, csrf, f"/api/actions/{pending['action_id']}/approve", {'action_hash': '0' * 64}
    )
    assert response.status_code == 403
    assert response.json()['error_code'] == 'refused'


def test_approve_with_malformed_hash_is_422(api_client):
    client, csrf = api_client
    task = post(client, csrf, '/api/tasks', {'goal': REPORT_GOAL}).json()
    pending = pending_actions(task)[0]
    response = post(client, csrf, f"/api/actions/{pending['action_id']}/approve", {'action_hash': 'not-a-hash'})
    assert response.status_code == 422
    assert response.json()['error_code'] == 'request_invalid'


def test_unknown_task_is_404(api_client):
    client, _ = api_client
    response = client.get('/api/tasks/tsk_' + '0' * 32)
    assert response.status_code == 404
    assert response.json()['error_code'] == 'not_found'


def test_oversized_goal_is_422(api_client):
    client, csrf = api_client
    response = post(client, csrf, '/api/tasks', {'goal': 'a' * 5000})
    assert response.status_code == 422


def test_unknown_body_field_is_rejected(api_client):
    client, csrf = api_client
    response = post(client, csrf, '/api/tasks', {'goal': STATS_GOAL, 'shell': 'rm -rf /'})
    assert response.status_code == 422


def test_emergency_stop_and_resume_over_http(api_client):
    client, csrf = api_client
    stopped = post(client, csrf, '/api/emergency-stop')
    assert stopped.status_code == 200
    body = stopped.json()
    assert body['stopped'] is True
    assert body['audio'] == 'not_configured'

    blocked = post(client, csrf, '/api/tasks', {'goal': STATS_GOAL})
    assert blocked.status_code == 403
    assert blocked.json()['error_code'] == 'refused'

    resumed = post(client, csrf, '/api/emergency-resume')
    assert resumed.json()['stopped'] is False
    assert post(client, csrf, '/api/tasks', {'goal': STATS_GOAL}).status_code == 201


def test_audit_endpoint_reports_chain(api_client):
    client, csrf = api_client
    post(client, csrf, '/api/tasks', {'goal': STATS_GOAL})
    body = client.get('/api/audit?limit=20').json()
    assert body['chain']['intact'] is True
    assert body['count'] > 0
    assert any(event['event'] == 'task_received' for event in body['events'])


def test_logout_revokes_the_session(api_client):
    client, csrf = api_client
    assert client.get('/api/status').status_code == 200
    assert post(client, csrf, '/api/auth/logout').status_code == 200
    assert client.get('/api/status').status_code == 401


# -------------------------------------------------------------------- stream
# Two TestClient quirks are handled here, neither is a product behaviour:
#  * the WebSocket transport hard-codes ``Host: testserver``, so Host is set explicitly;
#  * it does not forward the cookie jar on the handshake, so the session cookie is passed
#    explicitly. A browser sends the SameSite=Strict cookie on a same-site WS handshake.
# Verified against a real uvicorn server during launch, not only here.
WS_HEADERS = {'Host': '127.0.0.1:8765'}


def _ws_headers(client) -> dict[str, str]:
    return {**WS_HEADERS, 'Cookie': f'jmc_session={client.cookies.get("jmc_session")}'}


def test_event_stream_sends_connected_then_updates(api_client):
    client, csrf = api_client
    with client.websocket_connect('/ws/events', headers=_ws_headers(client)) as socket:
        first = socket.receive_json()
        assert first['type'] == 'connected'

        task = post(client, csrf, '/api/tasks', {'goal': STATS_GOAL}).json()
        message = socket.receive_json()
        assert message['type'] == 'task_updated'
        assert message['task_id'] == task['task']['task_id']


def test_event_stream_rejects_a_foreign_host(api_client):
    from starlette.websockets import WebSocketDisconnect

    client, _ = api_client
    with pytest.raises(WebSocketDisconnect), client.websocket_connect('/ws/events', headers={'Host': 'evil.example'}):
        pass


@pytest.mark.parametrize(('goal', 'locale'), [
    ('Pc enna nadakutu', 'tanglish'),
    ('Bonjour, montre le statut système', 'fr'),
    ('கணினி நிலை என்ன', 'ta'),
    ('Show the computer status', 'en'),
])
def test_auto_task_locale(api_client, goal, locale):
    client, csrf = api_client
    response = post(client, csrf, '/api/tasks', {'goal': goal, 'locale': 'auto'})
    assert response.status_code == 201
    assert response.json()['task']['locale'] == locale
