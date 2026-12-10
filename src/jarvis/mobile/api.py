"""The mobile companion API: a framework-agnostic router with a FastAPI adapter.

What this module is
-------------------

A paired phone talks to the desktop over a reviewed, revocable credential. This
module is the whole HTTP surface of that conversation, expressed as a router
object that knows nothing about FastAPI, so it can be exercised without a
server, a socket or a browser. ``mount()`` adapts it to a FastAPI
application; the desktop app mounts it once, next to the HUD.

The authentication model
------------------------

Every route declares how it authenticates its caller:

``device``
    The caller presents the device credential (``X-Jarvis-Device-Id`` and
    ``X-Jarvis-Device-Token``) and holds the scopes the owner granted at
    pairing time.
``owner``
    The caller presents the owner session of the desktop application. The
    session is the one the local API already issues; nothing is re-implemented.
``public``
    The route runs before a device exists. There are exactly two of them and
    neither grants anything: asking to be paired, and redeeming the single-use
    pairing code.

State changes additionally require the device's CSRF-equivalent header: an
HMAC over the method, the path, the device id, a timestamp, a single-use nonce
and the exact request body, keyed with the device credential. A captured
request therefore cannot be replayed, and a cross-origin page cannot produce
the header at all. The owner's own state changes use the owner's CSRF header
from the existing session.

Signing a request from the phone
--------------------------------

The phone signs the exact bytes it sends, with the device credential as the
key:

    import hashlib
    import hmac

    def sign(token, method, path, device_id, timestamp, nonce, body):
        digest = hashlib.sha256(body).hexdigest()
        message = '\n'.join([method.upper(), path, device_id, str(timestamp), nonce, digest])
        return hmac.new(token.encode(), message.encode(), hashlib.sha256).hexdigest()

The headers are X-Jarvis-Device-Id, X-Jarvis-Device-Token,
X-Jarvis-Device-Timestamp, X-Jarvis-Device-Nonce and X-Jarvis-Device-Signature.
The path is the full request path, mount prefix included, and the body is the
exact byte body that is sent.

The transport policy
--------------------

The API is mounted on the loopback server. The companion never opens a
listener by itself: the injected transport does that, and only after the bind
policy has been checked. A non-loopback bind is refused unless the owner has
recorded an authorisation for that exact address.

What this module deliberately cannot do
----------------------------------------

* It cannot approve anything. ``POST /approvals/{action_id}`` records a
  request for the owner and leaves the action *proposed*; the owner approves in
  the desktop application, exactly as for any other task.
* It cannot reach the orchestrator's own approval path, the policy gateway or
  the tool broker. Every task it creates goes through the normal route.
* It cannot widen the transport. The bind authorisation is recorded by the
  owner in the desktop application, never over this API.

The audit trail
---------------

This module records ``mobile_pair_requested``, ``mobile_pair_approved``,
``mobile_pair_completed``, ``mobile_device_revoked``,
``mobile_bind_authorised`` and ``mobile_bind_revoked``. The approval
decision itself is recorded by the companion service as
``mobile_approval_requested`` with the decision ``owner_action_required``,
because that service owns the task view and the action state.
"""

from __future__ import annotations

import hashlib
import hmac
import inspect
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol

from ..core.errors import InvalidState, JarvisError, NotFound, Refused, ValidationFailed
from ..core.hashing import constant_time_eq, digest_bytes
from .binding import BindAuthorisation, BindPolicy, assert_bind_allowed, is_loopback
from .models import DeviceStatus, MobileScope, PairedDevice
from .pairing import DEFAULT_SCOPES
from .service import MobileCompanion

if TYPE_CHECKING:  # pragma: no cover - typing only, fastapi is an optional extra
    from fastapi import FastAPI

#: The device id of the caller.
DEVICE_ID_HEADER = 'X-Jarvis-Device-Id'
#: The short-lived device credential.
DEVICE_TOKEN_HEADER = 'X-Jarvis-Device-Token'
#: The unix seconds the request was signed at.
DEVICE_TIMESTAMP_HEADER = 'X-Jarvis-Device-Timestamp'
#: The single-use nonce of the signed request.
DEVICE_NONCE_HEADER = 'X-Jarvis-Device-Nonce'
#: The CSRF-equivalent header of the device: the HMAC of the request.
DEVICE_SIGNATURE_HEADER = 'X-Jarvis-Device-Signature'
#: The owner session cookie of the desktop application.
OWNER_COOKIE = 'jmc_session'
#: The owner CSRF header of the desktop application.
OWNER_CSRF_HEADER = 'X-Jarvis-CSRF'

#: The methods that change state and therefore need a proof of possession.
STATE_CHANGING_METHODS = frozenset({'POST', 'PUT', 'PATCH', 'DELETE'})

#: How far a signed request may be from the server clock, in seconds.
DEFAULT_SIGNATURE_SKEW = 300.0
#: How long a used nonce is remembered, in seconds.
NONCE_TTL_SECONDS = 900.0
#: How often the expired nonces are pruned.
NONCE_PRUNE_INTERVAL = 32


def signature_payload(
    *,
    method: str,
    path: str,
    device_id: str,
    timestamp: str,
    nonce: str,
    body: bytes = b'',
) -> bytes:
    """The exact bytes a device signs. Every field is unambiguous."""
    parts = (method.upper(), path, device_id, str(timestamp), nonce, digest_bytes(body))
    return '\n'.join(parts).encode('utf-8')


def sign_request(
    token: str,
    *,
    method: str,
    path: str,
    device_id: str,
    timestamp: str,
    nonce: str,
    body: bytes = b'',
) -> str:
    """Sign one request with the device credential.

    The key is the device credential itself, so a stolen database (which holds
    only the SHA-256 fingerprint) cannot forge a request.
    """
    message = signature_payload(
        method=method,
        path=path,
        device_id=device_id,
        timestamp=timestamp,
        nonce=nonce,
        body=body,
    )
    return hmac.new(token.encode('utf-8'), message, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class ApiRequest:
    """One request, with no framework attached to it."""

    method: str
    path: str
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = b''
    query: Mapping[str, str] = field(default_factory=dict)
    cookies: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, 'headers', {str(key).lower(): str(value) for key, value in dict(self.headers).items()})
        object.__setattr__(self, 'cookies', {str(key): str(value) for key, value in dict(self.cookies).items()})

    def header(self, name: str, default: str | None = None) -> str | None:
        """One header, case-insensitively."""
        return self.headers.get(str(name).lower(), default)

    def json(self) -> dict[str, Any]:
        """The body as a JSON object. Refuses anything else."""
        if not self.body:
            return {}
        try:
            payload = json.loads(self.body.decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as error:
            raise ValidationFailed('the request body is not valid JSON') from error
        if not isinstance(payload, dict):
            raise ValidationFailed('the request body must be a JSON object')
        return payload


@dataclass(frozen=True)
class ApiResponse:
    """One response, with no framework attached to it."""

    status: int = 200
    payload: dict[str, Any] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)


class AuthKind(StrEnum):
    """How a route authenticates its caller."""

    PUBLIC = 'public'
    DEVICE = 'device'
    OWNER = 'owner'


@dataclass(frozen=True)
class RequestContext:
    """What the router proved about the caller."""

    route: Route
    auth: AuthKind
    device: PairedDevice | None = None
    owner_id: str | None = None
    credential: str = ''
    params: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Route:
    """One route of the companion API."""

    method: str
    path: str
    handler: Callable[[RequestContext, ApiRequest], dict[str, Any]]
    auth: tuple[AuthKind, ...] = (AuthKind.DEVICE,)
    scopes: tuple[MobileScope, ...] = ()
    status: int = 200
    summary: str = ''

    @property
    def path_params(self) -> tuple[str, ...]:
        """The names of the path parameters of this route."""
        return tuple(
            part[1:-1] for part in self.path.split('/') if part.startswith('{') and part.endswith('}')
        )

    @property
    def state_changing(self) -> bool:
        """True when the route changes state and needs a proof of possession."""
        return self.method.upper() in STATE_CHANGING_METHODS

    def describe(self) -> dict[str, Any]:
        """The reviewable shape of this route."""
        return {
            'method': self.method.upper(),
            'path': self.path,
            'auth': [kind.value for kind in self.auth],
            'scopes': [scope.value for scope in self.scopes],
            'state_changing': self.state_changing,
            'status': self.status,
            'summary': self.summary,
        }


class OwnerAuthoriser(Protocol):
    """The owner side of the authentication model."""

    def authorise(self, request: ApiRequest, *, require_csrf: bool) -> str:
        """Return the owner id, or refuse."""
        ...


class SessionOwnerAuthoriser:
    """Owner authorisation through the owner session the desktop app already has.

    The session object is duck-typed on purpose: the companion package does not
    import the API package, so the two stay independent.
    """

    def __init__(
        self,
        session_auth: Any,
        *,
        cookie_name: str = OWNER_COOKIE,
        csrf_header: str = OWNER_CSRF_HEADER,
    ) -> None:
        self.session_auth = session_auth
        self.cookie_name = cookie_name
        self.csrf_header = csrf_header

    def authorise(self, request: ApiRequest, *, require_csrf: bool) -> str:
        """Return the owner id of the session, or refuse."""
        token = request.cookies.get(self.cookie_name)
        session = self.session_auth.lookup(token) if token else None
        if session is None:
            raise Refused('an owner session is required for this operation', code='unauthenticated')
        if require_csrf:
            presented = request.header(self.csrf_header)
            if not presented or not self.session_auth.csrf_matches(session, presented):
                raise Refused(
                    f'the {self.csrf_header} header is missing or invalid',
                    code='csrf_failed',
                )
        return str(session['owner_id'])


class Transport(Protocol):
    """The listener the companion API would use. It is always injected."""

    def bind(self, host: str, port: int) -> None:
        """Open the listener."""
        ...

    def close(self) -> None:
        """Close the listener."""
        ...


class NullTransport:
    """The default transport. It never opens a listener.

    With the default wiring there is nothing to reach and nothing to attack:
    the API is mounted on the loopback server the desktop app already runs.
    """

    def bind(self, host: str, port: int) -> None:
        raise Refused(
            'no mobile transport is configured; the companion API is mounted on the loopback server '
            'and does not open a listener of its own',
            code='transport_not_configured',
        )

    def close(self) -> None:
        return None


_STATUS_BY_CODE: dict[str, int] = {
    'unauthenticated': 401,
    'device_unknown': 401,
    'credential_invalid': 401,
    'credential_expired': 401,
    'device_revoked': 403,
    'device_not_paired': 403,
    'scope_not_granted': 403,
    'signature_required': 403,
    'signature_invalid': 403,
    'signature_expired': 403,
    'signature_replayed': 403,
    'csrf_failed': 403,
    'cross_device_refused': 403,
    'owner_auth_not_configured': 403,
    'pairing_code_invalid': 403,
    'transport_not_configured': 403,
    'bind_not_authorised': 403,
    'bind_authorisation_inactive': 403,
    'bind_host_required': 400,
}


def status_for(error: JarvisError) -> int:
    """The HTTP status of a refusal."""
    code = _STATUS_BY_CODE.get(error.code)
    if code is not None:
        return code
    if isinstance(error, NotFound):
        return 404
    if isinstance(error, InvalidState):
        return 409
    if isinstance(error, ValidationFailed):
        return 400
    if isinstance(error, Refused):
        return 403
    return 400


def _error_response(status: int, code: str, message: str) -> ApiResponse:
    return ApiResponse(status=status, payload={'error_code': code, 'message': message})


def _match_path(pattern: str, path: str) -> dict[str, str] | None:
    """Match a route pattern against a path, returning the path parameters."""
    expected = [part for part in pattern.split('/') if part]
    actual = [part for part in path.split('/') if part]
    if len(expected) != len(actual):
        return None
    params: dict[str, str] = {}
    for name, value in zip(expected, actual, strict=True):
        if name.startswith('{') and name.endswith('}'):
            params[name[1:-1]] = value
            continue
        if name != value:
            return None
    return params


def _parse_scopes(value: Any) -> tuple[MobileScope, ...] | None:
    """The scopes of a request body. None when the field was not sent."""
    if value is None:
        return None
    if isinstance(value, str):
        items: list[Any] = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise ValidationFailed('scopes must be a list of scope names')
    scopes: list[MobileScope] = []
    for item in items:
        try:
            scopes.append(MobileScope(str(item)))
        except ValueError as error:
            raise ValidationFailed(f'unknown scope: {item!r}') from error
    return tuple(scopes)


class MobileRouter:
    """The companion API, without a framework.

    The router holds the rules: which route needs which credential, which
    scope it needs, which proof of possession it needs and what it may do. It
    never opens a socket and never reaches the network.
    """

    def __init__(
        self,
        *,
        companion: MobileCompanion,
        owner_auth: OwnerAuthoriser | None = None,
        policy: BindPolicy | None = None,
        transport: Transport | None = None,
        clock: Callable[[], float] | None = None,
        signature_skew: float = DEFAULT_SIGNATURE_SKEW,
        prefix: str = '',
    ) -> None:
        self.companion = companion
        self.store = companion.store
        self.pairing = companion.pairing
        self.owner_auth = owner_auth
        self.policy = policy if policy is not None else BindPolicy()
        self.transport = transport if transport is not None else NullTransport()
        self.clock = clock if clock is not None else companion.clock
        self.signature_skew = float(signature_skew)
        self.prefix = prefix.strip('/')
        self.routes = self._build_routes()
        self._signed_requests = 0

    # ------------------------------------------------------------------- routes
    def _build_routes(self) -> tuple[Route, ...]:
        return (
            Route(
                method='POST',
                path='/pair/request',
                handler=self._pair_request,
                auth=(AuthKind.PUBLIC,),
                status=201,
                summary='Ask to be paired. Returns a request id and no credential.',
            ),
            Route(
                method='POST',
                path='/pair/approve',
                handler=self._pair_approve,
                auth=(AuthKind.OWNER,),
                summary='Owner approves a pairing request and receives a single-use code.',
            ),
            Route(
                method='POST',
                path='/pair/complete',
                handler=self._pair_complete,
                auth=(AuthKind.PUBLIC,),
                status=201,
                summary='Redeem the single-use code for a short-lived device credential.',
            ),
            Route(
                method='POST',
                path='/pair/revoke',
                handler=self._pair_revoke,
                auth=(AuthKind.DEVICE, AuthKind.OWNER),
                summary='Revoke a device. A device may revoke only itself.',
            ),
            Route(
                method='GET',
                path='/status',
                handler=self._status,
                auth=(AuthKind.DEVICE,),
                summary='The device status, its scopes and the transport policy.',
            ),
            Route(
                method='GET',
                path='/tasks',
                handler=self._list_tasks,
                auth=(AuthKind.DEVICE,),
                scopes=(MobileScope.READ_TASKS,),
                summary='The redacted task list.',
            ),
            Route(
                method='GET',
                path='/tasks/{task_id}',
                handler=self._task_status,
                auth=(AuthKind.DEVICE,),
                scopes=(MobileScope.READ_TASKS,),
                summary='The redacted state of one task.',
            ),
            Route(
                method='POST',
                path='/tasks',
                handler=self._create_task,
                auth=(AuthKind.DEVICE,),
                scopes=(MobileScope.REQUEST_TASK,),
                status=201,
                summary='Ask for a task to be created. It goes through the normal route.',
            ),
            Route(
                method='POST',
                path='/approvals/{action_id}',
                handler=self._request_approval,
                auth=(AuthKind.DEVICE,),
                scopes=(MobileScope.REQUEST_APPROVAL,),
                status=202,
                summary='Ask the owner to approve an action. It never approves.',
            ),
        )

    def relative_path(self, path: str) -> str | None:
        """The path without the mount prefix, or None when it is outside."""
        if not self.prefix:
            return path
        if path == '/' + self.prefix:
            return '/'
        if path.startswith('/' + self.prefix + '/'):
            return path[len(self.prefix) + 1 :]
        return None

    def full_path(self, route: Route) -> str:
        """The path of a route as it is reached when the router is mounted."""
        return (f'/{self.prefix}' if self.prefix else '') + route.path

    def match(self, method: str, path: str) -> tuple[Route, dict[str, str]] | None:
        """The route for a method and path, with its path parameters."""
        relative = self.relative_path(path)
        if relative is None:
            return None
        for route in self.routes:
            if route.method.upper() != method.upper():
                continue
            params = _match_path(route.path, relative)
            if params is not None:
                return route, params
        return None

    def _path_known(self, path: str) -> bool:
        relative = self.relative_path(path)
        if relative is None:
            return False
        return any(_match_path(route.path, relative) is not None for route in self.routes)

    # ----------------------------------------------------------------- dispatch
    def dispatch(self, request: ApiRequest) -> ApiResponse:
        """Run one request through the router. Never raises for a refusal."""
        found = self.match(request.method, request.path)
        if found is None:
            if self._path_known(request.path):
                return _error_response(
                    405,
                    'method_not_allowed',
                    f'{request.method.upper()} is not allowed on {request.path}',
                )
            return _error_response(404, 'not_found', f'no companion route matches {request.path}')
        route, params = found
        try:
            context = self._authenticate(route, request, params)
            payload = route.handler(context, request)
        except JarvisError as error:
            return _error_response(status_for(error), error.code, error.message)
        return ApiResponse(status=route.status, payload=dict(payload))

    def _candidate_kinds(self, route: Route, request: ApiRequest) -> tuple[AuthKind, ...]:
        """The authentications this request may use.

        A request that carries a device credential is a device request, and a
        request that carries an owner session is an owner request. The two are
        never interchangeable, so the reason of a refusal stays exact.
        """
        if AuthKind.DEVICE in route.auth and request.header(DEVICE_ID_HEADER) and request.header(DEVICE_TOKEN_HEADER):
            return (AuthKind.DEVICE,)
        if AuthKind.OWNER in route.auth and request.cookies.get(OWNER_COOKIE):
            return (AuthKind.OWNER,)
        return route.auth

    def _authenticate(self, route: Route, request: ApiRequest, params: Mapping[str, str]) -> RequestContext:
        """Prove who the caller is, for this route."""
        last: Refused | None = None
        for kind in self._candidate_kinds(route, request):
            try:
                if kind is AuthKind.PUBLIC:
                    return RequestContext(route=route, auth=kind, params=params)
                if kind is AuthKind.DEVICE:
                    device, credential = self._authenticate_device(route, request)
                    return RequestContext(
                        route=route,
                        auth=kind,
                        device=device,
                        credential=credential,
                        params=params,
                    )
                owner_id = self._authenticate_owner(route, request)
                return RequestContext(route=route, auth=kind, owner_id=owner_id, params=params)
            except Refused as error:
                last = error
        raise last if last is not None else Refused('the request could not be authenticated', code='unauthenticated')

    def _authenticate_device(self, route: Route, request: ApiRequest) -> tuple[PairedDevice, str]:
        """Check the device credential, the scopes and the proof of possession."""
        device_id = request.header(DEVICE_ID_HEADER)
        credential = request.header(DEVICE_TOKEN_HEADER)
        if not device_id or not credential:
            raise Refused('a device credential is required', code='unauthenticated')
        device = self.pairing.authenticate(device_id, credential)
        for scope in route.scopes:
            if not device.has_scope(scope):
                raise Refused(
                    f'the device was not granted the {scope.value} scope',
                    code='scope_not_granted',
                )
        if route.state_changing:
            self._verify_signature(request, device, credential)
        return device, credential

    def _authenticate_owner(self, route: Route, request: ApiRequest) -> str:
        """Check the owner session."""
        if self.owner_auth is None:
            raise Refused(
                'owner authorisation is not configured for this companion API',
                code='owner_auth_not_configured',
            )
        return self.owner_auth.authorise(request, require_csrf=route.state_changing)

    def _verify_signature(
        self,
        request: ApiRequest,
        device: PairedDevice,
        credential: str,
    ) -> None:
        """Check the CSRF-equivalent header of a state change."""
        timestamp = request.header(DEVICE_TIMESTAMP_HEADER)
        nonce = request.header(DEVICE_NONCE_HEADER)
        signature = request.header(DEVICE_SIGNATURE_HEADER)
        if not timestamp or not nonce or not signature:
            raise Refused(
                f'the {DEVICE_SIGNATURE_HEADER}, {DEVICE_TIMESTAMP_HEADER} and {DEVICE_NONCE_HEADER} '
                'headers are required for this state change',
                code='signature_required',
            )
        try:
            stamp = int(str(timestamp))
        except ValueError as error:
            raise Refused('the device timestamp header is not an integer', code='signature_invalid') from error
        now = self.clock()
        if abs(now - stamp) > self.signature_skew:
            raise Refused('the signed request is outside the accepted time window', code='signature_expired')
        expected = sign_request(
            credential,
            method=request.method,
            path=request.path,
            device_id=device.device_id,
            timestamp=str(timestamp),
            nonce=str(nonce),
            body=request.body,
        )
        if not constant_time_eq(expected, str(signature)):
            raise Refused('the request signature is not valid', code='signature_invalid')
        if not self.store.claim_nonce(
            device.device_id,
            str(nonce),
            used_at=now,
            expires_at=now + NONCE_TTL_SECONDS,
        ):
            raise Refused('this signed request has already been used', code='signature_replayed')
        self._signed_requests += 1
        if self._signed_requests % NONCE_PRUNE_INTERVAL == 0:
            self.store.prune_nonces(before=now - NONCE_TTL_SECONDS)

    # ------------------------------------------------------------------ handlers
    def _audit(
        self,
        event: str,
        *,
        actor: str,
        task_id: str | None = None,
        action_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        sink = self.companion.audit
        if sink is None:
            return
        sink.append(
            event=event,
            actor=actor,
            task_id=task_id,
            action_id=action_id,
            decision=decision,
            reason=reason,
            metadata=metadata,
        )

    def _pair_request(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """Ask to be paired. Nothing is granted here."""
        body = request.json()
        label = str(body.get('label') or '').strip()
        scopes = _parse_scopes(body.get('scopes'))
        pending = self.pairing.request_pairing(label, scopes=scopes if scopes is not None else DEFAULT_SCOPES)
        self._audit(
            'mobile_pair_requested',
            actor='mobile:unpaired',
            decision='pending_owner_approval',
            reason='pair_requested',
            metadata={
                'request_id': pending.device_id,
                'label': pending.label,
                'scopes': [scope.value for scope in pending.scopes],
            },
        )
        return {
            'request_id': pending.device_id,
            'label': pending.label,
            'status': pending.status.value,
            'scopes': [scope.value for scope in pending.scopes],
            'expires_at': pending.expires_at,
            'owner_action_required': True,
            'next': 'the owner approves this request in the desktop app and reads the single-use code',
        }

    def _pair_approve(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """The owner approves a pairing request and gets the single-use code."""
        body = request.json()
        request_id = str(body.get('request_id') or '').strip()
        if not request_id:
            raise ValidationFailed('the request_id field is required')
        scopes = _parse_scopes(body.get('scopes'))
        if scopes is None:
            scopes = self._requested_scopes(request_id)
        granted = self.pairing.approve_pairing(request_id, scopes=scopes)
        self._audit(
            'mobile_pair_approved',
            actor=context.owner_id or 'owner',
            decision='allow',
            reason='owner_approved_pairing',
            metadata={'request_id': request_id, 'scopes': granted['scopes']},
        )
        return granted

    def _requested_scopes(self, request_id: str) -> tuple[MobileScope, ...]:
        """The scopes the device asked for, used when the owner does not say."""
        pending = self.store.get_request(request_id)
        if pending is None:
            raise NotFound(f'Unknown pairing request: {request_id!r}')
        return pending.scopes or DEFAULT_SCOPES

    def _pair_complete(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """Redeem the single-use code for a short-lived credential."""
        body = request.json()
        request_id = str(body.get('request_id') or '').strip()
        code = str(body.get('code') or '')
        if not request_id or not code:
            raise ValidationFailed('the request_id and code fields are required')
        credential = self.pairing.complete_pairing(request_id, code)
        self._audit(
            'mobile_pair_completed',
            actor=f"mobile:{credential['device_id']}",
            decision='allow',
            reason='pairing_code_redeemed',
            metadata={'device_id': credential['device_id'], 'scopes': credential['scopes']},
        )
        return credential

    def _pair_revoke(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """Revoke a device. A device may revoke only itself."""
        body = request.json()
        target = str(body.get('device_id') or '').strip()
        if not target:
            raise ValidationFailed('the device_id field is required')
        if context.auth is AuthKind.DEVICE:
            if context.device is None or context.device.device_id != target:
                raise Refused('a device may only revoke itself', code='cross_device_refused')
            actor = f'mobile:{context.device.device_id}'
            reason = 'self_revocation'
        else:
            actor = context.owner_id or 'owner'
            reason = 'owner_revocation'
        revoked = self.pairing.revoke(target)
        self._audit(
            'mobile_device_revoked',
            actor=actor,
            decision='deny',
            reason=reason,
            metadata={'device_id': target},
        )
        return revoked

    def _status(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """The device status and the real transport policy."""
        status = self.companion.device_status(context.device.device_id, context.credential)
        status['bind'] = self.bind_status()
        return status

    def _list_tasks(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """The task list, redacted."""
        return self.companion.list_tasks(context.device.device_id, context.credential)

    def _task_status(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """The state of one task, redacted."""
        task_id = str(context.params.get('task_id') or '')
        return self.companion.task_status(context.device.device_id, context.credential, task_id)

    def _create_task(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """Ask for a task. It goes through the normal policy and approval flow."""
        body = request.json()
        goal = str(body.get('goal') or '')
        if not goal.strip():
            raise ValidationFailed('the goal field is required')
        return self.companion.request_task(context.device.device_id, context.credential, goal)

    def _request_approval(self, context: RequestContext, request: ApiRequest) -> dict[str, Any]:
        """Ask the owner to approve an action. The action stays *proposed*."""
        body = request.json()
        task_id = str(body.get('task_id') or '').strip()
        action_id = str(context.params.get('action_id') or '')
        if not task_id:
            raise ValidationFailed('the task_id field is required')
        return self.companion.request_approval(
            context.device.device_id,
            context.credential,
            task_id,
            action_id,
        )

    # ------------------------------------------------------------------- binding
    def bind_status(self) -> dict[str, Any]:
        """The bind policy and whether the current bind is authorised."""
        authorisation = self.store.get_bind_authorisation(self.policy.bind_host)
        recorded = [item.describe() for item in self.store.list_bind_authorisations()]
        try:
            host = assert_bind_allowed(self.policy, authorisation=authorisation, now=self.clock())
        except Refused as error:
            return {
                'policy': self.policy.describe(),
                'loopback_only_by_default': True,
                'authorisation': authorisation.describe() if authorisation is not None else None,
                'recorded_authorisations': recorded,
                'bind_allowed': False,
                'bind_host': None,
                'refusal_code': error.code,
                'refusal': error.message,
                'tunnel': 'not_implemented',
                'public_exposure': 'refused',
            }
        return {
            'policy': self.policy.describe(),
            'loopback_only_by_default': True,
            'authorisation': authorisation.describe() if authorisation is not None else None,
            'recorded_authorisations': recorded,
            'bind_allowed': True,
            'bind_host': host,
            'tunnel': 'not_implemented',
            'public_exposure': 'refused',
        }

    def start(self) -> dict[str, Any]:
        """Bind the injected transport, if the policy allows it.

        The policy is checked first, so a refused bind never reaches the
        transport and never opens a socket.
        """
        authorisation = self.store.get_bind_authorisation(self.policy.bind_host)
        host = assert_bind_allowed(self.policy, authorisation=authorisation, now=self.clock())
        self.transport.bind(host, self.policy.bind_port)
        return {'bind_host': host, 'bind_port': self.policy.bind_port, 'status': 'bound'}

    def authorise_bind(
        self,
        host: str,
        *,
        reason: str,
        owner_id: str,
        ttl: float = 3600.0,
    ) -> dict[str, Any]:
        """Record an owner authorisation for one non-loopback address.

        This is called by the desktop application, in process. There is no
        companion route for it, so neither a phone nor a browser can widen the
        reach of the API.
        """
        target = str(host).strip().lower()
        if not target:
            raise ValidationFailed('a bind host is required')
        if is_loopback(target):
            raise Refused('a loopback address needs no authorisation', code='bind_not_authorised')
        if not str(reason).strip():
            raise ValidationFailed('a reason is required for a bind authorisation')
        stamp = self.clock()
        record = BindAuthorisation(
            bind_host=target,
            owner_id=owner_id,
            reason=str(reason).strip(),
            authorised_at=stamp,
            expires_at=stamp + float(ttl),
        )
        self.store.record_bind_authorisation(record)
        self._audit(
            'mobile_bind_authorised',
            actor=owner_id,
            decision='allow',
            reason='owner_bind_authorisation',
            metadata={'bind_host': target, 'expires_at': record.expires_at},
        )
        return record.describe()

    def revoke_bind_authorisation(self, host: str, *, owner_id: str) -> dict[str, Any]:
        """Revoke a recorded bind authorisation."""
        target = str(host).strip().lower()
        stamp = self.clock()
        if not self.store.revoke_bind_authorisation(target, revoked_at=stamp):
            raise NotFound(f'No bind authorisation for {target!r}')
        self._audit(
            'mobile_bind_revoked',
            actor=owner_id,
            decision='deny',
            reason='owner_bind_revocation',
            metadata={'bind_host': target},
        )
        record = self.store.get_bind_authorisation(target)
        return record.describe() if record is not None else {'bind_host': target, 'revoked_at': stamp}

    # ------------------------------------------------------------------ reporting
    def device_list(self) -> list[dict[str, Any]]:
        """The safe projection of every paired device. The fingerprint is never included."""
        return [device.describe() for device in self.pairing.devices()]

    def pending_pairings(self) -> list[dict[str, Any]]:
        """The pairing requests that are still waiting for the owner.

        No code and no fingerprint is included: the owner sees the label, the
        scopes and the deadline, and nothing else.
        """
        return [
            {
                'request_id': request.request_id,
                'label': request.label,
                'status': request.status.value,
                'scopes': [scope.value for scope in request.scopes],
                'created_at': request.created_at,
                'expires_at': request.expires_at,
            }
            for request in self.store.list_requests(status=DeviceStatus.REQUESTED)
        ]

    def capability_report(self) -> dict[str, Any]:
        """The honest status of this API surface."""
        return capability_report(self)


def capability_report(router: MobileRouter | None = None) -> dict[str, Any]:
    """The honest status of the companion API surface.

    Without a router the static facts are reported. With one the real bind
    policy, the live routes and the device counters are reported.
    """
    routes = (
        [dict(route.describe(), path=router.full_path(route)) for route in router.routes] if router is not None else []
    )
    devices = (
        router.store.counts() if router is not None else {status.value: 0 for status in DeviceStatus}
    )
    bind = router.bind_status() if router is not None else {
        'policy': BindPolicy().describe(),
        'loopback_only_by_default': True,
        'authorisation': None,
        'bind_allowed': True,
        'bind_host': '127.0.0.1',
        'tunnel': 'not_implemented',
        'public_exposure': 'refused',
    }
    attached = router is not None and router.companion.orchestrator is not None
    return {
        'phase': 6,
        'surface': 'mobile_companion_api',
        'status': 'available' if router is not None else 'not_configured',
        'routes': routes,
        'auth': {
            'device_id_header': DEVICE_ID_HEADER,
            'device_token_header': DEVICE_TOKEN_HEADER,
            'signature_header': DEVICE_SIGNATURE_HEADER,
            'timestamp_header': DEVICE_TIMESTAMP_HEADER,
            'nonce_header': DEVICE_NONCE_HEADER,
            'signature_required_for': sorted(STATE_CHANGING_METHODS),
            'signature_clock_skew_seconds': router.signature_skew if router is not None else DEFAULT_SIGNATURE_SKEW,
            'replay_protection': 'timestamp window plus a single-use nonce',
            'owner_cookie': OWNER_COOKIE,
            'owner_csrf_header': OWNER_CSRF_HEADER,
        },
        'bind': bind,
        'transport': {
            'status': 'injected' if router is not None and not isinstance(router.transport, NullTransport) else 'not_configured',
            'listener_opened_by_this_package': False,
            'tunnel': 'not_implemented',
            'public_exposure': 'refused',
            'lan_exposure': 'owner_authorisation_required',
        },
        'devices': devices,
        'device_list': router.device_list() if router is not None else [],
        'pending_pairings': router.pending_pairings() if router is not None else [],
        'features': {
            'pairing': 'available',
            'revocation': 'available',
            'remote_task_status': 'available' if attached else 'not_configured',
            'scoped_approvals': 'owner_only',
            'device_approvals': 'not_implemented',
            'owner_bind_authorisation': 'available',
            'signed_state_changes': 'available',
        },
        'notes': [
            'A device can read task state and ask for work; it can never approve.',
            'Credentials are short lived and the owner can revoke a device at any time.',
            'State changes are signed and single use, so a captured request cannot be replayed.',
            'No LAN or public exposure by default and no tunnel: the API is mounted on loopback.',
            'A non-loopback bind needs a recorded owner authorisation for that exact address.',
            'No APK, installer or packaging exists.',
        ],
    }


def mount(
    app: FastAPI,
    companion: MobileCompanion | MobileRouter,
    *,
    prefix: str = '/mobile',
    owner_auth: OwnerAuthoriser | None = None,
    policy: BindPolicy | None = None,
    transport: Transport | None = None,
    clock: Callable[[], float] | None = None,
) -> MobileRouter:
    """Register the companion routes on a FastAPI application.

    The FastAPI import is local, because FastAPI is an optional extra and the
    mobile package must stay importable without it. The router is returned so
    the caller can read the capability report or record a bind authorisation.
    """
    root = '/' + str(prefix).strip('/')
    root = '' if root == '/' else root
    router = companion if isinstance(companion, MobileRouter) else MobileRouter(
        companion=companion,
        owner_auth=owner_auth,
        policy=policy,
        transport=transport,
        clock=clock,
        prefix=root,
    )
    if isinstance(companion, MobileRouter):
        router.prefix = root.strip('/')
    for route in router.routes:
        app.add_api_route(
            root + route.path,
            _endpoint_for(router, route),
            methods=[route.method.upper()],
            name=f'mobile_{route.method.lower()}_{_slug(route.path)}',
            status_code=route.status,
            summary=route.summary,
        )
    from fastapi.responses import HTMLResponse

    from .dashboard import CSP, HTML

    @app.get(root + '/dashboard', include_in_schema=False)
    def companion_dashboard() -> Any:
        return HTMLResponse(HTML, headers={
            'Cache-Control': 'no-store',
            'Content-Security-Policy': CSP,
            'Referrer-Policy': 'no-referrer',
            'X-Content-Type-Options': 'nosniff',
            'X-Frame-Options': 'DENY',
        })

    return router


def _slug(path: str) -> str:
    """A safe identifier for a route, used as the operation name."""
    return ''.join(char if char.isalnum() else '_' for char in path).strip('_')


def _endpoint_for(router: MobileRouter, route: Route) -> Any:
    """The FastAPI endpoint of one route. It only translates, the router decides."""
    from fastapi import Request
    from fastapi.responses import JSONResponse
    from starlette.concurrency import run_in_threadpool

    async def endpoint(**kwargs: Any) -> Any:
        request: Request = kwargs['request']
        body = await request.body()
        api_request = ApiRequest(
            method=request.method,
            path=request.url.path,
            headers={str(key).lower(): str(value) for key, value in request.headers.items()},
            body=body,
            query=dict(request.query_params),
            cookies=dict(request.cookies),
        )
        response = await run_in_threadpool(router.dispatch, api_request)
        return JSONResponse(
            status_code=response.status,
            content=response.payload,
            headers=dict(response.headers),
        )

    parameters = [inspect.Parameter('request', inspect.Parameter.KEYWORD_ONLY, annotation=Request)]
    parameters.extend(
        inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, annotation=str) for name in route.path_params
    )
    endpoint.__signature__ = inspect.Signature(parameters)
    endpoint.__name__ = f'mobile_{route.method.lower()}_{_slug(route.path)}'
    return endpoint


__all__ = [
    'DEFAULT_SIGNATURE_SKEW',
    'DEVICE_ID_HEADER',
    'DEVICE_NONCE_HEADER',
    'DEVICE_SIGNATURE_HEADER',
    'DEVICE_TIMESTAMP_HEADER',
    'DEVICE_TOKEN_HEADER',
    'OWNER_COOKIE',
    'OWNER_CSRF_HEADER',
    'STATE_CHANGING_METHODS',
    'ApiRequest',
    'ApiResponse',
    'AuthKind',
    'MobileRouter',
    'NullTransport',
    'OwnerAuthoriser',
    'RequestContext',
    'Route',
    'SessionOwnerAuthoriser',
    'Transport',
    'capability_report',
    'mount',
    'sign_request',
    'signature_payload',
    'status_for',
]
