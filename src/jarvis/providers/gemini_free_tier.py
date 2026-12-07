"""Bounded Gemini turns for an owner-verified, billing-disabled project."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import struct
import threading
import time
import wave
from collections import deque
from pathlib import Path
from typing import Any

from ..core.credential_file import FileCredentialStore
from ..core.errors import Refused
from ..core.json_file import read_json_object
from ..voice.transports.gemini_live import GeminiLiveConfig


class FreeTierGemini:
    def __init__(self, app: Any):
        self.app = app
        self.lock = threading.Lock()
        self.state_lock = threading.RLock()
        self.cancelled = threading.Event()
        self.cancelled_turns: deque[str] = deque(maxlen=100)
        self.turn_id: str | None = None
        self.socket: Any = None
        self.capture: Any = None

    def key(self) -> str:
        config = read_json_object(Path(self.app.root) / 'gemini-free-tier.json')
        key = FileCredentialStore(Path(self.app.root) / 'credentials.json').get('gemini_live')
        if not key or config.get('key_sha256') != hashlib.sha256(key.encode()).hexdigest():
            raise Refused('Verify this credential against a billing-disabled Free tier project first.')
        if config.get('billing_tier') != 'free' or config.get('model') != 'models/gemini-4-live':
            raise Refused('A verified Free tier model is required.')
        if not self.app.provider_settings.settings_for('gemini_live').owner_enabled:
            raise Refused('Enable Gemini Live in Settings first.')
        return key

    def status(self) -> dict:
        try:
            self.key()
            return {'ready': True, 'provider': 'Gemini Live', 'tier': 'free', 'model': 'gemini-4-live',
                    'phase': 'listening' if self.capture is not None else 'thinking' if self.lock.locked() else 'idle',
                    'turn_id': self.turn_id}
        except Refused as error:
            return {'ready': False, 'reason': str(error)}

    def cancel(self, turn_id: str | None = None) -> None:
        # A cancellation acknowledgement cannot race microphone acquisition.
        # If acquisition is in flight, wait for it and close the resulting stream.
        with self.state_lock:
            if turn_id is not None:
                self.cancelled_turns.append(turn_id)
                if turn_id != self.turn_id:
                    return
            self.cancelled.set()
            try:
                if self.capture is not None:
                    self.capture.close()
            finally:
                if self.socket is not None:
                    self.socket.close()

    def check(self) -> None:
        if self.cancelled.is_set() or self.turn_id in self.cancelled_turns or self.app.repos.is_stopped():
            raise Refused('Gemini turn stopped. Microphone and output are closed.')

    def turn(self, text: str, device_id: str | None = None, turn_id: str | None = None) -> dict:
        key = self.key()
        if not self.lock.acquire(blocking=False):
            raise Refused('A Gemini turn is already active.')
        with self.state_lock:
            self.turn_id = turn_id
            self.cancelled.clear()
        try:
            self.check()
            audio = bytearray()
            if device_id is not None:
                device = self.app.voice.devices.select(device_id)
                if device.sample_rate != 16000 or device.channels != 1:
                    raise Refused('Choose a mono 16 kHz microphone for this voice turn.')
                with self.state_lock:
                    self.check()
                    self.capture = self.app.voice.devices.open_capture(device_id)
                try:
                    deadline = time.monotonic() + 4
                    while time.monotonic() < deadline and len(audio) < 128000:
                        self.check()
                        frame = self.capture.read_frame()
                        if frame is None:
                            break
                        audio.extend(struct.pack('<' + 'h' * len(frame.samples), *frame.samples))
                finally:
                    self.capture.close()
                    self.capture = None
                if not audio:
                    raise Refused('The microphone delivered no audio.')
            self.check()
            return self.exchange(key, text, bytes(audio))
        except Refused:
            raise
        except Exception:
            raise Refused('Gemini turn failed. Check Free tier quota or connectivity; no fallback was used.') from None
        finally:
            try:
                with self.state_lock:
                    try:
                        if self.capture is not None:
                            self.capture.close()
                    finally:
                        self.capture = None
                        if self.socket is not None:
                            self.socket.close()
            finally:
                self.socket = None
                self.turn_id = None
                self.lock.release()

    def exchange(self, key: str, text: str, audio: bytes) -> dict:
        from websockets.sync.client import connect

        config = GeminiLiveConfig(live_authorised=True)
        pcm = bytearray()
        transcript: list[str] = []
        heard: list[str] = []
        with connect(config.endpoint, additional_headers={'x-goog-api-key': key},
                     open_timeout=10, close_timeout=2, max_size=2097152) as connection:
            with self.state_lock:
                self.check()
                self.socket = connection
            connection.send(json.dumps({'setup': {
                'model': config.model_name,
                'generationConfig': {'responseModalities': ['AUDIO']},
                'systemInstruction': {'parts': [{'text': 'You are JARVIS. Reply concisely in the language the owner uses, including Tamil, Tanglish or English. You can converse but cannot execute actions. Never claim to have controlled the PC or completed a task.'}]},
                'inputAudioTranscription': {}, 'outputAudioTranscription': {},
                'realtimeInputConfig': {'automaticActivityDetection': {'disabled': True}},
            }}))
            first = json.loads(connection.recv(timeout=15))
            if 'setupComplete' not in first:
                raise Refused('Gemini did not confirm the voice session.')
            if audio:
                connection.send(json.dumps({'realtimeInput': {'activityStart': {}}}))
                for offset in range(0, len(audio), 16000):
                    self.check()
                    connection.send(json.dumps({'realtimeInput': {'audio': {
                        'data': base64.b64encode(audio[offset:offset+16000]).decode(),
                        'mimeType': 'audio/pcm;rate=16000',
                    }}}))
                connection.send(json.dumps({'realtimeInput': {'activityEnd': {}}}))
            else:
                connection.send(json.dumps({'clientContent': {'turns': [
                    {'role': 'user', 'parts': [{'text': text}]}], 'turnComplete': True}}))
            deadline = time.monotonic() + 45
            complete = False
            while time.monotonic() < deadline:
                self.check()
                try:
                    message = json.loads(connection.recv(timeout=1))
                except TimeoutError:
                    continue
                content = message.get('serverContent', {})
                for part in content.get('modelTurn', {}).get('parts', []):
                    inline = part.get('inlineData', {})
                    if inline.get('mimeType', '').startswith('audio/pcm'):
                        pcm.extend(base64.b64decode(inline.get('data', ''), validate=True))
                        if len(pcm) > 2880000:
                            raise Refused('Voice output exceeded the turn limit.')
                transcript.append(content.get('outputTranscription', {}).get('text', ''))
                heard.append(content.get('inputTranscription', {}).get('text', ''))
                if content.get('turnComplete'):
                    complete = True
                    break
            self.check()
            if not complete or not any(transcript):
                raise Refused('Gemini did not complete a transcribed reply.')
        output = io.BytesIO()
        with wave.open(output, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(pcm)
        return {'text': ''.join(transcript), 'input_text': ''.join(heard),
                'audio': base64.b64encode(output.getvalue()).decode(), 'mime_type': 'audio/wav',
                'provider': 'Gemini Live', 'tier': 'free', 'capture_closed': True}
