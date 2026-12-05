"""The owner-facing provider settings: masked, local, and capped at zero.

Three things stand between a credential and a paid request: the credential itself,
the owner's switch, and the spending cap. None of them is visible to anybody else,
the value never leaves the machine, and the connection check never calls the vendor -
because a call to check the connection can itself cost money.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from jarvis.voice.settings import CAN_INCUR_CHARGES, PRIMARY_PROVIDER_ID

SECRET = 'a-credential-value-that-must-never-be-seen-again'


#: The principals that would make a credential readable by more than its owner.
BROAD_PRINCIPALS = (
    'EVERYONE',
    'BUILTIN\\USERS',
    'NT AUTHORITY\\AUTHENTICATED USERS',
    'USERS',
)


def _acl_principals(path: Path) -> set[str] | None:
    """The principals in the Windows access-control list of a path.

    Returns None when icacls is not available or cannot read the list, so the
    caller can skip that part with an explicit reason instead of pretending it
    was checked.
    """
    tool = shutil.which('icacls')
    if tool is None:
        return None
    completed = subprocess.run(  # noqa: S603 - a fixed argument vector, no shell
        [tool, str(path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    if completed.returncode != 0:
        return None
    name = path.name.lower()
    principals: set[str] = set()
    for line in completed.stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        lowered = stripped.lower()
        if 'successfully processed' in lowered or 'failed processing' in lowered:
            continue
        # The first line starts with the path itself, and a principal may contain
        # spaces, so the path is removed by its own name and the entry is then cut
        # at the permission marker.
        index = lowered.find(name)
        if index != -1:
            stripped = stripped[index + len(name) :]
        principal = stripped.rsplit(':(', 1)[0].strip().upper()
        if principal:
            principals.add(principal)
    return principals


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
    assert not path.is_symlink(), 'the credential file must not be a symlink'
    assert path.parent == Path(app.root), 'the credential belongs in the owner data root'

    if os.name == 'nt':
        # Windows does not honour POSIX mode bits: os.chmod only toggles the
        # read-only attribute, so the mode reads 0o666 whatever the store asks
        # for. What protects the file here is the access-control list it inherits
        # from the owner's private data directory, and the store never widens
        # that list. That is the property this asserts.
        assert path.stat().st_mode & stat.S_IWRITE, 'the owner must still be able to write it'
        principals = _acl_principals(path)
        if principals is None:
            pytest.skip('icacls is not available, so the access list could not be read')
        inherited = _acl_principals(path.parent) or set()
        widened = sorted(
            entry for entry in principals if entry in BROAD_PRINCIPALS and entry not in inherited
        )
        assert not widened, (
            f'the credential file grants access to {widened}, which its directory does not'
        )
    else:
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
