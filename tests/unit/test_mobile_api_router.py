"""The mobile companion API router: pairing, scopes, signed state changes and reporting.

Everything here is deterministic: the clock is injected, the transport is a fake,
the audit log is the real one over a private database and no socket is ever
opened. The three tests that need the real orchestrator use the application
fixture; the rest exercise the router on its own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from jarvis.audit.log import AuditLog
from jarvis.core.errors import NotFound, Refused
from jarvis.mobile import (
    DEVICE_ID_HEADER,
    DEVICE_NONCE_HEADER,
    DEVICE_SIGNATURE_HEADER,
    DEVICE_TIMESTAMP_HEADER,
    DEVICE_TOKEN_HEADER,
    OWNER_CSRF_HEADER,
    ApiRequest,
    BindPolicy,
    MobileRouter,
    MobileScope,
    build_mobile_companion,
    sign_request,
)
from jarvis.storage.db import Database
from jarvis.storage.migrations import apply as apply_migrations

CREATE_FILE_GOAL = 'create a file named notes with content "hello jarvis"'


class Clock:
    """A controllable clock, so every time-dependent test is deterministic."""

    def __init__(self, start: float = 1000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


class FakeOwnerAuth:
    """Stands in for the owner session of the desktop application.

    It behaves like the real one: a state change needs the owner CSRF header.
    """

    def __init__(self, owner_id: str = 'local-owner', csrf: str = 'owner-csrf-token') -> None:
        self.owner_id = owner_id
        self.csrf = csrf
        self.calls: list[bool] = []

    def authorise(self, request: ApiRequest, *, require_csrf: bool) -> str:
        self.calls.append(require_csrf)
        if require_csrf and request.header(OWNER_CSRF_HEADER) != self.csrf:
            raise Refused(
                f'the {OWNER_CSRF_HEADER} header is missing or invalid',
                code='csrf_failed',
            )
        return self.owner_id


class FakeTransport:
    """A transport that records the binds instead of opening a socket."""

    def __init__(self) -> None:
        self.binds: list[tuple[str, int]] = []
        self.closed = False

    def bind(self, host: str, port: int) -> None:
        self.binds.append((host, port))

    def close(self) -> None:
        self.closed = True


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
class Device:
    """A paired device and the client that signs its requests."""

    router: MobileRouter
    device_id: str
    token: str
    counter: int = 0
    sent: list[ApiRequest] = field(default_factory=list)

    def _headers(
        self,
        method: str,
        path: str,
        body: bytes,
        *,
        sign: bool,
        timestamp: int | None,
        nonce: str | None,
    ) -> dict[str, str]:
        headers = {DEVICE_ID_HEADER: self.device_id, DEVICE_TOKEN_HEADER: self.token}
        if not sign:
            return headers
        stamp = str(int(self.router.clock() if timestamp is None else timestamp))
        self.counter += 1
        value = nonce or f'nonce-{self.counter}'
        headers[DEVICE_TIMESTAMP_HEADER] = stamp
        headers[DEVICE_NONCE_HEADER] = value
        headers[DEVICE_SIGNATURE_HEADER] = sign_request(
            self.token,
            method=method,
            path=path,
            device_id=self.device_id,
            timestamp=stamp,
            nonce=value,
            body=body,
        )
        return headers

    def get(self, path: str, *, sign: bool = False) -> Any:
        headers = self._headers('GET', path, b'', sign=sign, timestamp=None, nonce=None)
        request = ApiRequest(method='GET', path=path, headers=headers)
        self.sent.append(request)
        return self.router.dispatch(request)

    def post(
        self,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        sign: bool = True,
        timestamp: int | None = None,
        nonce: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        raw = json.dumps(body).encode('utf-8') if body is not None else b''
        merged = self._headers('POST', path, raw, sign=sign, timestamp=timestamp, nonce=nonce)
        merged.update(headers or {})
        request = ApiRequest(method='POST', path=path, headers=merged, body=raw)
        self.sent.append(request)
        return self.router.dispatch(request)


@dataclass
class Owner:
    """The desktop application, driving the owner routes."""

    router: MobileRouter
    csrf: str = 'owner-csrf-token'

    def post(self, path: str, body: dict[str, Any] | None = None, *, csrf: bool = True) -> Any:
        raw = json.dumps(body).encode('utf-8') if body is not None else b''
        headers = {OWNER_CSRF_HEADER: self.csrf} if csrf else {}
        return self.router.dispatch(ApiRequest(method='POST', path=path, headers=headers, body=raw))


@dataclass
class Env:
    """The router, the clock, the fake transport and the private database."""

    router: MobileRouter
    clock: Clock
    transport: FakeTransport
    owner: Owner
    db: Database
    audit: AuditLog
    orchestrator: Any = None
    app: Any = None

    def pair(self, *scopes: MobileScope) -> Device:
        """Run the whole handshake and return the signed client of the device."""
        requested = tuple(scopes) or (MobileScope.READ_TASKS,)
        response = self.router.dispatch(
            ApiRequest(
                method='POST',
                path='/pair/request',
                body=json.dumps({'label': 'phone', 'scopes': [scope.value for scope in requested]}).encode(),
            )
        )
        assert response.status == 201, response.payload
        request_id = str(response.payload['request_id'])
        approved = self.owner.post('/pair/approve', {'request_id': request_id})
        assert approved.status == 200, approved.payload
        completed = self.router.dispatch(
            ApiRequest(
                method='POST',
                path='/pair/complete',
                body=json.dumps({'request_id': request_id, 'code': approved.payload['code']}).encode(),
            )
        )
        assert completed.status == 201, completed.payload
        return Device(
            router=self.router,
            device_id=str(completed.payload['device_id']),
            token=str(completed.payload['device_token']),
        )


@pytest.fixture
def env(tmp_path: Path) -> Env:
    """A router over a private database, with the real audit log and a stub orchestrator."""
    clock = Clock()
    db = Database(tmp_path / 'state.sqlite3')
    apply_migrations(db.conn)
    audit = AuditLog(db)
    orchestrator = StubOrchestrator()
    companion = build_mobile_companion(db, orchestrator=orchestrator, audit=audit, clock=clock)
    transport = FakeTransport()
    router = MobileRouter(
        companion=companion,
        owner_auth=FakeOwnerAuth(),
        clock=clock,
        transport=transport,
    )
    return Env(
        router=router,
        clock=clock,
        transport=transport,
        owner=Owner(router=router),
        db=db,
        audit=audit,
        orchestrator=orchestrator,
    )


@pytest.fixture
def live(app) -> Env:
    """The same router, bound to the real orchestrator of the application."""
    clock = Clock()
    companion = build_mobile_companion(app.db, orchestrator=app.orchestrator, audit=app.audit, clock=clock)
    transport = FakeTransport()
    router = MobileRouter(
        companion=companion,
        owner_auth=FakeOwnerAuth(),
        clock=clock,
        transport=transport,
    )
    return Env(
        router=router,
        clock=clock,
        transport=transport,
        owner=Owner(router=router),
        db=app.db,
        audit=app.audit,
        orchestrator=app.orchestrator,
        app=app,
    )


def test_the_route_table_is_the_documented_surface(env: Env) -> None:
    described = {
        (route.describe()['method'], route.describe()['path']): route.describe() for route in env.router.routes
    }

    assert set(described) == {
        ('POST', '/pair/request'),
        ('POST', '/pair/approve'),
        ('POST', '/pair/complete'),
        ('POST', '/pair/revoke'),
        ('GET', '/status'),
        ('GET', '/tasks'),
        ('GET', '/tasks/{task_id}'),
        ('POST', '/tasks'),
        ('POST', '/approvals/{action_id}'),
    }
    assert described[('GET', '/tasks')]['scopes'] == ['read:tasks']
    assert described[('POST', '/tasks')]['scopes'] == ['request:task']
    assert described[('POST', '/approvals/{action_id}')]['scopes'] == ['request:approval']
    assert described[('POST', '/pair/approve')]['auth'] == ['owner']
    assert described[('POST', '/pair/request')]['auth'] == ['public']
    assert described[('POST', '/pair/revoke')]['auth'] == ['device', 'owner']


def test_the_pairing_handshake_completes_end_to_end(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)

    response = device.get('/status')

    assert response.status == 200
    assert response.payload['device']['device_id'] == device.device_id
    assert response.payload['device']['status'] == 'paired'


def test_the_pairing_code_can_be_used_only_once(env: Env) -> None:
    requested = env.router.dispatch(
        ApiRequest(method='POST', path='/pair/request', body=json.dumps({'label': 'phone'}).encode())
    )
    request_id = str(requested.payload['request_id'])
    approved = env.owner.post('/pair/approve', {'request_id': request_id})
    code = str(approved.payload['code'])

    first = env.router.dispatch(
        ApiRequest(
            method='POST',
            path='/pair/complete',
            body=json.dumps({'request_id': request_id, 'code': code}).encode(),
        )
    )
    second = env.router.dispatch(
        ApiRequest(
            method='POST',
            path='/pair/complete',
            body=json.dumps({'request_id': request_id, 'code': code}).encode(),
        )
    )

    assert first.status == 201
    assert second.status == 403


def test_only_the_fingerprint_of_the_credential_is_stored(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)

    rows = env.db.query('SELECT * FROM mobile_devices')
    stored = ' '.join(str(value) for row in rows for value in tuple(row))

    assert device.token not in stored
    assert rows


def test_the_credential_is_short_lived(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)

    env.clock.advance(901.0)
    response = device.get('/status')

    assert response.status == 401
    assert response.payload['error_code'] == 'credential_expired'


def test_a_device_only_gets_the_scopes_the_owner_granted(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)

    refused = device.post('/tasks', {'goal': 'check my pc status'})
    allowed = device.get('/tasks')

    assert refused.status == 403
    assert refused.payload['error_code'] == 'scope_not_granted'
    assert allowed.status == 200


def test_a_state_change_without_the_signature_header_is_refused(env: Env) -> None:
    device = env.pair(MobileScope.REQUEST_TASK)

    response = device.post('/tasks', {'goal': 'check my pc status'}, sign=False)

    assert response.status == 403
    assert response.payload['error_code'] == 'signature_required'


def test_a_signed_state_change_is_accepted(env: Env) -> None:
    device = env.pair(MobileScope.REQUEST_TASK)

    response = device.post('/tasks', {'goal': 'check my pc status'})

    assert response.status == 201
    assert response.payload['task_id']


def test_a_replayed_signed_request_is_refused(env: Env) -> None:
    device = env.pair(MobileScope.REQUEST_TASK)
    body = json.dumps({'goal': 'check my pc status'}).encode()
    headers = device._headers('POST', '/tasks', body, sign=True, timestamp=None, nonce='fixed-nonce')

    first = env.router.dispatch(ApiRequest(method='POST', path='/tasks', headers=headers, body=body))
    second = env.router.dispatch(ApiRequest(method='POST', path='/tasks', headers=headers, body=body))

    assert first.status == 201
    assert second.status == 403
    assert second.payload['error_code'] == 'signature_replayed'


def test_a_signed_request_outside_the_time_window_is_refused(env: Env) -> None:
    device = env.pair(MobileScope.REQUEST_TASK)

    response = device.post('/tasks', {'goal': 'check my pc status'}, timestamp=int(env.clock()) - 4000)

    assert response.status == 403
    assert response.payload['error_code'] == 'signature_expired'


def test_a_tampered_body_breaks_the_signature(env: Env) -> None:
    device = env.pair(MobileScope.REQUEST_TASK)
    signed_body = json.dumps({'goal': 'check my pc status'}).encode()
    headers = device._headers('POST', '/tasks', signed_body, sign=True, timestamp=None, nonce='tamper-nonce')
    tampered = json.dumps({'goal': 'delete everything'}).encode()

    response = env.router.dispatch(ApiRequest(method='POST', path='/tasks', headers=headers, body=tampered))

    assert response.status == 403
    assert response.payload['error_code'] == 'signature_invalid'


def test_a_signature_for_another_path_is_refused(env: Env) -> None:
    device = env.pair(MobileScope.REQUEST_TASK)
    body = json.dumps({'goal': 'check my pc status'}).encode()
    headers = device._headers('POST', '/tasks', body, sign=True, timestamp=None, nonce='path-nonce')
    headers[DEVICE_SIGNATURE_HEADER] = sign_request(
        device.token,
        method='POST',
        path='/other',
        device_id=device.device_id,
        timestamp=headers[DEVICE_TIMESTAMP_HEADER],
        nonce='path-nonce',
        body=body,
    )

    response = env.router.dispatch(ApiRequest(method='POST', path='/tasks', headers=headers, body=body))

    assert response.status == 403
    assert response.payload['error_code'] == 'signature_invalid'


def test_the_device_reads_the_task_list_and_one_task(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)
    created = env.orchestrator.submit('check my pc status')

    listing = device.get('/tasks')
    single = device.get(f'/tasks/{created["task"]["task_id"]}')

    assert listing.status == 200
    assert single.status == 200
    assert single.payload['task']['task_id'] == created['task']['task_id']


def test_an_unknown_task_is_not_found(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)

    response = device.get('/tasks/tsk_does_not_exist')

    assert response.status == 404


def test_a_device_never_approves_its_own_action(live: Env) -> None:
    device = live.pair(MobileScope.READ_TASKS, MobileScope.REQUEST_TASK, MobileScope.REQUEST_APPROVAL)
    task = live.orchestrator.submit(CREATE_FILE_GOAL)
    action = next(item for item in task['actions'] if item['status'] == 'proposed')

    response = device.post(f'/approvals/{action["action_id"]}', {'task_id': task['task']['task_id']})

    assert response.status == 202
    assert response.payload['approved'] is False
    assert response.payload['status'] == 'owner_approval_required'
    after = live.orchestrator.get_task(task['task']['task_id'])
    still_proposed = next(item for item in after['actions'] if item['action_id'] == action['action_id'])
    assert still_proposed['status'] == 'proposed'
    assert still_proposed['approvals'] == []


def test_the_owner_can_still_approve_after_the_device_asked(live: Env) -> None:
    device = live.pair(MobileScope.READ_TASKS, MobileScope.REQUEST_APPROVAL)
    task = live.orchestrator.submit(CREATE_FILE_GOAL)
    action = next(item for item in task['actions'] if item['status'] == 'proposed')

    device.post(f'/approvals/{action["action_id"]}', {'task_id': task['task']['task_id']})
    approved = live.orchestrator.approve_action(action['action_id'], action['action_hash'])

    assert approved['task']['status'] == 'QUEUED'


def test_the_owner_route_needs_the_owner_csrf_header(env: Env) -> None:
    requested = env.router.dispatch(
        ApiRequest(method='POST', path='/pair/request', body=json.dumps({'label': 'phone'}).encode())
    )
    request_id = str(requested.payload['request_id'])

    refused = env.owner.post('/pair/approve', {'request_id': request_id}, csrf=False)

    assert refused.status == 403
    assert refused.payload['error_code'] == 'csrf_failed'


def test_an_unknown_route_is_not_found(env: Env) -> None:
    response = env.router.dispatch(ApiRequest(method='GET', path='/nope'))

    assert response.status == 404
    assert response.payload['error_code'] == 'not_found'


def test_a_wrong_method_is_not_allowed(env: Env) -> None:
    response = env.router.dispatch(ApiRequest(method='GET', path='/pair/request'))

    assert response.status == 405
    assert response.payload['error_code'] == 'method_not_allowed'


def test_the_status_route_reports_the_bind_policy(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)

    response = device.get('/status')

    bind = response.payload['bind']
    assert bind['policy']['bind_host'] == '127.0.0.1'
    assert bind['loopback_only_by_default'] is True
    assert bind['bind_allowed'] is True
    assert bind['tunnel'] == 'not_implemented'


def test_a_non_loopback_bind_is_refused_without_an_owner_authorisation(env: Env) -> None:
    env.router.policy = BindPolicy(bind_host='192.168.1.20')

    with pytest.raises(Refused) as info:
        env.router.start()

    assert info.value.code == 'bind_not_authorised'
    assert env.transport.binds == []


def test_a_recorded_owner_authorisation_allows_the_bind(env: Env) -> None:
    env.router.policy = BindPolicy(bind_host='192.168.1.20')

    record = env.router.authorise_bind('192.168.1.20', reason='owner asked for it', owner_id='local-owner')
    started = env.router.start()

    assert record['bind_host'] == '192.168.1.20'
    assert started == {'bind_host': '192.168.1.20', 'bind_port': 8765, 'status': 'bound'}
    assert env.transport.binds == [('192.168.1.20', 8765)]


def test_a_revoked_bind_authorisation_refuses_the_bind_again(env: Env) -> None:
    env.router.policy = BindPolicy(bind_host='192.168.1.20')
    env.router.authorise_bind('192.168.1.20', reason='owner asked for it', owner_id='local-owner')

    env.router.revoke_bind_authorisation('192.168.1.20', owner_id='local-owner')

    with pytest.raises(Refused) as info:
        env.router.start()
    assert info.value.code == 'bind_authorisation_inactive'
    assert env.transport.binds == []


def test_a_tunnel_or_a_public_listener_is_refused_outright(env: Env) -> None:
    env.router.policy = BindPolicy(tunnel=True)
    with pytest.raises(Refused) as tunnel:
        env.router.start()
    assert tunnel.value.code == 'tunnel_not_implemented'

    env.router.policy = BindPolicy(public_exposure=True)
    with pytest.raises(Refused) as public:
        env.router.start()
    assert public.value.code == 'public_exposure_refused'
    assert env.transport.binds == []


def test_the_default_transport_opens_no_listener(env: Env) -> None:
    from jarvis.mobile import MobileRouter as Router
    from jarvis.mobile import NullTransport

    router = Router(companion=env.router.companion, owner_auth=FakeOwnerAuth(), clock=env.clock)

    with pytest.raises(Refused) as info:
        router.start()

    assert info.value.code == 'transport_not_configured'
    assert isinstance(router.transport, NullTransport)


def test_the_audit_log_records_the_pairing_and_the_revocation(env: Env) -> None:
    device = env.pair(MobileScope.READ_TASKS)

    device.post('/pair/revoke', {'device_id': device.device_id})

    events = [event['event'] for event in env.audit.recent(100)]
    assert 'mobile_pair_requested' in events
    assert 'mobile_pair_approved' in events
    assert 'mobile_pair_completed' in events
    assert 'mobile_device_revoked' in events
    assert env.audit.verify_chain()['intact'] is True


def test_the_audit_log_records_the_approval_decision(live: Env) -> None:
    device = live.pair(MobileScope.READ_TASKS, MobileScope.REQUEST_APPROVAL)
    task = live.orchestrator.submit(CREATE_FILE_GOAL)
    action = next(item for item in task['actions'] if item['status'] == 'proposed')

    device.post(f'/approvals/{action["action_id"]}', {'task_id': task['task']['task_id']})

    events = [event for event in live.audit.recent(100) if event['event'] == 'mobile_approval_requested']
    assert events
    assert events[-1]['decision'] == 'owner_action_required'


def test_the_capability_report_states_the_bind_policy_and_the_routes(env: Env) -> None:
    report = env.router.capability_report()

    assert report['status'] == 'available'
    assert report['bind']['policy']['bind_host'] == '127.0.0.1'
    assert report['bind']['loopback_only_by_default'] is True
    assert report['transport']['listener_opened_by_this_package'] is False
    assert report['features']['device_approvals'] == 'not_implemented'
    assert report['features']['scoped_approvals'] == 'owner_only'
    assert len(report['routes']) == 9


def test_the_capability_report_lists_the_devices_and_the_pending_pairings(env: Env) -> None:
    requested = env.router.dispatch(
        ApiRequest(method='POST', path='/pair/request', body=json.dumps({'label': 'phone'}).encode())
    )
    request_id = str(requested.payload['request_id'])

    pending = env.router.capability_report()['pending_pairings']
    assert len(pending) == 1
    assert pending[0]['request_id'] == request_id
    assert pending[0]['status'] == 'requested'
    assert 'code' not in pending[0]

    approved = env.owner.post('/pair/approve', {'request_id': request_id})
    completed = env.router.dispatch(
        ApiRequest(
            method='POST',
            path='/pair/complete',
            body=json.dumps({'request_id': request_id, 'code': approved.payload['code']}).encode(),
        )
    )
    report = env.router.capability_report()

    listed = report['device_list']
    assert [item['device_id'] for item in listed] == [completed.payload['device_id']]
    assert 'token_fingerprint' not in listed[0]
    assert listed[0]['status'] == 'paired'
    assert report['pending_pairings'] == []


def test_the_capability_report_without_a_router_is_static() -> None:
    from jarvis.mobile.api import capability_report

    report = capability_report()

    assert report['status'] == 'not_configured'
    assert report['routes'] == []
    assert report['bind']['loopback_only_by_default'] is True


def test_a_revocation_survives_a_reopen_of_the_database(tmp_path: Path) -> None:
    from jarvis.mobile import MobileStore

    clock = Clock()
    db = Database(tmp_path / 'state.sqlite3')
    apply_migrations(db.conn)
    companion = build_mobile_companion(db, clock=clock)
    router = MobileRouter(companion=companion, owner_auth=FakeOwnerAuth(), clock=clock)
    requested = router.dispatch(
        ApiRequest(method='POST', path='/pair/request', body=json.dumps({'label': 'phone'}).encode())
    )
    approved = Owner(router=router).post('/pair/approve', {'request_id': requested.payload['request_id']})
    completed = router.dispatch(
        ApiRequest(
            method='POST',
            path='/pair/complete',
            body=json.dumps(
                {'request_id': requested.payload['request_id'], 'code': approved.payload['code']}
            ).encode(),
        )
    )
    router.pairing.revoke(str(completed.payload['device_id']))
    db.close()

    store = MobileStore(Database(tmp_path / 'state.sqlite3'))
    record = store.get_device(str(completed.payload['device_id']))

    assert record is not None
    assert record.status.value == 'revoked'
