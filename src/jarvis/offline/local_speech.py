"""A bounded transcription path for an owner-supplied WAV and an installed local model."""
from __future__ import annotations

import base64
import binascii
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import threading
import time
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..core.errors import Refused
from ..core.paths import checked_directory, is_reparse_point

SAMPLE_RATE = 16000
MAX_SECONDS = 15
MAX_WAV_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS + 4096
MAX_WAV_BASE64 = ((MAX_WAV_BYTES + 2) // 3) * 4
MAX_RUN_SECONDS = 45
LANGUAGES = frozenset({'auto', 'en', 'fr', 'ta'})
MODEL_FILES = frozenset({'model.bin', 'config.json', 'tokenizer.json'})
_PROCESS_GATE = threading.Lock()


def _pcm_from_wav(data: bytes) -> bytes:
    if len(data) > MAX_WAV_BYTES:
        raise Refused('Choose a WAV of 15 seconds or less.', code='offline_audio_too_large')
    try:
        with wave.open(io.BytesIO(data), 'rb') as wav:
            length = wav.getnframes()
            if (wav.getframerate() != SAMPLE_RATE or wav.getnchannels() != 1
                    or wav.getsampwidth() != 2 or wav.getcomptype() != 'NONE'
                    or not 1 <= length <= SAMPLE_RATE * MAX_SECONDS):
                raise Refused('Use a 16 kHz, mono, 16-bit PCM WAV of 15 seconds or less.',
                              code='offline_audio_format')
            pcm = wav.readframes(length)
            if len(pcm) != length * 2:
                raise Refused('The WAV ended before its declared audio length.', code='offline_audio_format')
    except (wave.Error, EOFError, ValueError):
        raise Refused('This file is not a supported PCM WAV.', code='offline_audio_format') from None
    if not any(pcm):
        raise Refused('This WAV is silent.', code='offline_audio_empty')
    return pcm


def _model_directory(path: Path) -> Path:
    try:
        directory = checked_directory(path)
        names: set[str] = set()
        for entry in directory.iterdir():
            info = entry.lstat()
            # CTranslate2 and its tokenizer may read local sidecars. Do not
            # pass a directory containing anything other than regular files.
            if not stat.S_ISREG(info.st_mode) or is_reparse_point(info) or info.st_nlink != 1:
                raise OSError('Model directory contains a non-local file.')
            names.add(entry.name)
        if not names >= MODEL_FILES:
            raise OSError('The local model is incomplete.')
    except (OSError, Refused):
        raise Refused('A complete local Whisper model with its tokenizer is required.',
                      code='offline_model_missing') from None
    return directory


def _check_engine() -> None:
    try:
        installed = importlib.util.find_spec('faster_whisper') is not None
    except (ImportError, ValueError):
        installed = False
    if not installed:
        raise Refused('The optional local speech engine is not installed.', code='offline_stt_missing')


def local_speech_status(model_dir: Path) -> dict[str, Any]:
    try:
        _check_engine()
        _model_directory(model_dir)
    except Refused as exc:
        return {'configured': False, 'reason': exc.message, 'code': exc.code}
    return {'configured': True, 'reason': 'Local engine and model files were found; inference has not been verified.',
            'code': 'offline_stt_configured'}


def transcribe_local_wav(audio_base64: str, language: str, *, model_dir: Path,
                         stopped: Callable[[], bool]) -> dict[str, str]:
    if language not in LANGUAGES or not audio_base64 or len(audio_base64) > MAX_WAV_BASE64:
        raise Refused('Unsupported language or audio size.', code='offline_audio_format')
    if stopped():
        raise Refused('Emergency Stop is active.', code='emergency_stopped')
    _check_engine()
    directory = _model_directory(model_dir)
    try:
        pcm = _pcm_from_wav(base64.b64decode(audio_base64, validate=True))
    except binascii.Error:
        raise Refused('The audio could not be decoded.', code='offline_audio_format') from None
    if not _PROCESS_GATE.acquire(blocking=False):
        raise Refused('A local transcription is already running.', code='offline_stt_busy')
    try:
        if stopped():
            raise Refused('Emergency Stop is active.', code='emergency_stopped')
        return _run_worker(pcm, language, directory, stopped)
    finally:
        _PROCESS_GATE.release()


def _run_worker(pcm: bytes, language: str, model_dir: Path, stopped: Callable[[], bool]) -> dict[str, str]:
    # The worker is our fixed source file under the same Python environment.
    # No shell, user-supplied executable, cloud credentials, or remote model ID.
    allowed_env = {'SYSTEMROOT', 'WINDIR', 'PATH', 'TEMP', 'TMP', 'TMPDIR', 'USERPROFILE', 'HOME'}
    env = {name: value for name, value in os.environ.items() if name.upper() in allowed_env}
    env.update({'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1',
                'HF_HUB_DISABLE_TELEMETRY': '1', 'PYTHONUTF8': '1'})
    worker = Path(__file__).with_name('local_speech_worker.py')
    try:
        process = subprocess.Popen(
            [sys.executable, '-I', str(worker), str(model_dir), language],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except OSError:
        raise Refused('The local speech engine could not start.', code='offline_stt_start_failed') from None
    try:
        deadline = time.monotonic() + MAX_RUN_SECONDS
        to_send: bytes | None = pcm
        while True:
            if stopped():
                raise Refused('Emergency Stop cancelled local transcription.', code='emergency_stopped')
            if time.monotonic() >= deadline:
                raise Refused('Local transcription exceeded its time limit.', code='offline_stt_timeout')
            try:
                output, _ = process.communicate(input=to_send, timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                to_send = None
        if stopped():
            raise Refused('Emergency Stop cancelled local transcription.', code='emergency_stopped')
        if process.returncode:
            raise Refused('The local model could not transcribe this WAV.', code='offline_stt_failed')
        payload = json.loads(output)
        if not isinstance(payload, dict) or not isinstance(payload.get('text'), str) or not isinstance(payload.get('language'), str):
            raise ValueError('Missing transcription.')
        text = payload['text'].strip()[:3000]
        if not text:
            raise Refused('No speech transcript was returned.', code='offline_stt_empty')
        return {'text': text, 'language': payload['language'][:16], 'engine': 'faster-whisper (local)'}
    except (ValueError, UnicodeError):
        raise Refused('The local engine returned an invalid transcript.', code='offline_stt_invalid') from None
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()
