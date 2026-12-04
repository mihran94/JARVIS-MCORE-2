"""The Google authorisation-code flow with PKCE.

The flow is a real one: a loopback listener on the loopback interface, a single-use
state parameter, a strict redirect-URI match and a token exchange that travels in a
request body and never in a URL.

Nothing in this module can run until the owner injects a client id, a credential
store and the explicit authorisation flag. A client secret is optional: the flow is a
PKCE public-client flow, so a secret is sent only when the owner has one, and the
*desktop* client type of a Google Cloud project has none. The loopback socket is
opened after those checks, so the default wiring opens no socket at all.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import secrets
import socket
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode

from ...core.clock import now as clock_now
from ...core.errors import Refused
from ...core.hashing import constant_time_eq
from ...core.ids import new_nonce, token_fingerprint
from ..base import GoogleCredentials
from ._http import HTTPX_ERRORS, SecretScrubber, require_httpx, safe_json
from .credentials import CredentialStore, StoredToken
from .scopes import resolve_scopes, validate_scopes

#: Where the owner approves the grant.
GOOGLE_AUTHORISATION_ENDPOINT = 'https://accounts.google.com/o/oauth2/v2/auth'
#: Where the authorisation code and the refresh token are exchanged.
GOOGLE_TOKEN_ENDPOINT = 'https://oauth2.googleapis.com/token'

#: The only address the redirect listener may bind.
LOOPBACK_HOST = '127.0.0.1'
#: The path of the redirect listener.
LOOPBACK_REDIRECT_PATH = '/oauth2callback'
#: The largest callback the listener accepts.
MAX_REQUEST_BYTES = 8192
#: How long a pending authorisation stays usable.
PENDING_TTL_SECONDS = 600.0
#: How many used states are remembered, so a replay is reported as a replay.
USED_STATE_MEMORY = 32


def new_code_verifier() -> str:
    """A fresh PKCE code verifier."""
    return secrets.token_urlsafe(64)


def code_challenge_for(verifier: str) -> str:
    """The S256 challenge of a code verifier."""
    digest = hashlib.sha256(verifier.encode('ascii')).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')


def _is_loopback(host: str) -> bool:
    """True only for a literal loopback address."""
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class RedirectCallback:
    """The query the browser delivered to the loopback listener."""

    path: str
    query: dict[str, str] = field(default_factory=dict)
    redirect_uri: str = ''

    @property
    def state(self) -> str:
        """The state parameter of the callback."""
        return self.query.get('state', '')

    @property
    def code(self) -> str:
        """The authorisation code of the callback."""
        return self.query.get('code', '')

    @property
    def error(self) -> str:
        """The error the provider reported, if any."""
        return self.query.get('error', '')


def parse_redirect_request(raw: bytes) -> RedirectCallback:
    """Parse the request line of a loopback callback."""
    head = raw.split(b'\r\n\r\n', 1)[0].decode('latin-1', errors='replace')
    lines = head.split('\r\n')
    if not lines or not lines[0]:
        raise Refused('The authorisation callback was empty', code='oauth_callback_malformed')
    parts = lines[0].split(' ')
    if len(parts) < 2:
        raise Refused('The authorisation callback was malformed', code='oauth_callback_malformed')
    method, target = parts[0], parts[1]
    if method.upper() != 'GET':
        raise Refused('The authorisation callback must be a GET request', code='oauth_callback_malformed')
    path, _, query = target.partition('?')
    return RedirectCallback(path=path, query=dict(parse_qsl(query, keep_blank_values=True)))


def _read_request(connection: socket.socket) -> bytes:
    """Read the head of an HTTP request."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = connection.recv(4096)
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total > MAX_REQUEST_BYTES:
            raise Refused('The authorisation callback was too large', code='oauth_callback_malformed')
        if b'\r\n\r\n' in chunk:
            break
    return b''.join(chunks)


def _respond(connection: socket.socket, status: int, message: str) -> None:
    """Answer the browser with a short page."""
    body = f'<!doctype html><meta charset="utf-8"><title>JARVIS</title><p>{message}</p>'.encode()
    head = (
        f'HTTP/1.1 {status} {"OK" if status == 200 else "Error"}\r\n'
        'Content-Type: text/html; charset=utf-8\r\n'
        f'Content-Length: {len(body)}\r\n'
        'Connection: close\r\n\r\n'
    ).encode('ascii')
    writer = connection.makefile('wb')
    try:
        writer.write(head + body)
        writer.flush()
    finally:
        writer.close()


class LoopbackRedirectListener:
    """A one-shot HTTP listener that binds the loopback interface only.

    The listener is deliberately built on a raw socket: the bound address, the strict
    path check and the single accepted connection are all visible in the code, and
    nothing outside the loopback interface can reach it.
    """

    def __init__(
        self,
        *,
        host: str = LOOPBACK_HOST,
        port: int = 0,
        path: str = LOOPBACK_REDIRECT_PATH,
        timeout: float = 300.0,
    ):
        if not _is_loopback(host):
            raise Refused(
                'The redirect listener may only bind a loopback address',
                code='oauth_redirect_not_loopback',
            )
        self.host = host
        self.port = port
        self.path = path
        self.timeout = timeout
        self._socket: socket.socket | None = None

    @property
    def redirect_uri(self) -> str:
        """The URI the provider has to redirect to."""
        return f'http://{self.host}:{self.port}{self.path}'

    def open(self) -> str:
        """Bind the socket and return the redirect URI. Nothing else is contacted."""
        if self._socket is not None:
            return self.redirect_uri
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((self.host, self.port))
            sock.listen(1)
            sock.settimeout(self.timeout)
        except OSError as exc:
            sock.close()
            raise Refused(
                f'The loopback listener could not be opened: {exc}',
                code='oauth_listener_unavailable',
            ) from None
        self._socket = sock
        self.port = int(sock.getsockname()[1])
        return self.redirect_uri

    def wait(self) -> RedirectCallback:
        """Wait for the browser to deliver the authorisation code."""
        if self._socket is None:
            raise Refused('The loopback listener is not open', code='oauth_listener_closed')
        try:
            connection, address = self._socket.accept()
        except TimeoutError:
            raise Refused('The authorisation was not completed in time', code='oauth_callback_timeout') from None
        except OSError as exc:
            raise Refused(
                f'The loopback listener failed: {exc}',
                code='oauth_listener_failed',
            ) from None
        try:
            if not _is_loopback(str(address[0])):
                raise Refused(
                    'The authorisation callback did not come from the loopback interface',
                    code='oauth_callback_not_loopback',
                )
            connection.settimeout(self.timeout)
            callback = parse_redirect_request(_read_request(connection))
            if callback.path != self.path:
                _respond(connection, 404, 'Not found')
                raise Refused(
                    'The authorisation callback did not match the redirect path',
                    code='oauth_redirect_mismatch',
                )
            if callback.error:
                _respond(connection, 400, 'The authorisation was refused.')
                raise Refused(
                    f'The authorisation was refused by the provider: {callback.error}',
                    code='oauth_provider_refused',
                )
            _respond(connection, 200, 'The authorisation is complete. This window can be closed.')
            return RedirectCallback(
                path=callback.path,
                query=callback.query,
                redirect_uri=self.redirect_uri,
            )
        finally:
            connection.close()

    def close(self) -> None:
        """Close the listener."""
        if self._socket is not None:
            try:
                self._socket.close()
            finally:
                self._socket = None


@dataclass(frozen=True)
class AuthorizationRequest:
    """The authorisation the owner has to approve in a browser."""

    url: str
    redirect_uri: str
    state: str
    scopes: tuple[str, ...]
    expires_at: float


@dataclass(frozen=True)
class AuthorizationOutcome:
    """The result of a completed authorisation. It carries no secret."""

    account: str
    scopes: tuple[str, ...]
    expires_at: float | None
    token_fingerprint: str
    redirect_uri: str


@dataclass(frozen=True)
class _PendingAuthorization:
    """The single authorisation that may be completed."""

    state: str
    code_verifier: str
    redirect_uri: str
    scopes: tuple[str, ...]
    created_at: float


class GoogleOAuthClient:
    """The Google authorisation-code flow with PKCE.

    The client is inert until the owner injects a client id, a credential store and the
    explicit authorisation flag. A client secret is used when the owner has one and
    omitted when the OAuth client is a public client, which is what the *desktop*
    client type of a Google Cloud project is.
    """

    def __init__(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        authorised: bool = False,
        store: CredentialStore | None = None,
        http: Any | None = None,
        clock: Callable[[], float] = clock_now,
        account: str = 'owner@example.com',
        authorisation_endpoint: str = GOOGLE_AUTHORISATION_ENDPOINT,
        token_endpoint: str = GOOGLE_TOKEN_ENDPOINT,
        listener_factory: Callable[[], Any] | None = None,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.authorised = authorised
        self.store = store
        self.clock = clock
        self.account = account
        self.authorisation_endpoint = authorisation_endpoint
        self.token_endpoint = token_endpoint
        self.listener_factory = listener_factory
        self._http = http
        self._owns_http = False
        self._pending: _PendingAuthorization | None = None
        self._listener: Any | None = None
        self._used_states: list[str] = []
        self._outcome: AuthorizationOutcome | None = None
        self._error: Refused | None = None
        self._finished = threading.Event()
        self._scrubber = SecretScrubber([client_secret] if client_secret else [])

    # ------------------------------------------------------------------ status
    def capability(self) -> dict:
        """The honest status of the authorisation."""
        if not self.authorised:
            return {'status': 'not_authorised', 'reason': 'google_oauth_not_authorised'}
        if not self.client_id:
            return {'status': 'not_configured', 'reason': 'google_oauth_client_id_missing'}
        if self.store is None:
            return {'status': 'not_configured', 'reason': 'google_oauth_store_missing'}
        return {
            'status': 'available',
            'reason': 'authorised',
            # A public client is the *desktop* client type of a Google Cloud project: it has
            # no secret and relies on PKCE and the loopback redirect instead.
            'public_client': not bool(self.client_secret),
        }

    def _require_ready(self) -> None:
        """Refuse unless every prerequisite of the flow is present."""
        capability = self.capability()
        if capability['status'] == 'not_authorised':
            raise Refused(
                'The Google authorisation is not enabled for this owner',
                code='google_oauth_not_authorised',
            )
        if capability['status'] != 'available':
            raise Refused(
                f"The Google authorisation is not configured: {capability['reason']}",
                code=str(capability['reason']),
            )

    # ------------------------------------------------------------------- scopes
    def _resolve_scopes(
        self,
        *,
        services: Iterable[str] | None = None,
        scopes: Iterable[str] | None = None,
    ) -> tuple[str, ...]:
        """The minimum scope set of this authorisation."""
        if services is not None and scopes is not None:
            raise Refused(
                'Ask for the services or for the scopes, not for both',
                code='oauth_scope_request_ambiguous',
            )
        if scopes is not None:
            return validate_scopes(scopes)
        return resolve_scopes(services if services is not None else ('calendar', 'tasks', 'drive', 'gmail'))

    # -------------------------------------------------------------- the flow
    def begin(
        self,
        *,
        services: Iterable[str] | None = None,
        scopes: Iterable[str] | None = None,
    ) -> AuthorizationRequest:
        """Open the loopback listener and build the consent URL.

        This is the first step that touches the network, and only a loopback socket
        is opened.
        """
        self._require_ready()
        requested = self._resolve_scopes(services=services, scopes=scopes)
        listener = (self.listener_factory or LoopbackRedirectListener)()
        redirect_uri = listener.open()
        state = new_nonce()
        verifier = new_code_verifier()
        self._pending = _PendingAuthorization(
            state=state,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
            scopes=requested,
            created_at=self.clock(),
        )
        self._listener = listener
        url = self._consent_url(
            state=state,
            verifier=verifier,
            redirect_uri=redirect_uri,
            scopes=requested,
        )
        return AuthorizationRequest(
            url=url,
            redirect_uri=redirect_uri,
            state=state,
            scopes=requested,
            expires_at=self.clock() + PENDING_TTL_SECONDS,
        )

    def _consent_url(
        self,
        *,
        state: str,
        verifier: str,
        redirect_uri: str,
        scopes: Sequence[str],
    ) -> str:
        """The consent URL. It carries no secret: the challenge is public by design."""
        params = {
            'access_type': 'offline',
            'client_id': self.client_id or '',
            'code_challenge': code_challenge_for(verifier),
            'code_challenge_method': 'S256',
            'include_granted_scopes': 'true',
            'prompt': 'consent',
            'redirect_uri': redirect_uri,
            'response_type': 'code',
            'scope': ' '.join(scopes),
            'state': state,
        }
        return f'{self.authorisation_endpoint}?{urlencode(params)}'

    def await_callback(self) -> RedirectCallback:
        """Wait for the browser to deliver the authorisation code."""
        if self._listener is None:
            raise Refused('There is no authorisation waiting for a callback', code='oauth_no_pending_flow')
        return self._listener.wait()

    def complete(self, *, callback: RedirectCallback) -> AuthorizationOutcome:
        """Exchange the authorisation code for a token and store it."""
        self._require_ready()
        if callback.state and callback.state in self._used_states:
            raise Refused('The authorisation state was already used', code='oauth_state_reused')
        pending = self._pending
        if pending is None:
            raise Refused('There is no authorisation waiting to be completed', code='oauth_no_pending_flow')
        if self.clock() - pending.created_at > PENDING_TTL_SECONDS:
            self._pending = None
            raise Refused('The authorisation request expired; start it again', code='oauth_request_expired')
        if callback.redirect_uri and callback.redirect_uri != pending.redirect_uri:
            raise Refused(
                'The authorisation callback did not match the redirect URI',
                code='oauth_redirect_mismatch',
            )
        if not callback.state:
            raise Refused('The authorisation callback carried no state', code='oauth_state_mismatch')
        if not constant_time_eq(callback.state, pending.state):
            raise Refused('The authorisation state did not match', code='oauth_state_mismatch')
        self._remember_state(callback.state)
        self._pending = None
        if not callback.code:
            raise Refused('The authorisation callback carried no code', code='oauth_callback_malformed')
        body = {
            'client_id': self.client_id or '',
            'code': callback.code,
            'code_verifier': pending.code_verifier,
            'grant_type': 'authorization_code',
            'redirect_uri': pending.redirect_uri,
        }
        if self.client_secret:
            # A public client has no secret. Sending an empty one would be a credential
            # that does not exist, so the field is left out entirely.
            body['client_secret'] = self.client_secret
        payload = self._token_request(body, forget_on_invalid_grant=False)
        return self._store_token(
            payload,
            account=self.account,
            scopes=pending.scopes,
            redirect_uri=pending.redirect_uri,
        )

    def authorise(
        self,
        *,
        services: Iterable[str] | None = None,
        scopes: Iterable[str] | None = None,
    ) -> AuthorizationOutcome:
        """Run the whole flow: the listener, the callback and the exchange."""
        self.begin(services=services, scopes=scopes)
        callback = self.await_callback()
        return self.complete(callback=callback)

    def authorise_in_background(
        self,
        *,
        services: Iterable[str] | None = None,
        scopes: Iterable[str] | None = None,
    ) -> AuthorizationRequest:
        """Run the flow in a worker thread and return the consent URL at once."""
        request = self.begin(services=services, scopes=scopes)
        self._finished.clear()
        thread = threading.Thread(target=self._background_flow, daemon=True)
        thread.start()
        return request

    def _background_flow(self) -> None:
        try:
            callback = self.await_callback()
            self._outcome = self.complete(callback=callback)
        except Refused as exc:
            self._error = exc
        except Exception as exc:  # noqa: BLE001 - a worker thread reports, never crashes
            self._error = Refused(f'The authorisation failed: {type(exc).__name__}', code='oauth_failed')
        finally:
            self._finished.set()

    def wait_for_outcome(self, *, timeout: float | None = None) -> AuthorizationOutcome:
        """The outcome of a background authorisation."""
        if not self._finished.wait(timeout):
            raise Refused('The authorisation did not finish in time', code='oauth_callback_timeout')
        if self._error is not None:
            raise self._error
        if self._outcome is None:
            raise Refused('The authorisation did not produce a grant', code='oauth_failed')
        return self._outcome

    def _remember_state(self, state: str) -> None:
        self._used_states.append(state)
        if len(self._used_states) > USED_STATE_MEMORY:
            del self._used_states[:-USED_STATE_MEMORY]

    # ------------------------------------------------------------------ tokens
    def _http_client(self) -> Any:
        if self._http is None:
            require_httpx()
            import httpx

            self._http = httpx.Client(timeout=30.0)
            self._owns_http = True
        return self._http

    def _token_request(self, data: dict[str, str], *, forget_on_invalid_grant: bool) -> dict:
        """Exchange a code or a refresh token. The secrets travel in the body."""
        client = self._http_client()
        try:
            response = client.post(
                self.token_endpoint,
                data=data,
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
            )
        except HTTPX_ERRORS as exc:
            raise Refused(
                f'The Google token endpoint could not be reached: {self._scrubber.scrub(str(exc))}',
                code='oauth_endpoint_unreachable',
            ) from None
        if response.status_code >= 400:
            self._handle_token_error(response, forget_on_invalid_grant=forget_on_invalid_grant)
        payload = safe_json(response)
        if not payload.get('access_token'):
            raise Refused(
                'The Google token endpoint returned no access token',
                code='oauth_invalid_response',
            )
        return payload

    def _handle_token_error(self, response: Any, *, forget_on_invalid_grant: bool) -> None:
        """Turn a refused token request into an honest, actionable refusal."""
        payload = safe_json(response)
        error = str(payload.get('error') or '')
        description = str(payload.get('error_description') or '')
        if error == 'invalid_grant':
            if forget_on_invalid_grant:
                self.forget()
                raise Refused(
                    'Google ended this authorisation: the grant was revoked or it expired. '
                    'Authorise the account again to restore access.',
                    code='google_grant_ended',
                )
            raise Refused(
                'Google refused the authorisation code; start the authorisation again.',
                code='oauth_authorization_code_rejected',
            )
        if error in ('invalid_client', 'unauthorized_client'):
            raise Refused(
                'Google rejected the client id or the client secret',
                code='google_oauth_client_rejected',
            )
        detail = self._scrubber.scrub(f'{error}: {description}'.strip(': '))
        raise Refused(
            f'The Google token endpoint refused the authorisation: {detail}',
            code='oauth_token_request_refused',
        )

    def _store_token(
        self,
        payload: dict,
        *,
        account: str,
        scopes: Sequence[str],
        refresh_token: str | None = None,
        redirect_uri: str = '',
    ) -> AuthorizationOutcome:
        """Store a granted token and return the outcome without any secret."""
        access_token = str(payload['access_token'])
        self._scrubber.add(access_token)
        if refresh_token is None:
            candidate = payload.get('refresh_token')
            refresh_token = candidate if isinstance(candidate, str) and candidate else None
        expires_in = payload.get('expires_in')
        granted = payload.get('scope')
        granted_scopes = tuple(granted.split()) if isinstance(granted, str) and granted else tuple(scopes)
        now = self.clock()
        token = StoredToken(
            account=account,
            access_token=access_token,
            refresh_token=refresh_token,
            scopes=granted_scopes,
            expires_at=now + float(expires_in) if expires_in else None,
            obtained_at=now,
        )
        if self.store is None:
            raise Refused(
                'The Google authorisation has no credential store',
                code='google_oauth_store_missing',
            )
        self.store.save(token)
        return AuthorizationOutcome(
            account=account,
            scopes=granted_scopes,
            expires_at=token.expires_at,
            token_fingerprint=token_fingerprint(access_token),
            redirect_uri=redirect_uri,
        )

    def refresh(self, *, account: str | None = None) -> StoredToken:
        """Refresh the access token of an account."""
        self._require_ready()
        target = account or self.account
        stored = self.stored_token(target)
        if stored is None:
            raise Refused(
                'There is no stored Google authorisation to refresh',
                code='google_not_authorised',
            )
        if not stored.refresh_token:
            raise Refused(
                'The stored authorisation has no refresh token; authorise the account again',
                code='google_refresh_token_missing',
            )
        payload = self._token_request(
            {
                'client_id': self.client_id or '',
                'client_secret': self.client_secret or '',
                'grant_type': 'refresh_token',
                'refresh_token': stored.refresh_token,
            },
            forget_on_invalid_grant=True,
        )
        self._store_token(
            payload,
            account=target,
            scopes=stored.scopes,
            refresh_token=stored.refresh_token,
        )
        refreshed = self.stored_token(target)
        if refreshed is None:
            raise Refused('The refreshed authorisation could not be stored', code='google_not_authorised')
        return refreshed

    def stored_token(self, account: str | None = None) -> StoredToken | None:
        """The stored grant of an account, or None."""
        if self.store is None:
            return None
        return self.store.load(account or self.account)

    def credentials(self, account: str | None = None) -> GoogleCredentials | None:
        """The view of the stored grant that carries no secret, only a fingerprint."""
        stored = self.stored_token(account)
        if stored is None:
            return None
        return GoogleCredentials.from_token(
            account=stored.account,
            scopes=stored.scopes,
            token=stored.access_token,
            expires_at=stored.expires_at,
        )

    def forget(self, account: str | None = None) -> None:
        """Remove the grant of an account for good."""
        if self.store is None:
            return
        self.store.forget(account or self.account)

    def close(self) -> None:
        """Close the listener and the HTTP client."""
        if self._listener is not None:
            close = getattr(self._listener, 'close', None)
            if callable(close):
                close()
            self._listener = None
        if self._http is not None and self._owns_http:
            close = getattr(self._http, 'close', None)
            if callable(close):
                close()
        self._http = None
        self._owns_http = False


__all__ = [
    'GOOGLE_AUTHORISATION_ENDPOINT',
    'GOOGLE_TOKEN_ENDPOINT',
    'LOOPBACK_HOST',
    'LOOPBACK_REDIRECT_PATH',
    'MAX_REQUEST_BYTES',
    'PENDING_TTL_SECONDS',
    'AuthorizationOutcome',
    'AuthorizationRequest',
    'GoogleOAuthClient',
    'LoopbackRedirectListener',
    'RedirectCallback',
    'code_challenge_for',
    'new_code_verifier',
    'parse_redirect_request',
]
