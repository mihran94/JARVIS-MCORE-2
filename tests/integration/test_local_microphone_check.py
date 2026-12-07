"""The owner hardware check is explicit, guarded and returns no audio."""

import pytest

from jarvis.core.audio_config import audio_devices
from jarvis.core.errors import Refused
from jarvis.voice.devices import AudioDeviceManager, FixtureAudioBackend
from jarvis.voice.local_check import check_microphone
from jarvis.voice.models import AudioDevice, AudioDeviceKind, AudioFrame


class TrackedBackend(FixtureAudioBackend):
    def __init__(self):
        super().__init__(
            [AudioDevice(device_id='mic', name='Test mic', kind=AudioDeviceKind.INPUT)],
            frames=[AudioFrame(frame_id='f', index=0, timestamp=0, samples=(1, 2))],
        )
        self.captures = []

    def open_capture(self, device_id):
        capture = super().open_capture(device_id)
        self.captures.append(capture)
        return capture


def test_real_device_backend_requires_persisted_opt_in(tmp_path):
    assert audio_devices(tmp_path / 'absent.json') is None
    settings = tmp_path / 'audio.json'
    settings.write_text('{"enabled": false}')
    assert audio_devices(settings) is None


def test_probe_closes_both_streams_and_returns_no_audio():
    backend = TrackedBackend()
    result = check_microphone(AudioDeviceManager(backend), 'mic', stopped=lambda: False)
    assert result['passed'] and result['ended_closed']
    assert 'samples' not in result and result['provider_calls'] == 0
    assert len(backend.captures) == 2
    assert all(c.closed and c.read_count == 1 for c in backend.captures)


def test_stop_blocks_initial_capture_and_reopening():
    backend = TrackedBackend()
    manager = AudioDeviceManager(backend)
    with pytest.raises(Refused):
        check_microphone(manager, 'mic', stopped=lambda: True)
    assert not backend.captures
    calls = iter([False, False, True])
    with pytest.raises(Refused):
        check_microphone(manager, 'mic', stopped=lambda: next(calls))
    assert len(backend.captures) == 1 and backend.captures[0].closed


def test_read_failure_closes_capture():
    backend = TrackedBackend()
    backend._frames = []
    with pytest.raises(Refused):
        check_microphone(AudioDeviceManager(backend), 'mic', stopped=lambda: False)
    assert backend.captures[0].closed


def test_api_requires_owner_csrf_and_honours_stop(app, api_factory):
    backend = TrackedBackend()
    app.voice.devices = AudioDeviceManager(backend, preferred_input='mic')
    anon, _ = api_factory(authenticated=False)
    assert anon.get('/api/voice/devices').status_code == 401
    client, csrf = api_factory()
    assert client.get('/api/voice/devices').json()['preferred_input'] == 'mic'
    endpoint = '/api/voice/microphone/check'
    assert client.post(endpoint, json={'device_id': 'mic'}).status_code == 403
    assert not backend.captures
    headers = {'X-Jarvis-CSRF': csrf}
    response = client.post(endpoint, json={'device_id': 'mic'}, headers=headers)
    assert response.status_code == 200 and response.json()['ended_closed']
    app.orchestrator.emergency_stop()
    before = len(backend.captures)
    assert client.post(endpoint, json={'device_id': 'mic'}, headers=headers).status_code == 403
    assert len(backend.captures) == before
