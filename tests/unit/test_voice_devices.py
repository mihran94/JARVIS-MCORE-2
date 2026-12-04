"""Audio device selection, recovery and the capture gate."""

from __future__ import annotations

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.voice.devices import (
    AudioDeviceManager,
    CountingCapture,
    FixtureAudioBackend,
)
from jarvis.voice.models import AudioDevice, AudioDeviceKind, AudioFrame, RecoveryStatus


def frame(index: int = 0) -> AudioFrame:
    return AudioFrame(frame_id=f'frm_{index}', index=index, timestamp=0.0, samples=(100, 200))


@pytest.fixture
def devices():
    return (
        AudioDevice(device_id='mic_1', name='Built-in microphone', kind=AudioDeviceKind.INPUT),
        AudioDevice(device_id='mic_2', name='USB microphone', kind=AudioDeviceKind.INPUT),
        AudioDevice(device_id='speaker_1', name='Built-in speaker', kind=AudioDeviceKind.OUTPUT),
    )


@pytest.fixture
def backend(devices):
    return FixtureAudioBackend(devices, frames=[frame(0), frame(1)])


def test_the_devices_are_enumerated(backend):
    manager = AudioDeviceManager(backend)
    assert len(manager.devices()) == 3
    assert len(manager.devices(AudioDeviceKind.INPUT)) == 2
    assert len(manager.devices(AudioDeviceKind.OUTPUT)) == 1


def test_a_device_is_selected(backend):
    manager = AudioDeviceManager(backend, preferred_input='mic_2')
    assert manager.select('mic_1').name == 'Built-in microphone'
    assert manager.preferred(AudioDeviceKind.INPUT).device_id == 'mic_2'


def test_an_unknown_device_is_not_found(backend):
    manager = AudioDeviceManager(backend)
    with pytest.raises(NotFound):
        manager.select('mic_9')


def test_an_unavailable_device_is_refused(backend):
    backend.set_available('mic_1', False)
    manager = AudioDeviceManager(backend)
    with pytest.raises(Refused):
        manager.select('mic_1')


def test_a_muted_gate_reads_no_frame_at_all(backend):
    manager = AudioDeviceManager(backend)
    gate = manager.open_capture('mic_1')
    capture = backend.open_capture('mic_1')

    gate.set_muted(True)
    assert gate.read_frame() is None
    assert capture.read_count == 0
    assert gate.delivered_frames == 0
    assert gate.suppressed_frames == 1


def test_unmuting_the_gate_delivers_the_frames_again(backend):
    manager = AudioDeviceManager(backend)
    gate = manager.open_capture('mic_1')
    gate.set_muted(True)
    gate.read_frame()
    gate.set_muted(False)
    delivered = gate.read_frame()
    assert delivered is not None
    assert gate.delivered_frames == 1


def test_the_gate_counts_the_frames_it_refused(backend):
    manager = AudioDeviceManager(backend)
    gate = manager.open_capture('mic_1')
    gate.set_muted(True)
    for _ in range(5):
        gate.read_frame()
    assert gate.suppressed_frames == 5
    assert gate.delivered_frames == 0


def test_a_lost_device_is_detected(backend):
    manager = AudioDeviceManager(backend)
    assert manager.detect_loss('mic_1') is False
    backend.set_available('mic_1', False)
    assert manager.detect_loss('mic_1') is True


def test_recovery_uses_the_preferred_device(backend):
    backend.set_available('mic_1', False)
    manager = AudioDeviceManager(backend, preferred_input='mic_2')
    outcome = manager.recover('mic_1', reason='the device was unplugged')
    assert outcome.status is RecoveryStatus.RECOVERED
    assert outcome.recovered_device_id == 'mic_2'
    assert outcome.attempts >= 1


def test_a_device_that_cannot_be_recovered_is_reported_unavailable(backend):
    backend.set_available('mic_1', False)
    manager = AudioDeviceManager(backend)
    outcome = manager.recover('mic_1', reason='the device was unplugged')
    assert outcome.status is RecoveryStatus.UNAVAILABLE
    assert manager.lost_devices() == ('mic_1',)


def test_a_lost_device_is_refused_afterwards(backend):
    backend.set_available('mic_1', False)
    manager = AudioDeviceManager(backend)
    manager.recover('mic_1', reason='the device was unplugged')
    with pytest.raises(Refused):
        manager.select('mic_1')
    with pytest.raises(Refused):
        manager.open_capture('mic_1')


def test_the_recovery_attempts_are_bounded(backend):
    backend.set_available('mic_1', False)
    manager = AudioDeviceManager(backend, max_recovery_attempts=2)
    outcome = manager.recover('mic_1', reason='the device was unplugged')
    assert outcome.attempts <= 2


def test_a_capture_counts_every_read(backend):
    capture = backend.open_capture('mic_1')
    assert isinstance(capture, CountingCapture)
    assert capture.read_frame() is not None
    assert capture.read_count == 1
    capture.close()
    assert capture.closed is True


def test_the_gate_can_be_closed_twice(backend):
    manager = AudioDeviceManager(backend)
    gate = manager.open_capture('mic_1')
    gate.close()
    gate.close()
