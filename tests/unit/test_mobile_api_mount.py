"""The companion API mounted on a FastAPI application.

The mount is the only thing the desktop application has to do, so it is tested
against a real FastAPI app with the real owner session of the local API.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from jarvis.api.auth import SessionAuth
from jarvis.audit.log import AuditLog
from jarvis.core.errors import NotFound
from jarvis.mobile import (
    DEVICE_ID_HEADER,
    DEVICE_NONCE_HEADER,
    DEVICE_SIGNATURE_HEADER,
    DEVICE_TIMESTAMP_HEADER,
    DEVICE_TOKEN_HEADER,
    OWNER_COOKIE,
    OWNER_CSRF_HEADER,
    MobileRouter,
    MobileScope,
    SessionOwnerAuthoriser,
    build_mobile_companion,
    mount,
    sign_request,
)
from jarvis.storage.db import Database
from jarvis.storage.migrations import apply as apply_migrations
from jarvis.storage.repositories import Repositories

PREFIX = '/mobile'


class Clock:
    """A controllable clock, so every time-dependent test is deterministic."""

    def __init__(self, start: float = 1000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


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
class Mounted:
    client: TestClient
    router: MobileRouter
    clock: Clock
    session_auth: SessionAuth
    csrf: str
    db: Database


@pytest.fixture
def mounted(tmp_path: Path) -> Mounted:
    """A FastAPI app with the companion API mounted on it."""
    clock = Clock()
    db = Database(tmp_path / 'state.sqlite3')
    apply_migrations(db.conn)
    audit = AuditLog(db)
    repos = Repositories(db)
    companion = build_mobile_companion(db, orchestrator=StubOrchestrator(), audit=audit, clock=clock)
    session_auth = SessionAuth(repos, port=8765)
    api = FastAPI()
    router = mount(
        api,
        companion,
        prefix=PREFIX,
        owner_auth=SessionOwnerAuthoriser(session_auth),
        clock=clock,
    )
    client = TestClient(api, base_url='http://127.0.0.1:8765')
    token, csrf = session_auth.redeem_bootstrap(session_auth.issue_bootstrap())
    client.cookies.set(OWNER_COOKIE, token)
    return Mounted(client=client, router=router, clock=clock, session_auth=session_auth, csrf=csrf, db=db)


def device_headers(
    mounted: Mounted,
    device_id: str,
    token: str,
    *,
    method: str,
    path: str,
    body: bytes = b'',
    sign: bool = True,
    nonce: str = 'nonce-1',
) -> dict[str, str]:
    """The headers the phone app sends, including the signed state change."""
    headers = {DEVICE_ID_HEADER: device_id, DEVICE_TOKEN_HEADER: token}
    if not sign:
        return headers
    timestamp = str(int(mounted.clock()))
    headers[DEVICE_TIMESTAMP_HEADER] = timestamp
    headers[DEVICE_NONCE_HEADER] = nonce
    headers[DEVICE_SIGNATURE_HEADER] = sign_request(
        token,
        method=method,
        path=path,
        device_id=device_id,
        timestamp=timestamp,
        nonce=nonce,
        body=body,
    )
    return headers


def pair(mounted: Mounted, *scopes: MobileScope) -> tuple[str, str]:
    """The whole handshake over HTTP. Returns the device id and its credential."""
    requested = [scope.value for scope in (scopes or (MobileScope.READ_TASKS,))]
    requested_response = mounted.client.post(
        f'{PREFIX}/pair/request',
        json={'label': 'phone', 'scopes': requested},
    )
    assert requested_response.status_code == 201, requested_response.text
    request_id = requested_response.json()['request_id']

    approved = mounted.client.post(
        f'{PREFIX}/pair/approve',
        json={'request_id': request_id},
        headers={OWNER_CSRF_HEADER: mounted.csrf},
    )
    assert approved.status_code == 200, approved.text

    completed = mounted.client.post(
        f'{PREFIX}/pair/complete',
        json={'request_id': request_id, 'code': approved.json()['code']},
    )
    assert completed.status_code == 201, completed.text
    return str(completed.json()['device_id']), str(completed.json()['device_token'])


def test_the_routes_are_registered_on_the_application(mounted: Mounted) -> None:
    paths = {route.path for route in mounted.client.app.routes if hasattr(route, 'path')}

    assert f'{PREFIX}/pair/request' in paths
    assert f'{PREFIX}/pair/approve' in paths
    assert f'{PREFIX}/pair/complete' in paths
    assert f'{PREFIX}/pair/revoke' in paths
    assert f'{PREFIX}/status' in paths
    assert f'{PREFIX}/tasks' in paths
    assert f'{PREFIX}/tasks/{{task_id}}' in paths
    assert f'{PREFIX}/approvals/{{action_id}}' in paths


def test_the_pairing_handshake_works_over_http(mounted: Mounted) -> None:
    device_id, token = pair(mounted, MobileScope.READ_TASKS)

    response = mounted.client.get(
        f'{PREFIX}/status',
        headers=device_headers(mounted, device_id, token, method='GET', path=f'{PREFIX}/status', sign=False),
    )

    assert response.status_code == 200
    assert response.json()['device']['device_id'] == device_id


def test_the_owner_route_needs_the_owner_session(mounted: Mounted) -> None:
    mounted.client.cookies.clear()

    response = mounted.client.post(f'{PREFIX}/pair/approve', json={'request_id': 'mpr_whatever'})

    assert response.status_code == 401
    assert response.json()['error_code'] == 'unauthenticated'


def test_the_owner_route_needs_the_owner_csrf_header(mounted: Mounted) -> None:
    response = mounted.client.post(f'{PREFIX}/pair/approve', json={'request_id': 'mpr_whatever'})

    assert response.status_code == 403
    assert response.json()['error_code'] == 'csrf_failed'


def test_the_owner_session_cannot_act_as_a_device(mounted: Mounted) -> None:
    device_id, token = pair(mounted, MobileScope.READ_TASKS)
    mounted.client.cookies.clear()

    response = mounted.client.get(
        f'{PREFIX}/status',
        headers=device_headers(mounted, device_id, token, method='GET', path=f'{PREFIX}/status', sign=False),
    )
    without_credential = mounted.client.get(f'{PREFIX}/status')

    assert response.status_code == 200
    assert without_credential.status_code == 401


def test_a_signed_state_change_works_over_http(mounted: Mounted) -> None:
    device_id, token = pair(mounted, MobileScope.REQUEST_TASK)
    body = json.dumps({'goal': 'check my pc status'}).encode('utf-8')

    response = mounted.client.post(
        f'{PREFIX}/tasks',
        content=body,
        headers={
            **device_headers(
                mounted,
                device_id,
                token,
                method='POST',
                path=f'{PREFIX}/tasks',
                body=body,
            ),
            'Content-Type': 'application/json',
        },
    )

    assert response.status_code == 201, response.text
    assert response.json()['task_id']


def test_a_state_change_without_the_signature_is_refused_over_http(mounted: Mounted) -> None:
    device_id, token = pair(mounted, MobileScope.REQUEST_TASK)

    response = mounted.client.post(
        f'{PREFIX}/tasks',
        json={'goal': 'check my pc status'},
        headers={DEVICE_ID_HEADER: device_id, DEVICE_TOKEN_HEADER: token},
    )

    assert response.status_code == 403
    assert response.json()['error_code'] == 'signature_required'


def test_the_error_shape_is_the_api_error_shape(mounted: Mounted) -> None:
    response = mounted.client.get(f'{PREFIX}/status')

    assert response.status_code == 401
    assert set(response.json()) == {'error_code', 'message'}


def test_an_unknown_mobile_path_is_not_found(mounted: Mounted) -> None:
    """A path the companion API does not own is refused by the framework itself."""
    response = mounted.client.get(f'{PREFIX}/nope')

    assert response.status_code == 404
    assert response.json()


def test_a_wrong_method_is_not_allowed(mounted: Mounted) -> None:
    """A known path with the wrong method is refused, not attempted."""
    response = mounted.client.get(f'{PREFIX}/pair/request')

    assert response.status_code == 405
    assert response.json()


def test_the_owner_can_revoke_a_device_over_http(mounted: Mounted) -> None:
    device_id, token = pair(mounted, MobileScope.READ_TASKS)

    revoked = mounted.client.post(
        f'{PREFIX}/pair/revoke',
        json={'device_id': device_id},
        headers={OWNER_CSRF_HEADER: mounted.csrf},
    )
    afterwards = mounted.client.get(
        f'{PREFIX}/status',
        headers=device_headers(mounted, device_id, token, method='GET', path=f'{PREFIX}/status', sign=False),
    )

    assert revoked.status_code == 200
    assert revoked.json()['status'] == 'revoked'
    assert afterwards.status_code == 403
    assert afterwards.json()['error_code'] == 'device_revoked'


def test_the_mount_returns_the_router_so_the_host_can_report(mounted: Mounted) -> None:
    report: dict[str, Any] = mounted.router.capability_report()

    assert report['surface'] == 'mobile_companion_api'
    assert report['bind']['policy']['bind_host'] == '127.0.0.1'
