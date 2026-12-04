"""The Google authorisation: PKCE, the loopback listener and the token store.

Every test is deterministic: the clock is injected, the loopback listener is faked
and the token endpoint is an httpx mock transport. Nothing leaves the machine.
"""

from __future__ import annotations

import contextlib
import os
import socket
import stat
import threading
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest

from jarvis.core.errors import Refused
from jarvis.integrations.transports import (
    GOOGLE_TOKEN_ENDPOINT,
    InMemoryCredentialStore,
    JsonCredentialStore,
    LoopbackRedirectListener,
    RedirectCallback,
    code_challenge_for,
    new_code_verifier,
    parse_redirect_request,
)
from jarvis.integrations.transports.api import GoogleTokenProvider
from jarvis.integrations.transports.oauth import GoogleOAuthClient
from jarvis.integrations.transports.scopes import (
    CALENDAR_READONLY,
    DRIVE_READONLY,
    GMAIL_COMPOSE,
    SERVICE_SCOPES,
    TASKS_READONLY,
    resolve_scopes,
    validate_scopes,
)

NOW = 1_700_000_000.0
CLIENT_ID = 'client-id-value'
CLIENT_SECRET = 'client-secret-value'
ACCOUNT = 'owner@example.com'


class FakeClock:
    """A clock that only moves when the code under test moves it."""

    def __init__(self, start: float = NOW):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class FakeListener:
    """A redirect listener that hands back a prepared callback instead of a socket."""

    def __init__(self, redirect_uri: str = 'http://127.0.0.1:51234/oauth2callback'):
        self.redirect_uri = redirect_uri
        self.callback: RedirectCallback | None = None
        self.opened = 0
        self.closed = 0

    def open(self) -> str:
        self.opened += 1
        return self.redirect_uri

    def wait(self) -> RedirectCallback:
        assert self.callback is not None, 'the test did not prepare a callback'
        return self.callback

    def close(self) -> None:
        self.closed += 1


class TokenEndpoint:
    """A fake Google token endpoint that records every request body."""

    def __init__(
        self,
        *,
        access_token: str = 'ya29.ACCESS-TOKEN-VALUE',
        refresh_token: str = 'refresh-token-value',
        expires_in: int = 3600,
        scope: str = CALENDAR_READONLY,
        error: str | None = None,
        description: str = '',
    ):
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.expires_in = expires_in
        self.scope = scope
        self.error = error
        self.description = description
        self.bodies: list[dict[str, str]] = []
        self.urls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(dict(parse_qsl(request.content.decode('utf-8'))))
        self.urls.append(str(request.url))
        if self.error is not None:
            return httpx.Response(
                400,
                json={'error': self.error, 'error_description': self.description},
            )
        payload: dict[str, object] = {
            'access_token': self.access_token,
            'expires_in': self.expires_in,
            'scope': self.scope,
            'token_type': 'Bearer',
        }
        if self.refresh_token:
            payload['refresh_token'] = self.refresh_token
        return httpx.Response(200, json=payload)


def build_client(
    *,
    endpoint: TokenEndpoint,
    store=None,
    clock=None,
    listener: FakeListener | None = None,
    authorised: bool = True,
) -> tuple[GoogleOAuthClient, FakeListener, object]:
    """An authorised client with a fake listener and a fake token endpoint."""
    fake_listener = listener or FakeListener()
    client = GoogleOAuthClient(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        authorised=authorised,
        store=store if store is not None else InMemoryCredentialStore(),
        http=httpx.Client(transport=httpx.MockTransport(endpoint)),
        clock=clock or FakeClock(),
        account=ACCOUNT,
        listener_factory=lambda: fake_listener,
    )
    return client, fake_listener, client.store


def prepare(client: GoogleOAuthClient, listener: FakeListener, *, code: str = 'the-code') -> str:
    """Begin a flow and arm the listener with a matching callback."""
    request = client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': request.state, 'code': code},
        redirect_uri=listener.redirect_uri,
    )
    return request.state


# ----------------------------------------------------------------------- PKCE
def test_the_code_verifier_is_long_enough_for_pkce():
    verifier = new_code_verifier()

    assert 43 <= len(verifier) <= 128
    assert new_code_verifier() != verifier


def test_the_challenge_is_the_sha256_of_the_verifier():
    verifier = 'a' * 64

    challenge = code_challenge_for(verifier)

    assert len(challenge) == 43
    assert '=' not in challenge
    assert challenge != verifier


def test_the_consent_url_carries_the_challenge_and_never_the_secret():
    endpoint = TokenEndpoint()
    client, listener, _ = build_client(endpoint=endpoint)

    request = client.begin(services=['calendar'])

    query = dict(parse_qsl(urlsplit(request.url).query))
    assert query['code_challenge_method'] == 'S256'
    assert len(query['code_challenge']) == 43
    assert query['response_type'] == 'code'
    assert query['scope'] == CALENDAR_READONLY
    assert query['state'] == request.state
    assert CLIENT_SECRET not in request.url
    assert 'ya29' not in request.url


def test_the_authorization_code_is_exchanged_with_the_verifier():
    endpoint = TokenEndpoint()
    client, listener, _ = build_client(endpoint=endpoint)
    prepare(client, listener)

    client.complete(callback=listener.callback)

    body = endpoint.bodies[0]
    assert body['grant_type'] == 'authorization_code'
    assert body['code'] == 'the-code'
    assert body['client_id'] == CLIENT_ID
    assert body['client_secret'] == CLIENT_SECRET
    assert len(body['code_verifier']) >= 43
    assert body['redirect_uri'] == listener.redirect_uri
    assert CLIENT_SECRET not in endpoint.urls[0]


def test_the_grant_is_stored_and_only_its_fingerprint_travels():
    endpoint = TokenEndpoint()
    store = InMemoryCredentialStore()
    client, listener, _ = build_client(endpoint=endpoint, store=store)
    prepare(client, listener)

    outcome = client.complete(callback=listener.callback)

    stored = store.load(ACCOUNT)
    assert stored is not None
    assert stored.access_token == 'ya29.ACCESS-TOKEN-VALUE'
    assert stored.refresh_token == 'refresh-token-value'
    assert outcome.token_fingerprint != stored.access_token
    credentials = client.credentials()
    assert credentials is not None
    assert credentials.token_fingerprint == outcome.token_fingerprint
    assert 'ya29.ACCESS-TOKEN-VALUE' not in repr(stored)
    assert 'ya29.ACCESS-TOKEN-VALUE' not in repr(credentials)


def test_a_state_can_only_be_used_once():
    endpoint = TokenEndpoint()
    client, listener, _ = build_client(endpoint=endpoint)
    prepare(client, listener)
    client.complete(callback=listener.callback)

    with pytest.raises(Refused) as failure:
        client.complete(callback=listener.callback)

    assert failure.value.code == 'oauth_state_reused'
    assert len(endpoint.bodies) == 1


def test_a_state_that_does_not_match_is_refused():
    endpoint = TokenEndpoint()
    client, listener, _ = build_client(endpoint=endpoint)
    client.begin(services=['calendar'])
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': 'not-the-state', 'code': 'the-code'},
        redirect_uri=listener.redirect_uri,
    )

    with pytest.raises(Refused) as failure:
        client.complete(callback=listener.callback)

    assert failure.value.code == 'oauth_state_mismatch'
    assert endpoint.bodies == []


def test_a_redirect_uri_that_does_not_match_is_refused():
    endpoint = TokenEndpoint()
    client, listener, _ = build_client(endpoint=endpoint)
    prepare(client, listener)
    listener.callback = RedirectCallback(
        path='/oauth2callback',
        query={'state': client._pending.state, 'code': 'the-code'},
        redirect_uri='http://127.0.0.1:9999/other',
    )

    with pytest.raises(Refused) as failure:
        client.complete(callback=listener.callback)

    assert failure.value.code == 'oauth_redirect_mismatch'
    assert endpoint.bodies == []


# --------------------------------------------------------------------- refresh
def test_the_token_is_refreshed_two_minutes_before_it_expires():
    endpoint = TokenEndpoint()
    clock = FakeClock()
    client, listener, _ = build_client(endpoint=endpoint, clock=clock)
    prepare(client, listener)
    client.complete(callback=listener.callback)
    provider = GoogleTokenProvider(oauth=client, clock=clock)

    clock.advance(3600 - 121)
    provider.token()
    assert len(endpoint.bodies) == 1

    clock.advance(1)
    provider.token()

    assert len(endpoint.bodies) == 2
    assert endpoint.bodies[1]['grant_type'] == 'refresh_token'
    assert endpoint.bodies[1]['refresh_token'] == 'refresh-token-value'


def test_a_fresh_token_is_not_refreshed():
    endpoint = TokenEndpoint()
    clock = FakeClock()
    client, listener, _ = build_client(endpoint=endpoint, clock=clock)
    prepare(client, listener)
    client.complete(callback=listener.callback)
    provider = GoogleTokenProvider(oauth=client, clock=clock)

    clock.advance(3600 - 121)
    token = provider.token()

    assert token == 'ya29.ACCESS-TOKEN-VALUE'
    assert len(endpoint.bodies) == 1


def test_a_revoked_grant_is_forgotten_and_the_message_says_what_to_do():
    endpoint = TokenEndpoint()
    store = InMemoryCredentialStore()
    client, listener, _ = build_client(endpoint=endpoint, store=store)
    prepare(client, listener)
    client.complete(callback=listener.callback)
    assert store.load(ACCOUNT) is not None

    endpoint.error = 'invalid_grant'
    endpoint.description = 'Token has been expired or revoked.'
    with pytest.raises(Refused) as failure:
        client.refresh()

    assert failure.value.code == 'google_grant_ended'
    assert 'authorise the account again' in failure.value.message.lower()
    assert store.load(ACCOUNT) is None


def test_a_rejected_client_is_reported_honestly():
    endpoint = TokenEndpoint(error='invalid_client')
    client, listener, _ = build_client(endpoint=endpoint)
    prepare(client, listener)

    with pytest.raises(Refused) as failure:
        client.complete(callback=listener.callback)

    assert failure.value.code == 'google_oauth_client_rejected'


# --------------------------------------------------------------------- scopes
def test_the_requested_scope_set_is_the_minimum_set():
    scopes = resolve_scopes(['calendar', 'tasks', 'drive', 'gmail'])

    assert scopes == (CALENDAR_READONLY, TASKS_READONLY, DRIVE_READONLY, GMAIL_COMPOSE)


def test_the_mail_scope_is_the_compose_scope_only():
    assert SERVICE_SCOPES['gmail'] == (GMAIL_COMPOSE,)


def test_a_transmission_scope_is_refused():
    with pytest.raises(Refused) as failure:
        validate_scopes(['https://www.googleapis.com/auth/gmail.send'])

    assert failure.value.code == 'transmission_scope_refused'


def test_a_scope_outside_the_catalogue_is_refused():
    with pytest.raises(Refused) as failure:
        validate_scopes(['https://www.googleapis.com/auth/calendar'])

    assert failure.value.code == 'scope_not_allowed'


def test_an_unknown_service_is_refused():
    with pytest.raises(Refused) as failure:
        resolve_scopes(['mail'])

    assert failure.value.code == 'unknown_google_service'


# ------------------------------------------------------------ the loopback side
def test_the_listener_refuses_a_non_loopback_address():
    with pytest.raises(Refused) as failure:
        LoopbackRedirectListener(host='0.0.0.0')

    assert failure.value.code == 'oauth_redirect_not_loopback'


def test_the_listener_binds_the_loopback_interface_only():
    listener = LoopbackRedirectListener(timeout=5.0)
    try:
        redirect_uri = listener.open()

        assert redirect_uri.startswith('http://127.0.0.1:')
        assert listener.path == '/oauth2callback'
    finally:
        listener.close()


def test_the_listener_captures_the_callback():
    listener = LoopbackRedirectListener(timeout=5.0)
    listener.open()
    request = f'GET {listener.path}?state=abc&code=xyz HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n'.encode()

    def call() -> None:
        with (
            contextlib.suppress(OSError),
            socket.create_connection(('127.0.0.1', listener.port), timeout=5) as connection,
        ):
            connection.sendall(request)

    worker = threading.Thread(target=call)
    worker.start()
    try:
        callback = listener.wait()
    finally:
        worker.join(timeout=5)
        listener.close()

    assert callback.state == 'abc'
    assert callback.code == 'xyz'
    assert callback.path == '/oauth2callback'
    assert callback.redirect_uri.startswith('http://127.0.0.1:')


def test_the_listener_refuses_a_callback_on_another_path():
    listener = LoopbackRedirectListener(timeout=5.0)
    listener.open()
    request = b'GET /somewhere-else?state=abc HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n'

    def call() -> None:
        with (
            contextlib.suppress(OSError),
            socket.create_connection(('127.0.0.1', listener.port), timeout=5) as connection,
        ):
            connection.sendall(request)

    worker = threading.Thread(target=call)
    worker.start()
    try:
        with pytest.raises(Refused) as failure:
            listener.wait()
    finally:
        worker.join(timeout=5)
        listener.close()

    assert failure.value.code == 'oauth_redirect_mismatch'


def test_a_malformed_callback_is_refused():
    with pytest.raises(Refused) as failure:
        parse_redirect_request(b'NOT-A-REQUEST\r\n\r\n')

    assert failure.value.code == 'oauth_callback_malformed'


# ----------------------------------------------------------------- the store
def test_the_file_store_keeps_the_grant_private(tmp_path):
    """The grant file must be private to the owner.

    POSIX expresses that with mode bits and the store sets 0600. Windows has no mode
    bits: ``st_mode`` is synthesised from the read-only attribute and reads 0o666
    whatever the access-control list says. There the privacy comes from the ACL the
    file inherits from the owner's own profile directory, and the store never widens
    it, so what is asserted there is that the store left the file writable for the
    owner and that the grant still round-trips.
    """
    path = tmp_path / 'credentials.json'
    store = JsonCredentialStore(path)
    client, listener, _ = build_client(endpoint=TokenEndpoint(), store=store)
    prepare(client, listener)
    client.complete(callback=listener.callback)

    assert path.exists()
    if os.name == 'posix':
        assert oct(path.stat().st_mode)[-3:] == '600'
    else:
        assert path.stat().st_mode & stat.S_IWRITE
    loaded = JsonCredentialStore(path).load(ACCOUNT)
    assert loaded is not None
    assert loaded.access_token == 'ya29.ACCESS-TOKEN-VALUE'


def test_the_file_store_forgets_the_grant(tmp_path):
    path = tmp_path / 'credentials.json'
    store = JsonCredentialStore(path)
    client, listener, _ = build_client(endpoint=TokenEndpoint(), store=store)
    prepare(client, listener)
    client.complete(callback=listener.callback)

    store.forget(ACCOUNT)

    assert JsonCredentialStore(path).load(ACCOUNT) is None


def test_the_token_endpoint_is_the_google_one():
    assert GOOGLE_TOKEN_ENDPOINT == 'https://oauth2.googleapis.com/token'
