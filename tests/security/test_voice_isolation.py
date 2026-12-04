"""Isolation of the voice stack.

The voice package must not reach the task layer, must not open a socket, must not
write to the owner's disk and must stop capturing the moment the microphone is muted.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import jarvis
from jarvis.core.errors import Refused
from jarvis.voice.devices import AudioDeviceManager, CaptureGate, CountingCapture, FixtureAudioBackend
from jarvis.voice.models import AudioDevice, AudioDeviceKind, AudioFrame
from jarvis.voice.service import VoiceService

SRC_DIR = str(Path(jarvis.__file__).resolve().parents[1])


def frame(index: int = 0) -> AudioFrame:
    return AudioFrame(frame_id=f'frm_{index}', index=index, timestamp=0.0, samples=(1200, -1200))


@pytest.fixture
def backend():
    return FixtureAudioBackend(
        (
            AudioDevice(device_id='mic_1', name='Built-in microphone', kind=AudioDeviceKind.INPUT),
            AudioDevice(device_id='speaker_1', name='Built-in speaker', kind=AudioDeviceKind.OUTPUT),
        ),
        frames=[frame(0), frame(1), frame(2)],
    )


def test_importing_the_voice_package_does_not_import_the_task_layer():
    # The package is put on the path from inside the child. Handing the child a
    # rebuilt environment block is what breaks process creation on Windows, where the
    # inherited block carries hidden per-drive entries that a rebuilt one must not.
    code = (
        f'import sys; sys.path.insert(0, {SRC_DIR!r});'
        'import jarvis.voice;'
        "print('jarvis.tasks' in sys.modules, 'jarvis.tools' in sys.modules, 'jarvis.policy' in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'False False False'


def test_the_voice_stack_never_opens_a_socket(monkeypatch):
    import socket

    def forbidden(*args, **kwargs):
        raise AssertionError('the voice stack must not open a socket')

    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)

    from jarvis.voice.streaming import build_fixture_chunks

    service = VoiceService.create(local_chunks=build_fixture_chunks())
    decision = service.select_provider(provider_id='local')
    assert decision.provider_id == 'local'
    session = service.open_session(provider_id='local')
    assert list(session.receive())


def test_a_muted_microphone_reads_no_frame_at_all(backend):
    manager = AudioDeviceManager(backend, preferred_input='mic_1')
    gate = manager.open_capture('mic_1')
    capture = gate.capture
    assert isinstance(capture, CountingCapture)

    gate.set_muted(True)
    for _ in range(10):
        assert gate.read_frame() is None

    assert capture.read_count == 0
    assert gate.delivered_frames == 0
    assert gate.suppressed_frames == 10


def test_the_gate_stops_reading_the_moment_it_is_muted(backend):
    manager = AudioDeviceManager(backend, preferred_input='mic_1')
    gate = manager.open_capture('mic_1')
    capture = gate.capture

    assert gate.read_frame() is not None
    assert capture.read_count == 1

    gate.set_muted(True)
    gate.read_frame()
    assert capture.read_count == 1

    gate.set_muted(False)
    assert gate.read_frame() is not None
    assert capture.read_count == 2


def test_a_gate_without_a_mute_always_delivers(backend):
    capture = CountingCapture('mic_1', [frame(0)])
    gate = CaptureGate(capture)
    assert gate.muted is False
    assert gate.read_frame() is not None
    assert gate.delivered_frames == 1


def test_the_voice_stack_writes_nothing_to_the_disk(tmp_path, backend):
    service = VoiceService.create(devices=AudioDeviceManager(backend, preferred_input='mic_1'))
    service.conversation.start()
    service.conversation.begin_turn(transcript='check my pc status')
    service.conversation.speak()
    service.conversation.interrupt(reason='barge in')
    request = service.plan('hey jarvis check my pc status')
    assert request.goal == 'check my pc status'
    assert list(tmp_path.iterdir()) == []


def test_the_device_list_comes_from_the_injected_backend(backend):
    manager = AudioDeviceManager(backend)
    assert [device.device_id for device in manager.devices()] == ['mic_1', 'speaker_1']
    assert backend.open_calls == []


def test_a_lost_device_is_not_silently_replaced(backend):
    manager = AudioDeviceManager(backend, preferred_input='mic_1')
    backend.set_available('mic_1', False)
    outcome = manager.recover('mic_1', reason='unplugged')
    assert outcome.status.value == 'unavailable'
    with pytest.raises(Refused):
        manager.open_capture('mic_1')
