"""The authorisation paths of the Google integration.

Refusal, isolation, authorisation and injection: the cases where the package has
to say no, has to forget, or has to keep a secret out of a message.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from jarvis.core.errors import Refused, UnsafePath
from jarvis.integrations import IntegrationStatus
from jarvis.integrations.transports import (
    GoogleOAuthClient,
    InMemoryCredentialStore,
    JsonCredentialStore,
    LoopbackRedirectListener,
    RedirectCallback,
    StoredToken,
    build_google_transports,
    build_integration_registry,
)
from jarvis.integrations.transports.scopes import validate_scopes
from support import make_file_symlink_or_skip

NOW = 1_700_000_000.0
ACCOUNT = 'owner@example.com'
ACCESS_TOKEN = 'ya29.ACCESS-TOKEN-VALUE'
CLIENT_SECRET = 'client-secret-value'

BODIES: list[str] = []


class FakeListener:
    """A redirect listener that hands back a prepared callback."""

    def __init__(self, redirect_uri: str = 'http://127.0.0.1:51234/oauth2callback'):
        self.redirect_uri = redirect_uri
        self.callback: RedirectCallback | None = None

    def open(self) -> str:
        return self.redirect_uri

    def wait(self) -> RedirectCallback:
        assert self.callback is not None
        return self.callback

    def close(self) -> None:
        return None


def token_endpoint(request: httpx.Request) -> httpx.Response:
    """A token endpoint that records the body it was given."""
    BODIES.append(request.content.decode('utf-8'))
    return httpx.Response(
        200,
        json={
            'access_token': ACCESS_TOKEN,
            'refresh_token': 'refresh-token-value',
            'expires_in': 3600,
            'scope': 'https://www.googleapis.com/auth/calendar.readonly',
        },
    )


def build_client(**kwargs) -> tuple[GoogleOAuthClient, FakeListener]:
    """An authorised client with a fake listener."""
    listener = FakeListener()
    settings: dict[str, object] = {
        'client_id': 'client-id-value',
        'client_secret': CLIENT_SECRET,
        'authorised': True,
        'store': InMemoryCredentialStore(),
        'http': httpx.Client(transport=httpx.MockTransport(token_endpoint)),
        'clock': lambda: NOW,
        'account': ACCOUNT,
        'listener_factory': lambda: listener,
    }
    settings.update(kwargs)
    return GoogleOAuthClient(**settings), listener


def grant(client: GoogleOAuthClient, scopes: tuple[str, ...]) -> InMemoryCredentialStore:
    """Put a live grant into the store of a client."""
    store = InMemoryCredentialStore()
    store.save(
        StoredToken(
            account=ACCOUNT,
            access_token=ACCESS_TOKEN,
            refresh_token='refresh-token-value',
            scopes=scopes,
            expires_at=NOW + 3600,
            obtained_at=NOW,
        )
    )
    client.store = store
    return store


# ------------------------------------------------------------------ the gate
def test_the_flow_refuses_without_the_authorisation_flag():
    client = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret=CLIENT_SECRET,
        authorised=False,
        store=InMemoryCredentialStore(),
        clock=lambda: NOW,
    )

    with pytest.raises(Refused) as failure:
        client.begin(services=['calendar'])

    assert failure.value.code == 'google_oauth_not_authorised'


def test_the_flow_refuses_without_the_client_id():
    client = GoogleOAuthClient(
        client_id=None,
        client_secret=CLIENT_SECRET,
        authorised=True,
        store=InMemoryCredentialStore(),
        clock=lambda: NOW,
    )

    with pytest.raises(Refused) as failure:
        client.begin(services=['calendar'])

    assert failure.value.code == 'google_oauth_client_id_missing'


def test_a_public_client_without_a_secret_may_authorise():
    """The desktop client type of a Google Cloud project has no client secret.

    The flow is a PKCE public-client flow, so the secret is optional and the existing
    client of an existing project can be used as it is.
    """
    client, _ = build_client(client_secret=None)

    assert client.capability()['status'] == 'available'
    assert client.capability()['public_client'] is True

    request = client.begin(services=['calendar'])

    assert request.url.startswith('https://accounts.google.com/o/oauth2/v2/auth?')
    assert 'code_challenge=' in request.url
    assert CLIENT_SECRET not in request.url
    assert 'client_secret' not in request.url


def test_a_public_client_sends_no_client_secret():
    BODIES.clear()
    client, listener = build_client(client_secret=None)
    request = client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': request.state, 'code': 'the-code'},
        redirect_uri=listener.redirect_uri,
    )

    client.complete(callback=listener.callback)

    assert 'client_secret' not in BODIES[0]


def test_the_flow_refuses_without_a_credential_store():
    client = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret=CLIENT_SECRET,
        authorised=True,
        store=None,
        clock=lambda: NOW,
    )

    with pytest.raises(Refused) as failure:
        client.begin(services=['calendar'])

    assert failure.value.code == 'google_oauth_store_missing'


def test_the_capability_of_the_flow_is_honest():
    assert GoogleOAuthClient().capability()['status'] == 'not_authorised'
    assert GoogleOAuthClient(authorised=True).capability()['status'] == 'not_configured'
    ready = GoogleOAuthClient(
        client_id='a', client_secret='b', authorised=True, store=InMemoryCredentialStore()
    )
    assert ready.capability()['status'] == 'available'
    assert ready.capability()['public_client'] is False


def test_a_scope_outside_the_catalogue_is_refused():
    with pytest.raises(Refused) as failure:
        validate_scopes(['https://www.googleapis.com/auth/drive'])

    assert failure.value.code == 'scope_not_allowed'


def test_the_flow_refuses_a_service_that_does_not_exist():
    client, _ = build_client()

    with pytest.raises(Refused) as failure:
        client.begin(services=['mail'])

    assert failure.value.code == 'unknown_google_service'


# --------------------------------------------------------------- the callback
def test_a_replayed_state_is_refused():
    client, listener = build_client()
    request = client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': request.state, 'code': 'the-code'},
        redirect_uri=listener.redirect_uri,
    )
    client.complete(callback=listener.callback)

    with pytest.raises(Refused) as failure:
        client.complete(callback=listener.callback)

    assert failure.value.code == 'oauth_state_reused'


def test_a_callback_with_a_foreign_state_is_refused():
    client, listener = build_client()
    client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': 'a-state-the-owner-never-saw', 'code': 'the-code'},
        redirect_uri=listener.redirect_uri,
    )

    with pytest.raises(Refused) as failure:
        client.complete(callback=listener.callback)

    assert failure.value.code == 'oauth_state_mismatch'


def test_a_callback_with_a_foreign_redirect_uri_is_refused():
    client, listener = build_client()
    request = client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': request.state, 'code': 'the-code'},
        redirect_uri='http://127.0.0.1:9999/other',
    )

    with pytest.raises(Refused) as failure:
        client.complete(callback=listener.callback)

    assert failure.value.code == 'oauth_redirect_mismatch'


def test_the_listener_refuses_an_address_that_is_not_loopback():
    with pytest.raises(Refused) as failure:
        LoopbackRedirectListener(host='0.0.0.0')

    assert failure.value.code == 'oauth_redirect_not_loopback'

    with pytest.raises(Refused) as failure:
        LoopbackRedirectListener(host='example.com')

    assert failure.value.code == 'oauth_redirect_not_loopback'


# ---------------------------------------------------------------- the secrets
def test_the_client_secret_never_leaves_the_request_body():
    BODIES.clear()
    client, listener = build_client()
    request = client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': request.state, 'code': 'the-code'},
        redirect_uri=listener.redirect_uri,
    )

    client.complete(callback=listener.callback)

    body = BODIES[0]
    assert CLIENT_SECRET in body
    assert 'client_secret=' in body


def test_the_grant_is_forgotten_when_google_ends_it():
    store = InMemoryCredentialStore()
    client, listener = build_client(store=store)
    request = client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': request.state, 'code': 'the-code'},
        redirect_uri=listener.redirect_uri,
    )
    client.complete(callback=listener.callback)
    assert store.load(ACCOUNT) is not None

    def revoked(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={'error': 'invalid_grant', 'error_description': 'Token has been expired or revoked.'},
        )

    client._http = httpx.Client(transport=httpx.MockTransport(revoked))
    with pytest.raises(Refused) as failure:
        client.refresh()

    assert failure.value.code == 'google_grant_ended'
    assert 'authorise the account again' in failure.value.message.lower()
    assert store.load(ACCOUNT) is None


def test_the_token_never_appears_in_a_message():
    client, _ = build_client()
    grant(client, ('https://www.googleapis.com/auth/calendar.readonly',))

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={'error': {'message': f'the token {ACCESS_TOKEN} is not valid'}},
        )

    client._http = httpx.Client(transport=httpx.MockTransport(failing))
    transports = build_google_transports(oauth_client=client, http=client._http, clock=lambda: NOW)

    with pytest.raises(Refused) as failure:
        transports.transport.list_calendar_events(
            calendar_id='primary', time_min=NOW, time_max=NOW + 3600, limit=5
        )

    assert ACCESS_TOKEN not in failure.value.message
    assert failure.value.code == 'provider_error'


def test_the_credential_file_refuses_a_symlink(tmp_path):
    real = tmp_path / 'real.json'
    real.write_text('{}', encoding='utf-8')
    link = tmp_path / 'link.json'
    make_file_symlink_or_skip(link, real)
    store = JsonCredentialStore(link)

    with pytest.raises(UnsafePath):
        store.load(ACCOUNT)


# --------------------------------------------------------------- the injection
def test_a_calendar_id_cannot_escape_its_path():
    client, _ = build_client()
    grant(client, ('https://www.googleapis.com/auth/calendar.readonly',))
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.raw_path)
        return httpx.Response(200, json={'items': []})

    client._http = httpx.Client(transport=httpx.MockTransport(handler))
    transports = build_google_transports(oauth_client=client, http=client._http, clock=lambda: NOW)

    transports.transport.list_calendar_events(
        calendar_id='../../admin',
        time_min=NOW,
        time_max=NOW + 3600,
        limit=5,
    )

    assert [raw.split(b'?')[0] for raw in seen] == [b'/calendar/v3/calendars/..%2F..%2Fadmin/events']


def test_an_untrusted_answer_cannot_change_the_shape_of_a_draft():
    client, _ = build_client()
    grant(client, ('https://www.googleapis.com/auth/gmail.compose',))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={'id': 'draft_1', 'unexpected': {'nested': True}})

    client._http = httpx.Client(transport=httpx.MockTransport(handler))
    transports = build_google_transports(oauth_client=client, http=client._http, clock=lambda: NOW)

    draft = transports.transport.create_draft(to='friend@example.com', subject='Hello', body='Body')

    assert set(draft) == {'draft_id', 'to', 'subject', 'body', 'created_at', 'source'}


# ---------------------------------------------------------------- the wiring
def test_the_registry_reports_the_google_integrations_as_unauthorised():
    client, _ = build_client()
    transports = build_google_transports(oauth_client=client, clock=lambda: NOW)

    registry = build_integration_registry(google=transports, enabled=True, clock=lambda: NOW)

    report = registry.capability_report()
    assert report['capabilities']['google_calendar']['status'] == IntegrationStatus.NOT_AUTHORISED.value
    assert report['counts']['not_authorised'] == 4


@pytest.mark.parametrize('operation', ['load', 'save', 'forget'])
def test_reported_credential_symlink_never_reads_or_writes(tmp_path, monkeypatch, operation):
    path = tmp_path / 'link.json'
    store = JsonCredentialStore(path)
    original = Path.is_symlink
    monkeypatch.setattr(Path, 'is_symlink', lambda candidate: candidate == path or original(candidate))
    def forbidden(*args, **kwargs):
        pytest.fail('Credential IO must not happen after symlink metadata is reported')
    monkeypatch.setattr(store, '_read', forbidden)
    monkeypatch.setattr(store, '_write', forbidden)
    with pytest.raises(UnsafePath):
        getattr(store, operation)(StoredToken(account=ACCOUNT, access_token='fixture') if operation == 'save' else ACCOUNT)
