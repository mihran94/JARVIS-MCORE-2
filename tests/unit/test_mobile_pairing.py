"""Pairing, short-lived credentials and revocation."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.mobile import DeviceStatus, MobileScope, MobileStore, PairingService
from jarvis.storage.db import Database


class Clock:
    """A controllable clock so every time-dependent test is deterministic."""

    def __init__(self, start: float = 1000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


@pytest.fixture
def store(tmp_path: Path) -> MobileStore:
    db = Database(tmp_path / 'state.sqlite3')
    return MobileStore(db)


def paired(store: MobileStore, clock: Clock, *, scopes=(MobileScope.READ_TASKS,)) -> dict[str, object]:
    """Run the whole pairing handshake and return the credential."""
    service = PairingService(store, clock=clock)
    request = service.request_pairing('phone', scopes=scopes)
    approved = service.approve_pairing(request.device_id, scopes=scopes)
    return service.complete_pairing(request.device_id, str(approved['code']))


def test_pairing_starts_with_a_request_and_no_credential(store: MobileStore) -> None:
    service = PairingService(store)

    request = service.request_pairing('phone')

    assert request.status is DeviceStatus.REQUESTED
    assert request.device_id.startswith('mpr_')
    assert store.get_device(request.device_id) is None


def test_the_owner_approval_returns_a_single_use_code(store: MobileStore) -> None:
    service = PairingService(store)
    request = service.request_pairing('phone')

    approved = service.approve_pairing(request.device_id, scopes=(MobileScope.READ_TASKS,))

    code = str(approved['code'])
    assert code
    assert approved['scopes'] == ['read:tasks']
    # The code itself is never stored; only its fingerprint is.
    assert store.request_code_fingerprint(request.device_id) != code


def test_completing_the_pairing_returns_a_short_lived_credential(store: MobileStore) -> None:
    clock = Clock()

    credential = paired(store, clock)

    assert credential['device_id'].startswith('mdev_')
    assert credential['device_token']
    assert credential['expires_at'] == clock.value + 900.0
    device = store.get_device(str(credential['device_id']))
    assert device is not None
    assert device.token_fingerprint != credential['device_token']


def test_a_pairing_code_cannot_be_used_twice(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)
    request = service.request_pairing('phone')
    approved = service.approve_pairing(request.device_id)

    service.complete_pairing(request.device_id, str(approved['code']))

    with pytest.raises(Refused):
        service.complete_pairing(request.device_id, str(approved['code']))


def test_a_wrong_pairing_code_is_refused(store: MobileStore) -> None:
    service = PairingService(store)
    request = service.request_pairing('phone')
    service.approve_pairing(request.device_id)

    with pytest.raises(Refused) as info:
        service.complete_pairing(request.device_id, 'not-the-code')

    assert info.value.code == 'pairing_code_invalid'


def test_an_expired_pairing_request_is_refused(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)
    request = service.request_pairing('phone')
    approved = service.approve_pairing(request.device_id)

    clock.advance(1000.0)

    with pytest.raises(Refused) as info:
        service.complete_pairing(request.device_id, str(approved['code']))

    assert 'expired' in info.value.message


def test_authentication_works_with_the_right_credential(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)
    credential = paired(store, clock)

    device = service.authenticate(str(credential['device_id']), str(credential['device_token']))

    assert device.status is DeviceStatus.PAIRED
    assert device.last_seen_at == clock.value


def test_authentication_fails_with_the_wrong_credential(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)
    credential = paired(store, clock)

    with pytest.raises(Refused) as info:
        service.authenticate(str(credential['device_id']), 'wrong-token')

    assert info.value.code == 'credential_invalid'


def test_an_expired_credential_is_refused(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)
    credential = paired(store, clock)

    clock.advance(901.0)

    with pytest.raises(Refused) as info:
        service.authenticate(str(credential['device_id']), str(credential['device_token']))

    assert info.value.code == 'credential_expired'


def test_an_unknown_device_is_refused(store: MobileStore) -> None:
    service = PairingService(store)

    with pytest.raises(Refused) as info:
        service.authenticate('mdev_unknown', 'anything')

    assert info.value.code == 'device_unknown'


def test_revocation_blocks_the_device(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)
    credential = paired(store, clock)

    revoked = service.revoke(str(credential['device_id']))

    assert revoked['status'] == 'revoked'
    with pytest.raises(Refused) as info:
        service.authenticate(str(credential['device_id']), str(credential['device_token']))
    assert info.value.code == 'device_revoked'


def test_revocation_survives_a_reopen_of_the_store(tmp_path: Path) -> None:
    clock = Clock()
    db = Database(tmp_path / 'state.sqlite3')
    store = MobileStore(db)
    service = PairingService(store, clock=clock)
    credential = paired(store, clock)
    service.revoke(str(credential['device_id']))
    db.close()

    reopened = MobileStore(Database(tmp_path / 'state.sqlite3'))
    reopened_service = PairingService(reopened, clock=clock)

    with pytest.raises(Refused) as info:
        reopened_service.authenticate(str(credential['device_id']), str(credential['device_token']))

    assert info.value.code == 'device_revoked'


def test_the_device_can_be_paired_again_after_a_revocation(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)
    first = paired(store, clock)
    service.revoke(str(first['device_id']))

    second = paired(store, clock)

    device = service.authenticate(str(second['device_id']), str(second['device_token']))
    assert device.status is DeviceStatus.PAIRED
    assert device.device_id != first['device_id']


def test_revoking_an_unknown_device_is_not_found(store: MobileStore) -> None:
    service = PairingService(store)

    with pytest.raises(NotFound):
        service.revoke('mdev_unknown')


def test_the_default_scope_is_the_narrowest_one(store: MobileStore) -> None:
    clock = Clock()
    service = PairingService(store, clock=clock)

    request = service.request_pairing('phone')

    assert request.scopes == (MobileScope.READ_TASKS,)
