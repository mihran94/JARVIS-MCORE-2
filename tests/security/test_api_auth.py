"""Session authentication, CSRF, Origin and Host controls for the loopback API."""

from __future__ import annotations

import pytest

from jarvis.api.auth import CSRF_HEADER, SESSION_COOKIE
from jarvis.core.clock import now
from support import STATS_GOAL


def test_no_cookie_is_rejected_on_every_api_route(api_factory):
    client, _ = api_factory(authenticated=False)
    for path in ('/api/status', '/api/system', '/api/capabilities', '/api/tasks', '/api/audit'):
        assert client.get(path).status_code == 401, path
    for path in ('/api/tasks', '/api/emergency-stop', '/api/emergency-resume'):
        assert client.post(path, json={'goal': STATS_GOAL}).status_code == 401, path


def test_forged_cookie_is_rejected(api_factory):
    client, _ = api_factory(authenticated=False)
    response = client.get('/api/status', headers={'Cookie': f'{SESSION_COOKIE}=forged-value'})
    assert response.status_code == 401


def test_expired_session_is_rejected(api_client, app):
    client, _ = api_client
    with app.db.tx() as cur:
        cur.execute('UPDATE sessions SET expires_at = ?', (now() - 1,))
    assert client.get('/api/status').status_code == 401


def test_revoked_session_is_rejected(api_client, app):
    client, _ = api_client
    with app.db.tx() as cur:
        cur.execute('UPDATE sessions SET revoked_at = ?', (now(),))
    assert client.get('/api/status').status_code == 401


def test_state_change_without_csrf_header_is_rejected(api_client):
    client, _ = api_client
    response = client.post('/api/tasks', json={'goal': STATS_GOAL})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'csrf_failed'


def test_state_change_with_wrong_csrf_header_is_rejected(api_client):
    client, _ = api_client
    response = client.post(
        '/api/tasks', json={'goal': STATS_GOAL}, headers={CSRF_HEADER: '0' * 43}
    )
    assert response.status_code == 403
    assert response.json()['error_code'] == 'csrf_failed'


def test_reads_do_not_require_the_csrf_header(api_client):
    client, _ = api_client
    assert client.get('/api/status').status_code == 200


def test_foreign_origin_is_rejected(api_client):
    client, csrf = api_client
    response = client.get('/api/status', headers={'Origin': 'http://evil.example'})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'origin_not_allowed'

    posted = client.post(
        '/api/tasks',
        json={'goal': STATS_GOAL},
        headers={CSRF_HEADER: csrf, 'Origin': 'http://evil.example'},
    )
    assert posted.status_code == 403


def test_allowed_origin_is_accepted(api_client):
    client, csrf = api_client
    assert client.get('/api/status', headers={'Origin': 'http://127.0.0.1:8765'}).status_code == 200
    assert client.get('/api/status', headers={'Origin': 'http://localhost:8765'}).status_code == 200
    posted = client.post(
        '/api/tasks',
        json={'goal': STATS_GOAL},
        headers={CSRF_HEADER: csrf, 'Origin': 'http://127.0.0.1:8765'},
    )
    assert posted.status_code == 201


def test_dns_rebinding_host_header_is_rejected(api_client):
    """Binding to loopback is not enough: the Host header must name loopback."""
    client, _ = api_client
    response = client.get('/api/status', headers={'Host': 'jarvis.attacker.example'})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'host_not_allowed'


def test_health_still_checks_the_host_header(api_factory):
    client, _ = api_factory(authenticated=False)
    assert client.get('/health', headers={'Host': 'jarvis.attacker.example'}).status_code == 403


def create_api_for(app):
    from jarvis.api.server import create_app

    return create_app(app, port=8765, serve_hud=True)


def test_bootstrap_reuse_and_forgery(app):
    from fastapi.testclient import TestClient

    from jarvis.api.server import create_app

    api = create_app(app, port=8765, serve_hud=True)
    token = api.state.auth.issue_bootstrap()

    first = TestClient(api, base_url='http://127.0.0.1:8765')
    assert first.get(f'/auth/bootstrap?token={token}', follow_redirects=False).status_code == 303

    second = TestClient(api, base_url='http://127.0.0.1:8765')
    reused = second.get(f'/auth/bootstrap?token={token}', follow_redirects=False)
    assert reused.status_code == 403
    assert reused.json()['error_code'] == 'refused'
    assert second.get('/api/status').status_code == 401

    forged = TestClient(api, base_url='http://127.0.0.1:8765')
    assert forged.get('/auth/bootstrap?token=' + 'a' * 43, follow_redirects=False).status_code == 403


def test_expired_bootstrap_token_is_rejected(app):
    from fastapi.testclient import TestClient

    api = create_api_for(app)
    token = api.state.auth.issue_bootstrap()
    with app.db.tx() as cur:
        cur.execute('UPDATE bootstrap_tokens SET expires_at = ?', (now() - 1,))

    client = TestClient(api, base_url='http://127.0.0.1:8765')
    assert client.get(f'/auth/bootstrap?token={token}', follow_redirects=False).status_code == 403


def test_cookie_is_httponly_and_samesite_strict(app):
    from fastapi.testclient import TestClient

    api = create_api_for(app)
    token = api.state.auth.issue_bootstrap()
    client = TestClient(api, base_url='http://127.0.0.1:8765')
    response = client.get(f'/auth/bootstrap?token={token}', follow_redirects=False)
    header = response.headers['set-cookie']
    assert 'HttpOnly' in header
    assert 'SameSite=strict' in header.replace('Strict', 'strict')
    assert 'Path=/' in header


def test_raw_tokens_are_never_stored(app, api_client):
    """Only SHA-256 fingerprints are persisted; the session token itself is not in the DB."""
    client, csrf = api_client
    raw = client.cookies.get(SESSION_COOKIE)
    assert raw
    rows = app.db.query('SELECT token_fingerprint, csrf_token FROM sessions')
    assert rows
    for row in rows:
        assert len(row['token_fingerprint']) == 64
        assert row['token_fingerprint'] != raw
        assert raw not in row['token_fingerprint']
    # The CSRF token is a per-session value and is expected to be readable by the owner.
    assert any(row['csrf_token'] == csrf for row in rows)


def test_websocket_rejects_a_foreign_origin(api_client):
    from starlette.websockets import WebSocketDisconnect

    client, _ = api_client
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        '/ws/events', headers={'Host': '127.0.0.1:8765', 'Origin': 'http://evil.example'}
    ):
        pass


def test_loopback_binding_is_enforced():
    from jarvis.api.auth import assert_loopback
    from jarvis.core.errors import Refused

    for host in ('127.0.0.1', 'localhost', '::1'):
        assert_loopback(host)
    for host in ('0.0.0.0', '192.168.1.10', 'example.com', ''):
        with pytest.raises(Refused):
            assert_loopback(host)


def test_serve_refuses_a_non_loopback_host(app):
    from jarvis.api.server import serve
    from jarvis.core.errors import Refused

    with pytest.raises(Refused):
        serve(app, host='0.0.0.0', port=8765)
