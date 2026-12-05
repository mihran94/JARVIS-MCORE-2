"""Mobile companion isolation: revocation, scopes and the loopback-only transport."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.mobile import (
    MobileCompanion,
    MobileScope,
    MobileStore,
    PairingService,
    TransportPolicy,
    assert_loopback,
)

MOBILE_PACKAGE = Path(__file__).resolve().parents[2] / 'src' / 'jarvis' / 'mobile'


def package_sources() -> list[Path]:
    return sorted(path for path in MOBILE_PACKAGE.glob('*.py'))


def pair_device(app, *scopes: MobileScope) -> dict[str, object]:
    store = MobileStore(app.db)
    pairing = PairingService(store)
    request = pairing.request_pairing('phone', scopes=scopes or (MobileScope.READ_TASKS,))
    approved = pairing.approve_pairing(request.device_id, scopes=scopes or (MobileScope.READ_TASKS,))
    return pairing.complete_pairing(request.device_id, str(approved['code']))


def build_companion(app) -> MobileCompanion:
    store = MobileStore(app.db)
    pairing = PairingService(store)
    return MobileCompanion(store=store, pairing=pairing, orchestrator=app.orchestrator, audit=app.audit)


def test_a_revoked_device_is_refused_by_every_operation(app) -> None:
    credential = pair_device(app, MobileScope.READ_TASKS, MobileScope.REQUEST_TASK)
    companion = build_companion(app)
    device_id = str(credential['device_id'])
    token = str(credential['device_token'])
    companion.pairing.revoke(device_id)

    calls = (
        lambda: companion.device_status(device_id, token),
        lambda: companion.list_tasks(device_id, token),
        lambda: companion.task_status(device_id, token, 'tsk_whatever'),
        lambda: companion.request_task(device_id, token, 'check my pc status'),
        lambda: companion.request_approval(device_id, token, 'tsk_whatever', 'act_whatever'),
    )
    for call in calls:
        with pytest.raises(Refused) as info:
            call()
        assert info.value.code == 'device_revoked'


def test_a_revoked_device_cannot_be_reused_to_ask_for_work(app) -> None:
    credential = pair_device(app, MobileScope.REQUEST_TASK)
    companion = build_companion(app)
    device_id = str(credential['device_id'])
    token = str(credential['device_token'])
    companion.pairing.revoke(device_id)

    with pytest.raises(Refused):
        companion.request_task(device_id, token, 'check my pc status')

    tasks = app.orchestrator.status()['tasks']
    assert all(task['goal'] != 'check my pc status' for task in tasks)


def test_a_device_without_a_scope_cannot_use_that_scope(app) -> None:
    credential = pair_device(app, MobileScope.READ_TASKS)
    companion = build_companion(app)

    with pytest.raises(Refused) as info:
        companion.request_task(
            str(credential['device_id']),
            str(credential['device_token']),
            'check my pc status',
        )

    assert info.value.code == 'scope_not_granted'


def test_the_credential_is_never_stored_in_plain_text(app) -> None:
    credential = pair_device(app, MobileScope.READ_TASKS)
    token = str(credential['device_token'])

    rows = app.db.query('SELECT * FROM mobile_devices')
    for row in rows:
        for value in tuple(row):
            assert token not in str(value)
    assert rows


def test_the_pairing_code_is_never_stored_in_plain_text(app) -> None:
    store = MobileStore(app.db)
    pairing = PairingService(store)
    request = pairing.request_pairing('phone')
    approved = pairing.approve_pairing(request.device_id)
    code = str(approved['code'])

    rows = app.db.query('SELECT * FROM mobile_pairings')
    for row in rows:
        for value in tuple(row):
            assert code not in str(value)


def test_only_loopback_hosts_are_accepted() -> None:
    assert assert_loopback('127.0.0.1') == '127.0.0.1'
    for host in ('0.0.0.0', '192.168.1.20', 'example.invalid', '::'):
        with pytest.raises(Refused):
            assert_loopback(host)


def test_a_lan_or_public_bind_is_refused() -> None:
    with pytest.raises(Refused):
        TransportPolicy(bind_host='0.0.0.0').validate()
    with pytest.raises(Refused):
        TransportPolicy(lan_exposure=True).validate()
    with pytest.raises(Refused):
        TransportPolicy(public_exposure=True).validate()


def test_the_default_transport_policy_is_loopback_only() -> None:
    policy = TransportPolicy()

    policy.validate()
    assert policy.bind_host == '127.0.0.1'
    assert policy.lan_exposure is False
    assert policy.public_exposure is False


def test_the_companion_has_no_approval_path() -> None:
    """The companion must not be able to reach the approval service at all."""
    forbidden = ('approve_action', 'approvals.approve', 'consume(')
    for path in package_sources():
        text = path.read_text(encoding='utf-8')
        for token in forbidden:
            assert token not in text, f'{path.name} references {token}'


def test_the_companion_imports_no_orchestrator_approval_module() -> None:
    for path in package_sources():
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert 'approvals' not in node.module
                assert 'broker' not in node.module


def test_the_companion_makes_no_network_call() -> None:
    forbidden_modules = {'socket', 'http', 'http.client', 'urllib', 'urllib.request', 'requests', 'httpx', 'ssl'}
    for path in package_sources():
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden_modules
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in forbidden_modules


def test_the_companion_never_writes_outside_the_database() -> None:
    for path in package_sources():
        text = path.read_text(encoding='utf-8')
        assert 'write_text' not in text
        assert 'open(' not in text
