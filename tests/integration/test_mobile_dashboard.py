"""Public shell; actual access requires the exact desktop-reviewed device grant."""

from __future__ import annotations

import base64
import hashlib
import re


def test_dashboard_shell_does_not_grant_access(api_factory):
    phone, _ = api_factory(authenticated=False)
    page = phone.get('/mobile/dashboard')
    assert page.status_code == 200
    assert 'Read-only task status' in page.text
    assert page.headers['cache-control'] == 'no-store'
    assert page.headers['x-frame-options'] == 'DENY'
    assert page.headers['referrer-policy'] == 'no-referrer'
    policy = page.headers['content-security-policy']
    for tag in ('style', 'script'):
        content = re.search(f'<{tag}>(.*?)</{tag}>', page.text, re.DOTALL).group(1)
        digest = base64.b64encode(hashlib.sha256(content.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{digest}'" in policy
    assert "connect-src 'self'" in policy
    assert "form-action 'none'" in policy
    assert not phone.cookies
    assert phone.get('/mobile/tasks').status_code == 401
    assert phone.get('/api/session').status_code == 401
    assert phone.get('/mobile/dashboard', headers={'Host': 'external.example'}).status_code == 403


def test_phone_read_only_flow_from_request_to_revocation(api_factory):
    phone, _ = api_factory(authenticated=False)
    desktop, csrf = api_factory()
    request = phone.post('/mobile/pair/request', json={'label': 'Simulator', 'scopes': ['read:tasks']})
    assert request.status_code == 201
    request_id = request.json()['request_id']
    assert request.json()['owner_action_required'] is True
    assert 'code' not in request.json()
    assert phone.post('/mobile/pair/complete', json={'request_id': request_id, 'code': 'wrong'}).status_code >= 400

    owner_headers = {'X-Jarvis-CSRF': csrf}
    approval = desktop.post(
        f'/api/mobile/pairing-review/{request_id}/approve',
        headers=owner_headers, json={'confirmed_request_id': request_id},
    )
    assert approval.status_code == 200
    redemption = {'request_id': request_id, 'code': approval.json()['code']}
    completed = phone.post('/mobile/pair/complete', json=redemption)
    assert completed.status_code == 201
    key = completed.json()
    assert key['scopes'] == ['read:tasks']
    assert phone.post('/mobile/pair/complete', json=redemption).status_code >= 400
    device = {'X-Jarvis-Device-Id': key['device_id'], 'X-Jarvis-Device-Token': key['device_token']}
    assert phone.get('/mobile/tasks', headers=device).json()['tasks'] == []
    assert phone.get('/api/session', headers=device).status_code == 401
    assert phone.post('/mobile/tasks', headers=device, json={'goal': 'Not permitted'}).status_code == 403

    assert desktop.post('/mobile/pair/revoke', headers=owner_headers,
                        json={'device_id': key['device_id']}).status_code == 200
    assert phone.get('/mobile/tasks', headers=device).status_code == 403
