from __future__ import annotations

import pytest

from jarvis.core.errors import Refused
from jarvis.offline import wake_session
from jarvis.offline.wake_session import WakeSession


def test_token_belongs_to_one_owner_and_can_only_run_once(tmp_path, monkeypatch):
    service = WakeSession()
    token = service.arm('owner-a', 'mic-1', 42)

    def fake_wake(devices, device_id, *, model_dir, stopped, listening, capture_closed):
        assert device_id == 'mic-1' and model_dir == tmp_path
        assert not stopped()
        assert service.phase('owner-a', token) == 'starting'
        listening()
        assert service.phase('owner-a', token) == 'listening'
        capture_closed()
        assert service.phase('owner-a', token) == 'processing'
        return {'status': 'ready'}

    monkeypatch.setattr(wake_session, 'wake_once', fake_wake)
    with pytest.raises(Refused):
        service.run('owner-b', token, None, model_dir=tmp_path, revoked=lambda _: False)
    service.cancel('owner-b', token)
    assert service.phase('owner-a', token) == 'armed'
    assert service.run('owner-a', token, None, model_dir=tmp_path, revoked=lambda mark: mark != 42) == {
        'status': 'ready',
    }
    assert service.phase('owner-a', token) == 'inactive'
    with pytest.raises(Refused):
        service.run('owner-a', token, None, model_dir=tmp_path, revoked=lambda _: False)


def test_cancel_before_listening_retires_the_token(tmp_path):
    service = WakeSession()
    token = service.arm('owner-a', 'mic-1', 42)
    service.cancel('owner-a', token)
    with pytest.raises(Refused):
        service.run('owner-a', token, None, model_dir=tmp_path, revoked=lambda _: False)
    replacement = service.arm('owner-a', 'mic-1', 43)
    assert replacement != token


def test_stop_marker_reaches_local_capture_without_rearming(tmp_path, monkeypatch):
    service = WakeSession()
    token = service.arm('owner-a', 'mic-1', 42)
    seen = []

    def fake_wake(*args, stopped, **kwargs):
        seen.append(stopped())
        raise Refused('Emergency Stop revoked the attempt.')

    monkeypatch.setattr(wake_session, 'wake_once', fake_wake)
    with pytest.raises(Refused):
        service.run('owner-a', token, None, model_dir=tmp_path, revoked=lambda mark: mark != 43)
    assert seen == [True]
    assert service.phase('owner-a', token) == 'inactive'
