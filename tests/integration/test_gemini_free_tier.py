"""Free-tier dispatch requires verified credential binding and explicit owner enablement."""
import hashlib

import pytest

from jarvis.core.credential_file import FileCredentialStore
from jarvis.core.errors import Refused
from jarvis.core.json_file import write_json_object
from jarvis.providers.gemini_free_tier import FreeTierGemini


def verified(app):
    FileCredentialStore(app.root / 'credentials.json').set('gemini_live', 'fixture-key')
    app.provider_settings.set_authorised('gemini_live', True)
    write_json_object(app.root / 'gemini-free-tier.json', {
        'billing_tier': 'free', 'model': 'models/gemini-4-live',
        'key_sha256': hashlib.sha256(b'fixture-key').hexdigest(),
    })
    return FreeTierGemini(app)


def test_changed_credential_fails_closed(app):
    service = verified(app)
    assert service.status()['ready']
    FileCredentialStore(app.root / 'credentials.json').set('gemini_live', 'changed')
    assert not service.status()['ready']


def test_cancel_waits_for_in_flight_microphone_acquisition(app, monkeypatch):
    import threading
    from types import SimpleNamespace

    service = verified(app)
    acquiring = threading.Event()
    release = threading.Event()
    cancel_started = threading.Event()
    acknowledged = threading.Event()
    capture = SimpleNamespace(closed=False)
    capture.close = lambda: setattr(capture, 'closed', True)
    capture.read_frame = lambda: None
    def open_capture(_):
        acquiring.set()
        assert release.wait(5)
        return capture
    monkeypatch.setattr(app.repos, 'is_stopped', lambda: False)
    monkeypatch.setattr(app.voice.devices, 'select', lambda _: SimpleNamespace(sample_rate=16000, channels=1))
    monkeypatch.setattr(app.voice.devices, 'open_capture', open_capture)
    exchanged = []
    monkeypatch.setattr(service, 'exchange', lambda *args: exchanged.append(args))
    def run():
        with pytest.raises(Refused):
            service.turn('', 'fixture', 'opening')
    def cancel():
        cancel_started.set()
        service.cancel('opening')
        assert capture.closed
        acknowledged.set()
    worker = threading.Thread(target=run)
    stopper = threading.Thread(target=cancel)
    worker.start()
    try:
        assert acquiring.wait(5)
        stopper.start()
        assert cancel_started.wait(5)
        assert not acknowledged.wait(0.05)
    finally:
        release.set()
        worker.join(5)
        if stopper.ident is not None:
            stopper.join(5)
    assert not worker.is_alive() and not stopper.is_alive()
    assert acknowledged.is_set() and capture.closed
    assert not exchanged and not service.lock.locked()


def test_other_turn_cancellation_does_not_close_current_resources(app):
    from types import SimpleNamespace

    service = verified(app)
    closed = []
    service.turn_id = 'current'
    service.capture = SimpleNamespace(close=lambda: closed.append('capture'))
    service.cancel('older')
    assert not closed and not service.cancelled.is_set()
    service.cancel('current')
    assert closed == ['capture'] and service.cancelled.is_set()


def test_cancel_arriving_before_turn_prevents_exchange(app, monkeypatch):
    service = verified(app)
    exchanged = []
    monkeypatch.setattr(service, 'exchange', lambda *args: exchanged.append(args))
    service.cancel('pending-turn')
    with pytest.raises(Refused):
        service.turn('hello', turn_id='pending-turn')
    assert not exchanged
    assert not service.lock.locked()


def test_stop_and_disabled_provider_block_exchange(app):
    service = verified(app)
    app.orchestrator.emergency_stop()
    with pytest.raises(Refused):
        service.turn('hello')
    app.provider_settings.set_authorised('gemini_live', False)
    assert not service.status()['ready']


def test_api_requires_session_csrf_and_passes_turn(app, api_factory, monkeypatch):
    verified(app)
    calls = []
    def exchange(self, key, text, audio):
        calls.append((text, audio))
        return {'text': 'fixture reply', 'audio': '', 'tier': 'free'}
    monkeypatch.setattr(FreeTierGemini, 'exchange', exchange)
    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.post('/api/gemini/turn', json={'text': 'hello'}).status_code == 401
    client, csrf = api_factory()
    assert client.post('/api/gemini/turn', json={'text': 'hello'}).status_code == 403
    result = client.post('/api/gemini/turn', json={'text': 'hello'}, headers={'X-Jarvis-CSRF': csrf})
    assert result.status_code == 200
    assert result.json()['text'] == 'fixture reply'
    assert calls == [('hello', b'')]


def test_muting_capture_discards_old_frames_and_unmute_uses_fresh_capture(app, monkeypatch):
    from types import SimpleNamespace
    service = verified(app)
    captures = []
    def open_capture(device_id):
        capture = SimpleNamespace(closed=False, reads=0)
        def close():
            capture.closed = True
        def read():
            capture.reads += 1
            if len(captures) == 1:
                service.cancel('old-turn')
                return SimpleNamespace(samples=(111,))
            return SimpleNamespace(samples=(222,)) if capture.reads == 1 else None
        capture.close = close
        capture.read_frame = read
        captures.append(capture)
        return capture
    monkeypatch.setattr(app.voice.devices, 'select', lambda _: SimpleNamespace(sample_rate=16000, channels=1))
    monkeypatch.setattr(app.voice.devices, 'open_capture', open_capture)
    sent = []
    monkeypatch.setattr(service, 'exchange', lambda key, text, audio: sent.append(audio) or {'text': 'fixture'})
    with pytest.raises(Refused):
        service.turn('', 'fixture', 'old-turn')
    assert captures[0].closed and not sent and not service.lock.locked()
    service.turn('', 'fixture', 'fresh-turn')
    assert len(captures) == 2 and captures[1].closed
    assert sent == [b'\xde\x00']
    assert service.status()['phase'] == 'idle'
