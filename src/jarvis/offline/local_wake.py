"""One explicitly armed local wake cue. No tasks, storage, upload or standby loop."""

from __future__ import annotations

import re
import struct
import time
from collections.abc import Callable
from pathlib import Path
from unicodedata import normalize

from ..core.errors import Refused
from ..voice.devices import AudioDeviceManager
from ..voice.models import AudioDeviceKind
from .local_speech import _PROCESS_GATE, SAMPLE_RATE, _check_engine, _model_directory, _run_worker

_WINDOW_SECONDS = 3
_MIN_PEAK = 600
_PHRASE = re.compile(r'(hey|hi)[, ]+jarvis[.!?]?')
_MAX_ATTEMPT_SECONDS = 4


def _active(stopped: Callable[[], bool]) -> None:
    if stopped():
        raise Refused('Emergency Stop cancelled the local wake attempt.', code='emergency_stopped')


def _capture(devices: AudioDeviceManager, device_id: str, stopped: Callable[[], bool],
             listening: Callable[[], None], meter: Callable[[float], None] | None = None) -> bytes:
    device = devices.select(device_id)
    if (device.kind is not AudioDeviceKind.INPUT or device.sample_rate != SAMPLE_RATE
            or device.channels != 1):
        raise Refused('Choose an available 16 kHz mono microphone.', code='offline_wake_format')
    _active(stopped)
    gate = devices.open_capture(device_id)
    audio = bytearray()
    deadline = time.monotonic() + _MAX_ATTEMPT_SECONDS
    remaining = SAMPLE_RATE * _WINDOW_SECONDS
    peak = 0
    try:
        _active(stopped)
        listening()
        while remaining:
            _active(stopped)
            if time.monotonic() >= deadline:
                raise Refused('The microphone did not deliver a full local sample.', code='offline_wake_timeout')
            frame = gate.read_available_frame()
            if frame is None:
                time.sleep(0.02)
                continue
            if (frame.sample_rate != SAMPLE_RATE or frame.channels != 1 or not frame.samples
                    or len(frame.samples) > SAMPLE_RATE):
                raise Refused('The microphone changed format during capture.', code='offline_wake_format')
            chunk = frame.samples[:remaining]
            frame_peak = max(map(abs, chunk))
            peak = max(peak, frame_peak)
            if meter is not None:
                meter(min(1.0, frame_peak / 32768))
            audio.extend(struct.pack(f'<{len(chunk)}h', *chunk))
            remaining -= len(chunk)
        _active(stopped)
    finally:
        gate.close()
    if not getattr(gate.capture, 'closed', False):
        raise Refused('Microphone closure could not be verified.', code='offline_wake_not_closed')
    return bytes(audio) if peak >= _MIN_PEAK else b''


def wake_once(devices: AudioDeviceManager, device_id: str, *, model_dir: Path,
              stopped: Callable[[], bool], listening: Callable[[], None],
              capture_closed: Callable[[], None] = lambda: None) -> dict[str, object]:
    """Recognize only a standalone phrase, using the exact installed local STT model."""
    _active(stopped)
    _check_engine()
    directory = _model_directory(model_dir)
    if not _PROCESS_GATE.acquire(blocking=False):
        raise Refused('Another local speech operation is running.', code='offline_stt_busy')
    try:
        _active(stopped)
        pcm = _capture(devices, device_id, stopped, listening)
        capture_closed()
        phrase: str | None = None
        if pcm:
            _active(stopped)
            try:
                reply = _run_worker(pcm, 'en', directory, stopped)
            except Refused as exc:
                if exc.code != 'offline_stt_empty':
                    raise
            else:
                spoken = ' '.join(normalize('NFC', reply['text']).casefold().split())
                match = _PHRASE.fullmatch(spoken)
                if match is not None:
                    phrase = f'{match.group(1).capitalize()} Jarvis'
        _active(stopped)
        return {'status': 'ready' if phrase else 'not_detected', 'phrase': phrase,
                'microphone_closed': True, 'method': 'one-shot local transcription',
                'task_started': False, 'provider_called': False, 'audio_saved': False}
    finally:
        _PROCESS_GATE.release()


def dictate_once(devices: AudioDeviceManager, device_id: str, *, model_dir: Path,
                 stopped: Callable[[], bool], listening: Callable[[], None],
                 capture_closed: Callable[[], None], language: str,
              meter: Callable[[float], None] | None = None) -> dict[str, object]:
    from .local_speech import LANGUAGES
    if language not in LANGUAGES:
        raise Refused('Choose a supported local transcription language.')
    _active(stopped)
    _check_engine()
    directory = _model_directory(model_dir)
    if not _PROCESS_GATE.acquire(blocking=False):
        raise Refused('Another local speech operation is running.', code='offline_stt_busy')
    try:
        pcm = (_capture(devices, device_id, stopped, listening, meter) if meter is not None
               else _capture(devices, device_id, stopped, listening))
        capture_closed()
        result = {'text': '', 'language': language}
        if pcm:
            try:
                result = _run_worker(pcm, language, directory, stopped)
            except Refused as exc:
                if exc.code != 'offline_stt_empty':
                    raise
        _active(stopped)
        return {**result, 'microphone_closed': True, 'provider_called': False,
                'task_started': False, 'audio_saved': False}
    finally:
        _PROCESS_GATE.release()
