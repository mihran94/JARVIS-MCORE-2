"""The real microphone backend: absent, present, muted, lost and recovered.

The backend is exercised against a fake sounddevice module, so no hardware and no
audio library are needed.
"""

from __future__ import annotations

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.voice import microphone
from jarvis.voice.capability import capability_report
from jarvis.voice.devices import AudioDeviceManager, DeviceBackendState
from jarvis.voice.microphone import SoundDeviceBackend, pcm16_samples
from jarvis.voice.models import AudioDeviceKind

MIC = 'sounddevice:0'
SPEAKER = 'sounddevice:1'


class FakeStream:
    """A sounddevice stream double that counts every read."""

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.started = False
        self.reads = 0
        self.written: list[bytes] = []

    def start(self):
        self.started = True

    def read(self, frames):
        self.reads += 1
        return (b'\x01\x00\xff\x7f', False)

    def write(self, payload):
        self.written.append(payload)

    def stop(self):
        self.started = False

    def close(self):
        self.started = False


class FakeSoundDevice:
    """A sounddevice double."""

    def __init__(self, devices=None):
        self.devices = (
            devices
            if devices is not None
            else [
                {
                    'name': 'Built-in microphone',
                    'index': 0,
                    'max_input_channels': 1,
                    'max_output_channels': 0,
                    'default_samplerate': 48000.0,
                },
                {
                    'name': 'Built-in speaker',
                    'index': 1,
                    'max_input_channels': 0,
                    'max_output_channels': 2,
                    'default_samplerate': 48000.0,
                },
            ]
        )
        self.streams: list[FakeStream] = []

    def query_devices(self):
        return list(self.devices)

    def RawInputStream(self, **kwargs):
        stream = FakeStream(**kwargs)
        self.streams.append(stream)
        return stream

    def RawOutputStream(self, **kwargs):
        stream = FakeStream(**kwargs)
        self.streams.append(stream)
        return stream

    def lose(self, device_id: str):
        """Take a device away, as an unplugged microphone would."""
        index = int(device_id.split(':')[1])
        self.devices = [device for device in self.devices if device['index'] != index]

    def mark_unavailable(self, device_id: str):
        """Keep the device listed but make it unusable, as a busy driver does."""
        index = int(device_id.split(':')[1])
        for device in self.devices:
            if device['index'] == index:
                device['available'] = False

    def restore(self, device_id: str):
        """Plug the device back in."""
        index = int(device_id.split(':')[1])
        if any(device['index'] == index for device in self.devices):
            return
        self.devices.append(
            {
                'name': 'Built-in microphone',
                'index': index,
                'max_input_channels': 1,
                'max_output_channels': 0,
                'default_samplerate': 48000.0,
            }
        )


def refuse_runtime(name, *, purpose):
    """Stand in for a missing audio library."""
    raise Refused(f'{purpose} needs the {name!r} package, which is not installed')


@pytest.fixture
def backend():
    return SoundDeviceBackend(module=FakeSoundDevice())


@pytest.fixture
def manager(backend):
    return AudioDeviceManager(backend, preferred_input=MIC)


# --------------------------------------------------------------- without the library
def test_without_the_library_the_backend_reports_unavailable(monkeypatch):
    monkeypatch.setattr(microphone, 'runtime_module', refuse_runtime)
    backend = SoundDeviceBackend()
    status = backend.status()
    assert status.state is DeviceBackendState.UNAVAILABLE
    assert 'not installed' in status.detail
    assert status.device_count == 0


def test_without_the_library_no_device_is_invented(monkeypatch):
    monkeypatch.setattr(microphone, 'runtime_module', refuse_runtime)
    backend = SoundDeviceBackend()
    assert backend.list_devices() == ()


def test_without_the_library_a_capture_is_refused_with_the_reason(monkeypatch):
    monkeypatch.setattr(microphone, 'runtime_module', refuse_runtime)
    backend = SoundDeviceBackend()
    with pytest.raises(Refused) as excinfo:
        backend.open_capture(MIC)
    assert 'not installed' in str(excinfo.value)


def test_without_the_library_the_manager_reports_no_device(monkeypatch):
    monkeypatch.setattr(microphone, 'runtime_module', refuse_runtime)
    manager = AudioDeviceManager(SoundDeviceBackend())
    assert manager.devices() == ()
    status = manager.backend_status()
    assert status.state is DeviceBackendState.UNAVAILABLE
    assert status.detail


def test_the_report_says_the_microphone_backend_is_unavailable(monkeypatch):
    monkeypatch.setattr(microphone, 'runtime_module', refuse_runtime)
    manager = AudioDeviceManager(SoundDeviceBackend())
    report = capability_report(devices=manager)
    assert report['capabilities']['microphone_backend']['status'] == 'unavailable'
    assert report['capabilities']['microphone_backend']['detail']


# ------------------------------------------------------------------ with the library
def test_the_devices_are_enumerated_from_the_backend(backend):
    devices = backend.list_devices()
    assert [device.device_id for device in devices] == [MIC, SPEAKER]
    assert devices[0].kind is AudioDeviceKind.INPUT
    assert devices[1].kind is AudioDeviceKind.OUTPUT
    assert devices[0].backend == 'sounddevice'


def test_the_backend_status_counts_the_devices(backend):
    status = backend.status()
    assert status.state is DeviceBackendState.AVAILABLE
    assert status.device_count == 2


def test_the_report_says_the_microphone_backend_is_available(backend):
    report = capability_report(devices=AudioDeviceManager(backend))
    assert report['capabilities']['microphone_backend']['status'] == 'available'


def test_a_capture_reads_the_frames_as_little_endian_pcm(backend, manager):
    gate = manager.open_capture(MIC)
    frame = gate.read_frame()
    assert frame is not None
    assert frame.samples == (1, 32767)
    assert frame.sample_rate == 48000


def test_pcm_samples_are_decoded_as_signed_little_endian():
    assert pcm16_samples(b'\x01\x00\xff\x7f') == (1, 32767)


def test_a_muted_microphone_never_reads_from_the_device(backend, manager):
    gate = manager.open_capture(MIC)
    stream = backend._module.streams[-1]
    gate.set_muted(True)
    for _ in range(10):
        assert gate.read_frame() is None
    assert stream.reads == 0
    assert gate.delivered_frames == 0
    assert gate.suppressed_frames == 10
    assert not stream.started


def test_the_device_is_read_again_once_the_gate_is_open(backend, manager):
    gate = manager.open_capture(MIC)
    stream = backend._module.streams[-1]
    gate.set_muted(True)
    gate.read_frame()
    assert stream.reads == 0
    gate.set_muted(False)
    assert gate.read_frame() is not None
    assert stream.reads == 0
    assert not stream.started
    fresh = backend._module.streams[-1]
    assert fresh is not stream
    assert fresh.started and fresh.reads == 1
    gate.close()
    gate.set_muted(False)
    assert not fresh.started
    assert len(backend._module.streams) == 2


# ------------------------------------------------------------------- device loss
def test_a_lost_device_is_detected_and_recovery_is_bounded(backend, manager):
    assert manager.detect_loss(MIC) is False
    backend._module.lose(MIC)
    assert manager.detect_loss(MIC) is True
    outcome = manager.recover(MIC, reason='the microphone was unplugged')
    assert outcome.status.value == 'unavailable'
    assert outcome.attempts <= 2
    with pytest.raises(Refused):
        manager.open_capture(MIC)


def test_a_device_that_was_marked_lost_stays_refused(backend, manager):
    backend._module.lose(MIC)
    assert manager.recover(MIC, reason='unplugged').status.value == 'unavailable'
    backend._module.restore(MIC)
    with pytest.raises(Refused):
        manager.open_capture(MIC)


def test_the_recovery_moves_to_the_preferred_device(backend):
    backend._module.devices.append(
        {
            'name': 'USB microphone',
            'index': 2,
            'max_input_channels': 1,
            'max_output_channels': 0,
            'default_samplerate': 48000.0,
        }
    )
    manager = AudioDeviceManager(backend, preferred_input='sounddevice:2')
    backend._module.mark_unavailable(MIC)
    outcome = manager.recover(MIC, reason='the microphone was unplugged')
    assert outcome.status.value == 'recovered'
    assert outcome.recovered_device_id == 'sounddevice:2'
    assert manager.open_capture('sounddevice:2') is not None


def test_an_unknown_device_is_not_found(backend, manager):
    with pytest.raises(NotFound):
        manager.open_capture('sounddevice:9')


# ---------------------------------------------------------------------- playback
def test_playback_writes_to_the_speaker(backend, manager):
    playback = manager.open_playback(SPEAKER)
    playback.write(b'\x01\x02')
    assert backend._module.streams[-1].written == [b'\x01\x02']
    playback.close()
    playback.close()


def test_a_backend_without_playback_refuses_to_play():
    from jarvis.voice.devices import FixtureAudioBackend
    from jarvis.voice.models import AudioDevice

    backend = FixtureAudioBackend((AudioDevice(device_id='mic_1', name='Microphone', kind=AudioDeviceKind.INPUT),))
    manager = AudioDeviceManager(backend)
    with pytest.raises(Refused):
        manager.open_playback('mic_1')


def test_streams_bind_the_selected_nondefault_portaudio_indices():
    module = FakeSoundDevice([
        {'name': 'Unused', 'max_input_channels': 0, 'max_output_channels': 0},
        {'name': 'USB microphone', 'max_input_channels': 1},
        {'name': 'USB speaker', 'max_output_channels': 2},
    ])
    backend = SoundDeviceBackend(module=module)
    devices = {d.name: d for d in backend.list_devices()}
    with pytest.raises(Refused):
        backend.open_capture(devices['USB speaker'].device_id)
    with pytest.raises(Refused):
        backend.open_playback(devices['USB microphone'].device_id)
    assert not module.streams

    capture = backend.open_capture(devices['USB microphone'].device_id)
    playback = backend.open_playback(devices['USB speaker'].device_id)
    try:
        assert [stream.kwargs['device'] for stream in module.streams] == [1, 2]
    finally:
        capture.close()
        playback.close()


def test_unmute_discards_the_old_stream_and_its_buffer(backend, manager):
    gate = manager.open_capture(MIC)
    old = backend._module.streams[-1]
    old.read = lambda frames: (b"{\x00", False)
    assert gate.read_frame().samples == (123,)
    gate.set_muted(True)
    assert not old.started
    gate.set_muted(False)
    assert gate.read_frame().samples == (1, 32767)
    assert backend._module.streams[-1] is not old
    gate.close()


def test_failed_reopen_stays_muted(backend, manager):
    gate = manager.open_capture(MIC)
    gate.set_muted(True)
    backend._module.lose(MIC)
    with pytest.raises(NotFound):
        gate.set_muted(False)
    assert gate.muted
    assert gate.read_frame() is None
    assert not backend._module.streams[0].started
    gate.close()


def test_close_failure_refuses_unmute_and_can_retry(backend, manager):
    gate = manager.open_capture(MIC)
    stream = backend._module.streams[-1]
    close = stream.close
    stream.close = lambda: (_ for _ in ()).throw(OSError("device close failed"))
    with pytest.raises(OSError):
        gate.set_muted(True)
    assert gate.muted
    with pytest.raises(Refused):
        gate.set_muted(False)
    assert len(backend._module.streams) == 1
    stream.close = close
    gate.set_muted(True)
    gate.set_muted(False)
    assert len(backend._module.streams) == 2
    gate.close()
