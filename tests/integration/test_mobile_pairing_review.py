"""Desktop-owner review is deliberately narrower than the general companion API."""

from __future__ import annotations

from jarvis.mobile.models import DeviceStatus, MobileScope


def test_desktop_pairing_review_requires_owner_csrf_and_exact_id(app, api_factory):
    client, csrf = api_factory()
    guest, _ = api_factory(authenticated=False)
    phone = app.mobile.pairing.request_pairing('My iPhone', scopes=(MobileScope.READ_TASKS, MobileScope.REQUEST_TASK))
    other = app.mobile.pairing.request_pairing('Write-only request', scopes=(MobileScope.REQUEST_TASK,))
    path = '/api/mobile/pairing-review'
    assert guest.get(path).status_code == 401
    result = client.get(path).json()
    assert [row['request_id'] for row in result['requests']] == [phone.device_id]
    assert set(result['requests'][0]) == {'request_id', 'label', 'expires_at'}
    approve = f'{path}/{phone.device_id}/approve'
    assert client.post(approve, json={'confirmed_request_id': phone.device_id}).status_code == 403
    headers = {'X-Jarvis-CSRF': csrf}
    assert client.post(approve, headers=headers, json={'confirmed_request_id': other.device_id}).status_code == 400
    assert client.post(f'{path}/{other.device_id}/approve', headers=headers,
                       json={'confirmed_request_id': other.device_id}).status_code == 404
    assert app.mobile.store.get_request(phone.device_id).status == DeviceStatus.REQUESTED

    response = client.post(approve, headers=headers, json={'confirmed_request_id': phone.device_id})
    assert response.status_code == 200
    code = response.json()
    assert code['scopes'] == ['read:tasks']
    assert 'code' not in client.get(path).text
    app.mobile.pairing.complete_pairing(phone.device_id, code['code'])
    recorded = client.get(path).json()['devices']
    assert recorded[0]['scopes'] == ['read:tasks']
    assert recorded[0]['active'] is True
    assert 'token' not in recorded[0] and 'token_fingerprint' not in recorded[0]


def test_emergency_stop_blocks_new_pairing_grant(app, api_client):
    client, csrf = api_client
    phone = app.mobile.pairing.request_pairing('Local phone')
    app.orchestrator.emergency_stop()
    path = '/api/mobile/pairing-review'
    assert client.get(path).json()['can_pair'] is False
    response = client.post(f'{path}/{phone.device_id}/approve', headers={'X-Jarvis-CSRF': csrf},
                           json={'confirmed_request_id': phone.device_id})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'emergency_stopped'
    assert app.mobile.store.get_request(phone.device_id).status == DeviceStatus.REQUESTED
