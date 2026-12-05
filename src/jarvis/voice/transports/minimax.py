"""The MiniMax transport.

Documentation followed
----------------------
* "Synchronous Text to Speech" https://platform.minimax.io/docs/api-reference/speech-t2a-websocket
  (the websocket endpoint, the task_start, task_continue and task_finish events, the
  connected_success, task_started, task_continue and task_finished server events and
  the audio_setting block)

The shape implemented here
--------------------------
    {"event": "task_start", "model": "speech-2.8-turbo",
     "voice_setting": {"voice_id": "...", "speed": 1, "vol": 1, "pitch": 1},
     "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3", "channel": 1}}

    {"event": "task_continue", "text": "..."}
    {"event": "task_finish"}

The audio comes back base64 encoded in the data block of a task_continue event.

What could not be verified
--------------------------
* No live call was made from this machine, so nothing here was exercised against
  the vendor. The transport reports transport_ready, never live_tested.
* The vendor documents a websocket text to speech protocol. A duplex protocol that
  streams recorded audio in was not verified from this machine, so this transport
  sends text turns and refuses audio input instead of guessing a shape.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import ConfigDict

from ...core.errors import Refused
from ..models import AudioChunk, ChunkKind, VoiceSessionSpec
from .base import (
    RealtimeSession,
    RealtimeTransportConfig,
    WebsocketConnection,
    WebsocketRealtimeTransport,
    base64_decode,
)

#: The endpoint published by the vendor for the websocket text to speech protocol.
MINIMAX_T2A_ENDPOINT = 'wss://api.minimax.io/ws/v1/t2a_v2'

#: The speech model the vendor documents.
MINIMAX_T2A_MODEL = 'speech-2.8-turbo'


class MiniMaxConfig(RealtimeTransportConfig):
    """The configuration of the MiniMax transport."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str = 'minimax'
    endpoint: str = MINIMAX_T2A_ENDPOINT
    model_name: str = MINIMAX_T2A_MODEL
    auth_mode: str = 'bearer'
    voice_id: str = 'English_expressive_narrator'
    speed: float = 1.0
    volume: float = 1.0
    pitch: float = 1.0
    sample_rate: int = 32000
    bitrate: int = 128000
    audio_format: str = 'mp3'
    channels: int = 1


class MiniMaxTransport(WebsocketRealtimeTransport):
    """The live MiniMax transport."""

    provider_id = 'minimax'
    connector_module = 'websockets.sync.client'
    evidence = (
        'the wire shape follows the MiniMax websocket text to speech documentation; '
        'no live call was made in this build'
    )

    def new_session(self, spec: VoiceSessionSpec, connection: WebsocketConnection) -> MiniMaxSession:
        """Build a MiniMax session."""
        return MiniMaxSession(self, spec, connection, **self.session_arguments())


class MiniMaxSession(RealtimeSession):
    """One live MiniMax session."""

    transport: MiniMaxTransport

    def send_setup(self) -> None:
        """Send the task_start message."""
        self.send_message(self.setup_message())

    def setup_message(self) -> dict[str, Any]:
        """Build the task_start message."""
        config = self.transport.config
        return {
            'event': 'task_start',
            'model': config.model_name,
            'voice_setting': {
                'voice_id': config.voice_id,
                'speed': config.speed,
                'vol': config.volume,
                'pitch': config.pitch,
            },
            'audio_setting': {
                'sample_rate': config.sample_rate,
                'bitrate': config.bitrate,
                'format': config.audio_format,
                'channel': config.channels,
            },
        }

    def encode(self, chunk: AudioChunk) -> dict[str, Any] | None:
        """Turn one outgoing chunk into a MiniMax event."""
        if chunk.kind is ChunkKind.TRANSCRIPT:
            if not chunk.text:
                raise Refused('A MiniMax task_continue event needs a text turn')
            return {'event': 'task_continue', 'text': chunk.text}
        if chunk.kind is ChunkKind.CONTROL:
            event = chunk.metadata.get('event')
            if event == 'finish':
                return {'event': 'task_finish'}
            if event == 'interrupt':
                return {'event': 'task_finish'}
            raise Refused(f'Unknown control event {event!r} for the MiniMax transport')
        if chunk.kind is ChunkKind.AUDIO_IN:
            raise Refused(
                'The documented MiniMax websocket protocol carries text in and audio out; '
                'audio input is not part of it'
            )
        raise Refused(f'A {chunk.kind.value} chunk cannot be sent to the MiniMax websocket API')

    def decode(self, message: Mapping[str, Any]) -> list[AudioChunk]:
        """Turn one incoming event into chunks."""
        chunks: list[AudioChunk] = []
        event = message.get('event')
        if event == 'connected_success':
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'setup_complete'}))
            self._record_live_session()
        elif event == 'task_started':
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'task_started'}))
        elif event == 'task_continue':
            data = message.get('data')
            if isinstance(data, Mapping):
                audio = data.get('audio')
                if audio:
                    extra = message.get('extra_info')
                    rate = self.transport.config.sample_rate
                    if isinstance(extra, Mapping):
                        rate = int(extra.get('audio_sample_rate') or rate)
                    chunks.append(
                        self.next_chunk(
                            ChunkKind.AUDIO_OUT,
                            payload=base64_decode(str(audio)),
                            sample_rate=rate,
                        )
                    )
        elif event == 'task_finished':
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'task_finished'}))
        elif event == 'task_failed':
            base_resp = message.get('base_resp')
            chunks.append(
                self.next_chunk(
                    ChunkKind.CONTROL,
                    metadata={
                        'event': 'task_failed',
                        'error': dict(base_resp) if isinstance(base_resp, Mapping) else {},
                    },
                )
            )
        return chunks

    def _record_live_session(self) -> None:
        """Count a live session only when a live connector carried it."""
        connector = self.transport.connector
        if connector is not None and getattr(connector, 'is_live', False):
            self.transport.record_live_session()
