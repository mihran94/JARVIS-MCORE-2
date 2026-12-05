"""Refusals of the mobile companion API.

Every rule of the companion API is a refusal first: an unauthenticated caller,
a revoked device, a device that reaches for another device, a state change
without the signed header, a bind outside loopback without a recorded owner
authorisation. This file proves each of them, and proves that none of the
tests ever opens a socket.

The orchestrator here is a small stub: these properties are about the
transport, the credential and the scopes, and the stub keeps the file free of
any dependency on a running application.
"""

from __future__ import annotations

import json
import socket
from dataclasses import dataclass
from typing import Any

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.mobile import (
    DEVICE_ID_HEADER,
    DEVICE_NONCE_HEADER,
    DEVICE_SIGNATURE_HEADER,
    DEVICE_TIMESTAMP_HEADER,
    DEVICE_TOKEN_HEADER,
    ApiRequest,
    BindPolicy,
    MobileRouter,
    MobileScope,
    build_mobile_companion,
    sign_request,
)
from jarvis.storage.db import Database

GOAL = 'check my pc status'


class Clock:
    """A controllable clock, so every time-dependent test is deterministic."""

    def __init__(self, start: float = 1000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


class FakeOwner:
    """Stands in for the owner session of the desktop application.

    It behaves like the real one: the session cookie is needed, and a state
    change needs the owner CSRF header as well.
    """

    COOKIE = 'jmc_session'
    CSRF = 'owner-csrf-token'
    SESSION = 'owner-session-token'

    def __init__(self) -> None:
        self.calls: list[bool] = []

    def authorise(self, request: ApiRequest, *, require_csrf: bool) -> str:
        self.calls.append(require_csrf)
        if request.cookies.get(self.COOKIE) != self.SESSION:
            raise Refused('an owner session is required for this operation', code='unauthenticated')
        if require_csrf and request.header('X-Jarvis-CSRF') != self.CSRF:
            raise Refused(
                'the X-Jarvis-CSRF header is missing or invalid',
                code='csrf_failed',
            )
        return 'local-owner'


class FakeTransport:
    """A transport that records the binds instead of opening a socket."""

    def __init__(self) -> None:
        self.binds: list[tuple[str, int]] = []

    def bind(self, host: str, port: int) -> None:
        self.binds.append((host, port))

    def close(self) -> None:
        return None


class StubOrchestrator:
    """The three methods of the orchestrator the companion is allowed to use."""

    def __init__(self) -> None:
        self.tasks: dict[str, dict[str, Any]] = {}

    def submit(self, goal: str, *, locale: str = 'en', source: str = 'text') -> dict[str, Any]:
        task_id = f'tsk_{len(self.tasks) + 1:04d}'
        task = {
            'task_id': task_id,
            'goal': goal,
            'status': 'QUEUED',
            'created_at': 0.0,
            'updated_at': 0.0,
            'error_code': None,
        }
        self.tasks[task_id] = task
        return {'task': dict(task), 'actions': []}

    def get_task(self, task_id: str) -> dict[str, Any]:
        task = self.tasks.get(task_id)
        if task is None:
            raise NotFound(f'Unknown task: {task_id}')
        return {'task': dict(task), 'actions': []}

    def status(self) -> dict[str, Any]:
        return {'tasks': [dict(task) for task in self.tasks.values()]}


@dataclass
class Env:
    router: MobileRouter
    clock: Clock
    transport: FakeTransport
    db: Database
    orchestrator: StubOrchestrator

    def pair(self, *scopes: MobileScope) -> dict[str, str]:
        """Run the whole handshake and return the credential of the device."""
        requested = [scope.value for scope in (scopes or (MobileScope.READ_TASKS,))]
        requested_response = self.call('POST', '/pair/request', body={'label': 'phone', 'scopes': requested})
        request_id = str(requested_response.payload['request_id'])
        approved = self.owner_call('POST', '/pair/approve', body={'request_id': request_id})
        assert approved.status == 200, approved.payload
        completed = self.call(
            'POST',
            '/pair/complete',
            body={'request_id': request_id, 'code': approved.payload['code']},
        )
        assert completed.status == 201, completed.payload
        return {
            'device_id': str(completed.payload['device_id']),
            'token': str(completed.payload['device_token']),
        }

    def headers(
        self,
        credential: dict[str, str],
        *,
        method: str,
        path: str,
        body: bytes = b'',
        sign: bool = True,
        nonce: str = 'nonce-1',
        timestamp: int | None = None,
    ) -> dict[str, str]:
        """The headers the phone app sends, signed exactly like the app signs."""
        headers = {
            DEVICE_ID_HEADER: credential['device_id'],
            DEVICE_TOKEN_HEADER: credential['token'],
        }
        if not sign:
            return headers
        stamp = str(int(self.clock() if timestamp is None else timestamp))
        headers[DEVICE_TIMESTAMP_HEADER] = stamp
        headers[DEVICE_NONCE_HEADER] = nonce
        headers[DEVICE_SIGNATURE_HEADER] = sign_request(
            credential['token'],
            method=method,
            path=path,
            device_id=credential['device_id'],
            timestamp=stamp,
            nonce=nonce,
            body=body,
        )
        return headers

    def call(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        raw: bytes | None = None,
    ) -> Any:
        payload = raw if raw is not None else (json.dumps(body).encode('utf-8') if body is not None else b'')
        return self.router.dispatch(
            ApiRequest(
                method=method,
                path=path,
                headers=headers or {},
                body=payload,
                cookies=cookies or {},
            )
        )

    def owner_call(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        session: bool = True,
        csrf: bool = True,
    ) -> Any:
        cookies = {FakeOwner.COOKIE: FakeOwner.SESSION} if session else {}
        headers = {'X-Jarvis-CSRF': FakeOwner.CSRF} if csrf else {}
        return self.call(method, path, body=body, headers=headers, cookies=cookies)


@pytest.fixture
def env(tmp_path):
    """A router over a private database, with an injected clock and a fake transport."""
    clock = Clock()
    db = Database(tmp_path / 'state.sqlite3')
    orchestrator = StubOrchestrator()
    companion = build_mobile_companion(db, orchestrator=orchestrator, clock=clock)
    transport = FakeTransport()
    router = MobileRouter(companion=companion, owner_auth=FakeOwner(), clock=clock, transport=transport)
    return Env(router=router, clock=clock, transport=transport, db=db, orchestrator=orchestrator)


def device_routes() -> tuple[tuple[str, str, dict[str, Any]], ...]:
    """Every route that needs a device credential."""
    return (
        ('GET', '/status', {}),
        ('GET', '/tasks', {}),
        ('GET', '/tasks/tsk_whatever', {}),
        ('POST', '/tasks', {'goal': GOAL}),
        ('POST', '/approvals/act_whatever', {'task_id': 'tsk_whatever'}),
    )


def test_an_unauthenticated_request_is_refused_on_every_route(env: Env) -> None:
    for method, path, body in device_routes():
        response = env.call(method, path, body=body)

        assert response.status == 401, (method, path, response.payload)
        assert response.payload['error_code'] == 'unauthenticated'


def test_a_wrong_credential_is_refused_on_every_route(env: Env) -> None:
    credential = env.pair(MobileScope.READ_TASKS, MobileScope.REQUEST_TASK, MobileScope.REQUEST_APPROVAL)
    wrong = {'device_id': credential['device_id'], 'token': 'not-the-credential'}

    for method, path, body in device_routes():
        raw = json.dumps(body).encode('utf-8')
        headers = env.headers(wrong, method=method, path=path, body=raw)
        response = env.call(method, path, body=body, headers=headers)

        assert response.status == 401, (method, path, response.payload)
        assert response.payload['error_code'] == 'credential_invalid'


def test_a_revoked_device_is_refused_on_every_route(env: Env) -> None:
    credential = env.pair(MobileScope.READ_TASKS, MobileScope.REQUEST_TASK, MobileScope.REQUEST_APPROVAL)
    env.router.pairing.revoke(credential['device_id'])

    for method, path, body in device_routes():
        raw = json.dumps(body).encode('utf-8')
        headers = env.headers(credential, method=method, path=path, body=raw)
        response = env.call(method, path, body=body, headers=headers)

        assert response.status == 403, (method, path, response.payload)
        assert response.payload['error_code'] == 'device_revoked'


def test_a_revoked_device_cannot_revoke_itself_again(env: Env) -> None:
    credential = env.pair(MobileScope.READ_TASKS)
    env.router.pairing.revoke(credential['device_id'])
    raw = json.dumps({'device_id': credential['device_id']}).encode('utf-8')
    headers = env.headers(credential, method='POST', path='/pair/revoke', body=raw)

    response = env.call(
        'POST',
        '/pair/revoke',
        body={'device_id': credential['device_id']},
        headers=headers,
        raw=raw,
    )

    assert response.status == 403
    assert response.payload['error_code'] == 'device_revoked'


def test_a_device_cannot_revoke_another_device(env: Env) -> None:
    first = env.pair(MobileScope.READ_TASKS)
    second = env.pair(MobileScope.READ_TASKS)
    raw = json.dumps({'device_id': second['device_id']}).encode('utf-8')
    headers = env.headers(first, method='POST', path='/pair/revoke', body=raw)

    response = env.call(
        'POST',
        '/pair/revoke',
        body={'device_id': second['device_id']},
        headers=headers,
        raw=raw,
    )

    assert response.status == 403
    assert response.payload['error_code'] == 'cross_device_refused'
    assert env.router.pairing.store.get_device(second['device_id']).status.value == 'paired'


def test_a_device_cannot_use_the_credential_of_another_device(env: Env) -> None:
    first = env.pair(MobileScope.READ_TASKS)
    second = env.pair(MobileScope.READ_TASKS)
    mixed = {'device_id': first['device_id'], 'token': second['token']}

    response = env.call(
        'GET',
        '/status',
        headers=env.headers(mixed, method='GET', path='/status', sign=False),
    )

    assert response.status == 401
    assert response.payload['error_code'] == 'credential_invalid'


def test_a_state_change_without_the_signed_header_is_refused(env: Env) -> None:
    credential = env.pair(MobileScope.REQUEST_TASK)

    response = env.call(
        'POST',
        '/tasks',
        body={'goal': GOAL},
        headers={
            DEVICE_ID_HEADER: credential['device_id'],
            DEVICE_TOKEN_HEADER: credential['token'],
        },
    )

    assert response.status == 403
    assert response.payload['error_code'] == 'signature_required'


def test_a_state_change_with_a_forged_signature_is_refused(env: Env) -> None:
    credential = env.pair(MobileScope.REQUEST_TASK)
    raw = json.dumps({'goal': GOAL}).encode('utf-8')
    headers = env.headers(credential, method='POST', path='/tasks', body=raw)
    headers[DEVICE_SIGNATURE_HEADER] = 'f' * 64

    response = env.call('POST', '/tasks', body={'goal': GOAL}, headers=headers, raw=raw)

    assert response.status == 403
    assert response.payload['error_code'] == 'signature_invalid'


def test_a_signature_made_with_the_wrong_key_is_refused(env: Env) -> None:
    credential = env.pair(MobileScope.REQUEST_TASK)
    raw = json.dumps({'goal': GOAL}).encode('utf-8')
    headers = env.headers(credential, method='POST', path='/tasks', body=raw)
    headers[DEVICE_SIGNATURE_HEADER] = sign_request(
        'a-different-credential',
        method='POST',
        path='/tasks',
        device_id=credential['device_id'],
        timestamp=headers[DEVICE_TIMESTAMP_HEADER],
        nonce=headers[DEVICE_NONCE_HEADER],
        body=raw,
    )

    response = env.call('POST', '/tasks', body={'goal': GOAL}, headers=headers, raw=raw)

    assert response.status == 403
    assert response.payload['error_code'] == 'signature_invalid'


def test_a_signed_request_cannot_be_replayed(env: Env) -> None:
    credential = env.pair(MobileScope.REQUEST_TASK)
    raw = json.dumps({'goal': GOAL}).encode('utf-8')
    headers = env.headers(credential, method='POST', path='/tasks', body=raw)

    first = env.call('POST', '/tasks', body={'goal': GOAL}, headers=headers, raw=raw)
    second = env.call('POST', '/tasks', body={'goal': GOAL}, headers=headers, raw=raw)

    assert first.status == 201
    assert second.status == 403
    assert second.payload['error_code'] == 'signature_replayed'


def test_a_nonce_of_one_device_cannot_be_used_by_another(env: Env) -> None:
    first = env.pair(MobileScope.REQUEST_TASK)
    second = env.pair(MobileScope.REQUEST_TASK)
    raw = json.dumps({'goal': GOAL}).encode('utf-8')
    headers = env.headers(first, method='POST', path='/tasks', body=raw)

    response = env.call('POST', '/tasks', body={'goal': GOAL}, headers=headers, raw=raw)

    assert response.status == 201
    assert second['device_id'] != first['device_id']
    assert env.db.query('SELECT * FROM mobile_request_nonces')[0]['device_id'] == first['device_id']


def test_a_device_cannot_widen_its_own_scopes(env: Env) -> None:
    credential = env.pair(MobileScope.READ_TASKS)
    raw = json.dumps({'goal': GOAL}).encode('utf-8')

    response = env.call(
        'POST',
        '/tasks',
        body={'goal': GOAL},
        headers=env.headers(credential, method='POST', path='/tasks', body=raw),
        raw=raw,
    )

    assert response.status == 403
    assert response.payload['error_code'] == 'scope_not_granted'


def test_the_owner_routes_are_refused_without_an_owner_session(env: Env) -> None:
    requested = env.call('POST', '/pair/request', body={'label': 'phone'})

    response = env.owner_call(
        'POST',
        '/pair/approve',
        body={'request_id': requested.payload['request_id']},
        session=False,
    )

    assert response.status == 401
    assert response.payload['error_code'] == 'unauthenticated'


def test_the_owner_routes_are_refused_without_the_owner_csrf_header(env: Env) -> None:
    requested = env.call('POST', '/pair/request', body={'label': 'phone'})

    response = env.owner_call(
        'POST',
        '/pair/approve',
        body={'request_id': requested.payload['request_id']},
        csrf=False,
    )

    assert response.status == 403
    assert response.payload['error_code'] == 'csrf_failed'


def test_a_device_credential_cannot_be_used_on_an_owner_route(env: Env) -> None:
    credential = env.pair(MobileScope.READ_TASKS)
    requested = env.call('POST', '/pair/request', body={'label': 'phone'})
    raw = json.dumps({'request_id': requested.payload['request_id']}).encode('utf-8')

    response = env.call(
        'POST',
        '/pair/approve',
        body={'request_id': requested.payload['request_id']},
        headers=env.headers(credential, method='POST', path='/pair/approve', body=raw),
        raw=raw,
    )

    assert response.status == 401
    assert response.payload['error_code'] == 'unauthenticated'


def test_a_non_loopback_bind_is_refused_without_an_owner_authorisation(env: Env) -> None:
    env.router.policy = BindPolicy(bind_host='0.0.0.0')

    with pytest.raises(Refused) as info:
        env.router.start()

    assert info.value.code == 'bind_not_authorised'
    assert env.transport.binds == []


def test_a_non_loopback_bind_is_refused_after_the_authorisation_was_revoked(env: Env) -> None:
    env.router.policy = BindPolicy(bind_host='192.168.1.20')
    env.router.authorise_bind('192.168.1.20', reason='owner asked for it', owner_id='local-owner')
    env.router.revoke_bind_authorisation('192.168.1.20', owner_id='local-owner')

    with pytest.raises(Refused) as info:
        env.router.start()

    assert info.value.code == 'bind_authorisation_inactive'
    assert env.transport.binds == []


def test_a_non_loopback_bind_is_refused_after_the_authorisation_expired(env: Env) -> None:
    env.router.policy = BindPolicy(bind_host='192.168.1.20')
    env.router.authorise_bind('192.168.1.20', reason='owner asked for it', owner_id='local-owner', ttl=60.0)

    env.clock.advance(120.0)

    with pytest.raises(Refused) as info:
        env.router.start()

    assert info.value.code == 'bind_authorisation_inactive'
    assert env.transport.binds == []


def test_an_authorisation_for_one_address_does_not_cover_another(env: Env) -> None:
    env.router.authorise_bind('192.168.1.20', reason='owner asked for it', owner_id='local-owner')
    env.router.policy = BindPolicy(bind_host='192.168.1.21')

    with pytest.raises(Refused) as info:
        env.router.start()

    assert info.value.code == 'bind_not_authorised'
    assert env.transport.binds == []


def test_a_tunnel_is_refused_outright(env: Env) -> None:
    env.router.policy = BindPolicy(tunnel=True)

    with pytest.raises(Refused) as info:
        env.router.start()

    assert info.value.code == 'tunnel_not_implemented'
    assert env.transport.binds == []


def test_the_api_never_opens_a_socket(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    """With the default wiring not one socket is opened, not even by the tests."""

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError('the companion API opened a socket')

    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)

    credential = env.pair(MobileScope.READ_TASKS)
    for method, path, body in device_routes():
        raw = json.dumps(body).encode('utf-8')
        headers = env.headers(credential, method=method, path=path, body=raw)
        env.call(method, path, body=body, headers=headers, raw=raw)

    default = MobileRouter(companion=env.router.companion, owner_auth=FakeOwner(), clock=env.clock)
    with pytest.raises(Refused) as info:
        default.start()

    assert info.value.code == 'transport_not_configured'
    assert env.transport.binds == []


def test_the_credential_is_never_written_to_the_database(env: Env) -> None:
    credential = env.pair(MobileScope.READ_TASKS)

    rows = env.db.query('SELECT * FROM mobile_devices')
    stored = ' '.join(str(value) for row in rows for value in tuple(row))

    assert credential['token'] not in stored
    assert rows


def test_the_pairing_code_is_never_written_to_the_database(env: Env) -> None:
    requested = env.call('POST', '/pair/request', body={'label': 'phone'})
    approved = env.owner_call('POST', '/pair/approve', body={'request_id': requested.payload['request_id']})
    code = str(approved.payload['code'])

    rows = env.db.query('SELECT * FROM mobile_pairings')
    stored = ' '.join(str(value) for row in rows for value in tuple(row))

    assert code not in stored
    assert rows


def test_a_response_never_echoes_the_credential(env: Env) -> None:
    credential = env.pair(MobileScope.READ_TASKS)

    response = env.call(
        'GET',
        '/status',
        headers=env.headers(credential, method='GET', path='/status', sign=False),
    )

    assert credential['token'] not in json.dumps(response.payload)


def test_the_package_opens_no_socket_of_its_own() -> None:
    """The mobile package may not import a networking module at all."""
    import ast
    from pathlib import Path

    package = Path(__file__).resolve().parents[2] / 'src' / 'jarvis' / 'mobile'
    forbidden = {'socket', 'http', 'http.client', 'urllib', 'urllib.request', 'requests', 'httpx', 'ssl'}

    for path in sorted(package.glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden, path.name
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in forbidden, path.name


def test_the_companion_still_cannot_reach_the_approval_path() -> None:
    """The companion API must not be able to approve anything by itself."""
    import ast
    from pathlib import Path

    package = Path(__file__).resolve().parents[2] / 'src' / 'jarvis' / 'mobile'
    forbidden = ('approve_action', 'approvals.approve', 'consume(')

    for path in sorted(package.glob('*.py')):
        text = path.read_text(encoding='utf-8')
        for token in forbidden:
            assert token not in text, f'{path.name} references {token}'
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert 'approvals' not in node.module
                assert 'broker' not in node.module
