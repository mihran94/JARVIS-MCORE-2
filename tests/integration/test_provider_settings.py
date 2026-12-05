"""The owner-facing provider settings: masked, local, and capped at zero.

Three things stand between a credential and a paid request: the credential itself,
the owner's switch, and the spending cap. None of them is visible to anybody else,
the value never leaves the machine, and the connection check never calls the vendor -
because a call to check the connection can itself cost money.
"""

from __future__ import annotations

import stat
from pathlib import Path

from jarvis.voice.settings import CAN_INCUR_CHARGES, PRIMARY_PROVIDER_ID

SECRET = 'a-credential-value-that-must-never-be-seen-again'


def test_the_provider_view_is_masked_and_names_the_primary(api_client):
    client, _ = api_client
    body = client.get('/api/providers').json()
    rows = body['providers']
    assert rows, 'the provider view must not be empty'
    assert rows[0]['provider_id'] == PRIMARY_PROVIDER_ID
    for row in rows:
        assert row['credential'] in ('present', 'missing')
        assert 'credential' not in row or isinstance(row['credential'], str)
        assert row['spending_cap'] == 0.0, 'the cap starts at zero'
        assert row['owner_enabled'] is False
        assert row['blocked_reason'], 'every provider must say why it is blocked'
    assert body['live_requests_possible'] is False


def test_a_credential_is_stored_and_never_answered_back(api_client, app):
    client, csrf = api_client
    response = client.post(
        '/api/providers/gemini_live',
        json={'credential': SECRET},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 200, response.text
    assert SECRET not in response.text
    row = response.json()['provider']
    assert row['credential'] == 'present'
    assert SECRET not in str(row)

    # The file the owner was told about is owner-private.
    path = Path(app.root) / 'credentials.json'
    assert path.is_file()
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600, f'the credential file is {oct(mode)}, not owner-only'


def test_the_credential_never_reaches_the_audit_log(api_client):
    client, csrf = api_client
    client.post(
        '/api/providers/gemini_live',
        json={'credential': SECRET},
        headers={'X-Jarvis-CSRF': csrf},
    )
    audit = client.get('/api/audit?limit=50').text
    assert SECRET not in audit


def test_the_owner_switch_and_the_cap_are_remembered(api_client):
    client, csrf = api_client
    headers = {'X-Jarvis-CSRF': csrf}
    client.post('/api/providers/gemini_live', json={'credential': SECRET}, headers=headers)
    client.post('/api/providers/gemini_live', json={'owner_enabled': True}, headers=headers)
    row = client.post(
        '/api/providers/gemini_live', json={'spending_cap': 0.0}, headers=headers
    ).json()['provider']
    assert row['owner_enabled'] is True
    assert row['spending_cap'] == 0.0
    # The cap is still zero, so a request that could cost money stays blocked.
    assert row['can_incur_charges'] is True
    assert row['blocked_reason'], 'a zero cap must keep the provider blocked'


def test_a_cap_that_is_raised_is_reported(api_client):
    client, csrf = api_client
    headers = {'X-Jarvis-CSRF': csrf}
    client.post('/api/providers/gemini_live', json={'credential': SECRET}, headers=headers)
    client.post('/api/providers/gemini_live', json={'owner_enabled': True}, headers=headers)
    row = client.post(
        '/api/providers/gemini_live', json={'spending_cap': 1.5}, headers=headers
    ).json()['provider']
    assert row['spending_cap'] == 1.5
    # The transport is still not wired, so nothing can be sent whatever the cap says.
    assert row['transport_available'] is False
    assert 'transport' in row['blocked_reason']


def test_an_unknown_provider_is_refused(api_client):
    client, csrf = api_client
    response = client.post(
        '/api/providers/not-a-provider',
        json={'owner_enabled': True},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 400
    assert 'Unknown' in response.text or 'unknown' in response.text


def test_an_empty_change_is_refused(api_client):
    client, csrf = api_client
    response = client.post('/api/providers/gemini_live', json={}, headers={'X-Jarvis-CSRF': csrf})
    assert response.status_code == 400


def test_the_local_provider_is_free_and_the_remote_ones_are_not():
    assert CAN_INCUR_CHARGES['local'] is False
    for provider_id in ('gemini_live', 'openai', 'minimax', 'groq'):
        assert CAN_INCUR_CHARGES[provider_id] is True, (
            f'{provider_id} bills for a request, so the zero cap must keep it blocked'
        )


def test_the_credential_can_be_forgotten(api_client):
    client, csrf = api_client
    headers = {'X-Jarvis-CSRF': csrf}
    client.post('/api/providers/gemini_live', json={'credential': SECRET}, headers=headers)
    row = client.post(
        '/api/providers/gemini_live', json={'clear_credential': True}, headers=headers
    ).json()['provider']
    assert row['credential'] == 'missing'
