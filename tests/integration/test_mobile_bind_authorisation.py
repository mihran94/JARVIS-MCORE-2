"""The owner may authorise a non-loopback bind, and only from the desktop.

The companion API has no route for this on purpose, so a phone or a browser can never
widen the reach of the API. The desktop route is the owner's own entry point, and it
is audited.
"""

from __future__ import annotations


def _post(client, csrf, path, payload=None):
    return client.post(path, json=payload, headers={'X-Jarvis-CSRF': csrf})


def test_the_bind_status_is_reported_to_the_owner(api_client):
    client, _csrf = api_client
    response = client.get('/api/mobile/bind')
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['loopback_only_by_default'] is True
    assert 'authorisation' in body
    assert 'recorded_authorisations' in body


def test_the_owner_may_authorise_a_non_loopback_bind_and_revoke_it(api_client):
    client, csrf = api_client

    authorised = _post(
        client,
        csrf,
        '/api/mobile/bind/authorise',
        {'host': '192.168.1.20', 'reason': 'the owner phone on the home network', 'ttl_seconds': 900},
    )
    assert authorised.status_code == 200, authorised.text
    record = authorised.json()
    assert record['bind_host'] == '192.168.1.20'
    assert record['reason'] == 'the owner phone on the home network'
    assert record['revoked_at'] is None

    status = client.get('/api/mobile/bind').json()
    assert any(item['bind_host'] == '192.168.1.20' for item in status['recorded_authorisations'])

    revoked = _post(client, csrf, '/api/mobile/bind/revoke', {'host': '192.168.1.20'})
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()['revoked_at'] is not None


def test_a_loopback_address_needs_no_authorisation_and_is_refused(api_client):
    client, csrf = api_client
    response = _post(
        client, csrf, '/api/mobile/bind/authorise',
        {'host': '127.0.0.1', 'reason': 'the loopback server'},
    )
    assert response.status_code == 403, response.text
    assert response.json()['error_code'] == 'bind_not_authorised'


def test_an_authorisation_without_a_reason_is_refused(api_client):
    client, csrf = api_client
    response = _post(
        client, csrf, '/api/mobile/bind/authorise',
        {'host': '192.168.1.20', 'reason': '   '},
    )
    assert response.status_code in (400, 403, 422), response.text


def test_the_authorisation_needs_the_owner_session_and_the_csrf_token(api_factory):
    client, _csrf = api_factory(authenticated=False)
    assert client.get('/api/mobile/bind').status_code in (401, 403)

    authenticated, csrf = api_factory(authenticated=True)
    without = authenticated.post(
        '/api/mobile/bind/authorise',
        json={'host': '192.168.1.20', 'reason': 'no csrf token'},
    )
    assert without.status_code == 403, without.text
    assert without.json()['error_code'] == 'csrf_failed'


def test_the_authorisation_is_audited(api_client):
    client, csrf = api_client
    _post(
        client, csrf, '/api/mobile/bind/authorise',
        {'host': '192.168.1.21', 'reason': 'audited'},
    )
    events = client.get('/api/audit?limit=100').json()['events']
    kinds = {event.get('event') for event in events}
    assert 'mobile_bind_authorised' in kinds


def test_revoking_an_authorisation_that_does_not_exist_is_refused(api_client):
    client, csrf = api_client
    response = _post(client, csrf, '/api/mobile/bind/revoke', {'host': '203.0.113.9'})
    assert response.status_code == 404, response.text
