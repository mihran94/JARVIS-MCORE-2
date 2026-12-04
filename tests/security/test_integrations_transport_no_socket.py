"""The default wiring opens no socket.

The socket constructor and the request method of the HTTP client are replaced by
functions that raise. Any attempt to open a socket or to make a request therefore
fails the test instead of passing silently.

The positive half of the proof is here too: with the explicit authorisation flag
and the credentials in place, the flow does try to open the loopback socket. The
socket is behind the gate, not behind an accident.
"""

from __future__ import annotations

import socket

import httpx
import pytest

from jarvis.core.errors import Refused
from jarvis.integrations import (
    GmailClient,
    GoogleCalendarClient,
    IntegrationStatus,
    build_default_registry,
)
from jarvis.integrations.transports import (
    GoogleOAuthClient,
    InMemoryCredentialStore,
    build_google_transports,
    build_integration_registry,
)

NOW = 1_700_000_000.0


def forbid(*args, **kwargs):
    """Any socket or request is a failure of this test."""
    raise AssertionError('a socket was opened or a request was made')


@pytest.fixture
def no_socket(monkeypatch):
    """Make every socket and every request fail."""
    monkeypatch.setattr(socket, 'socket', forbid)
    monkeypatch.setattr(httpx.Client, 'send', forbid)


def test_the_default_registry_opens_no_socket(no_socket):
    report = build_default_registry().capability_report()

    assert report['counts']['disabled'] == 6
    assert report['counts']['available'] == 0


def test_a_disabled_integration_opens_no_socket(no_socket):
    client = GoogleCalendarClient(clock=lambda: NOW)

    result = client.list_events(time_min=NOW, time_max=NOW + 3600)

    assert result.status is IntegrationStatus.DISABLED
    assert result.items() == []


def test_a_disabled_mail_integration_opens_no_socket(no_socket):
    client = GmailClient(clock=lambda: NOW)

    result = client.create_draft(to='friend@example.com', subject='Hello', body='Body')

    assert result.status is IntegrationStatus.DISABLED


def test_the_transport_package_can_be_imported_without_a_socket(no_socket):
    import importlib

    module = importlib.import_module('jarvis.integrations.transports')

    assert module.capability_report()['package'] == 'integrations.transports'


def test_building_the_transports_opens_no_socket(no_socket):
    transports = build_google_transports(
        oauth_client=GoogleOAuthClient(clock=lambda: NOW),
        clock=lambda: NOW,
    )

    assert transports.transport is not None


def test_building_the_registry_opens_no_socket(no_socket):
    transports = build_google_transports(
        oauth_client=GoogleOAuthClient(clock=lambda: NOW),
        clock=lambda: NOW,
    )

    registry = build_integration_registry(google=transports, enabled=True, clock=lambda: NOW)

    report = registry.capability_report()
    assert report['counts']['available'] == 0
    assert report['capabilities']['gmail']['status'] == IntegrationStatus.NOT_AUTHORISED.value


def test_the_authorisation_flow_opens_no_socket_without_the_flag(no_socket):
    client = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret='client-secret-value',
        authorised=False,
        store=InMemoryCredentialStore(),
        clock=lambda: NOW,
    )

    with pytest.raises(Refused) as failure:
        client.authorise(services=['calendar'])

    assert failure.value.code == 'google_oauth_not_authorised'


def test_the_authorisation_flow_opens_no_socket_without_the_credentials(no_socket):
    client = GoogleOAuthClient(
        authorised=True,
        store=InMemoryCredentialStore(),
        clock=lambda: NOW,
    )

    with pytest.raises(Refused) as failure:
        client.authorise(services=['calendar'])

    assert failure.value.code == 'google_oauth_credentials_missing'


def test_the_authorisation_flow_opens_no_socket_without_the_store(no_socket):
    client = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret='client-secret-value',
        authorised=True,
        clock=lambda: NOW,
    )

    with pytest.raises(Refused) as failure:
        client.authorise(services=['calendar'])

    assert failure.value.code == 'google_oauth_store_missing'


def test_a_call_without_a_grant_opens_no_socket(no_socket):
    oauth = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret='client-secret-value',
        authorised=True,
        store=InMemoryCredentialStore(),
        clock=lambda: NOW,
    )
    transports = build_google_transports(oauth_client=oauth, clock=lambda: NOW)

    with pytest.raises(Refused) as failure:
        transports.transport.list_calendar_events(
            calendar_id='primary', time_min=NOW, time_max=NOW + 3600, limit=5
        )

    assert failure.value.code == 'google_not_authorised'


def test_the_socket_is_opened_only_behind_the_explicit_authorisation(no_socket):
    """The positive half: with everything injected the listener is reached."""
    client = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret='client-secret-value',
        authorised=True,
        store=InMemoryCredentialStore(),
        clock=lambda: NOW,
    )

    with pytest.raises(AssertionError):
        client.begin(services=['calendar'])
