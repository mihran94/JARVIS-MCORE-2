"""The OpenAI realtime transport.

Documentation followed
----------------------
* "Realtime client events" https://developers.openai.com/api/reference/resources/realtime/client-events
  (session.update, input_audio_buffer.append, input_audio_buffer.commit,
  response.create, response.cancel)
* "Realtime server events" https://developers.openai.com/api/reference/resources/realtime/server-events
  (session.updated, response.audio.delta, response.audio_transcript.delta,
  response.audio_transcript.done, conversation.item.input_audio_transcription.*)

The shape implemented here
--------------------------
The first message configures the session:

    {"type": "session.update",
     "session": {"modalities": ["text", "audio"],
                 "input_audio_format": "pcm16",
                 "output_audio_format": "pcm16",
                 "input_audio_transcription": {"model": "..."},
                 "turn_detection": {"type": "server_vad"}}}

Audio in is appended to the input buffer as base64:

    {"type": "input_audio_buffer.append", "audio": "<base64 pcm16>"}

Audio out arrives as deltas:

    {"type": "response.audio.delta", "delta": "<base64 pcm16>"}

A barge-in cancels the response that is being generated:

    {"type": "response.cancel"}

What could not be verified
--------------------------
* No live call was made from this machine, so nothing here was exercised against
  the vendor. The transport reports transport_ready, never live_tested.
* The model name and the transcription model change over time; both are
  configuration, not constants.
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
    base64_encode,
)

#: The endpoint published by the vendor.
OPENAI_REALTIME_ENDPOINT = 'wss://api.openai.com/v1/realtime'

#: The model the realtime API documents. The integrator overrides it.
OPENAI_REALTIME_MODEL = 'gpt-realtime'


class OpenAIRealtimeConfig(RealtimeTransportConfig):
    """The configuration of the OpenAI realtime transport."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str = 'openai'
    endpoint: str = OPENAI_REALTIME_ENDPOINT
    model_name: str = OPENAI_REALTIME_MODEL
    auth_mode: str = 'bearer'
    modalities: tuple[str, ...] = ('text', 'audio')
    input_audio_format: str = 'pcm16'
    output_audio_format: str = 'pcm16'
    input_audio_transcription: bool = True
    input_transcription_model: str = 'gpt-4o-mini-transcribe'
    turn_detection: str = 'server_vad'


class OpenAIRealtimeTransport(WebsocketRealtimeTransport):
    """The live OpenAI realtime transport."""

    provider_id = 'openai'
    connector_module = 'websockets.sync.client'
    evidence = (
        'the wire shape follows the OpenAI realtime API documentation; no live call was made in this build'
    )

    def new_session(self, spec: VoiceSessionSpec, connection: WebsocketConnection) -> OpenAIRealtimeSession:
        """Build an OpenAI realtime session."""
        return OpenAIRealtimeSession(self, spec, connection, **self.session_arguments())


class OpenAIRealtimeSession(RealtimeSession):
    """One live OpenAI realtime session."""

    transport: OpenAIRealtimeTransport

    def send_setup(self) -> None:
        """Send the session.update message."""
        self.send_message(self.setup_message())

    def setup_message(self) -> dict[str, Any]:
        """Build the session.update message."""
        config = self.transport.config
        session: dict[str, Any] = {
            'modalities': list(config.modalities),
            'input_audio_format': config.input_audio_format,
            'output_audio_format': config.output_audio_format,
        }
        if config.system_instruction:
            session['instructions'] = config.system_instruction
        if config.input_audio_transcription:
            session['input_audio_transcription'] = {'model': config.input_transcription_model}
        if config.turn_detection:
            session['turn_detection'] = {'type': config.turn_detection}
        return {'type': 'session.update', 'session': session}

    def encode(self, chunk: AudioChunk) -> dict[str, Any] | None:
        """Turn one outgoing chunk into a realtime event."""
        if chunk.kind is ChunkKind.AUDIO_IN:
            return {'type': 'input_audio_buffer.append', 'audio': base64_encode(chunk.payload)}
        if chunk.kind is ChunkKind.CONTROL:
            event = chunk.metadata.get('event')
            if event == 'interrupt':
                return {'type': 'response.cancel'}
            if event == 'commit':
                return {'type': 'input_audio_buffer.commit'}
            if event == 'respond':
                return {'type': 'response.create'}
            raise Refused(f'Unknown control event {event!r} for the OpenAI realtime transport')
        raise Refused(f'A {chunk.kind.value} chunk cannot be sent to the OpenAI realtime API')

    def decode(self, message: Mapping[str, Any]) -> list[AudioChunk]:
        """Turn one incoming event into chunks."""
        chunks: list[AudioChunk] = []
        event = message.get('type')
        if event == 'response.audio.delta':
            delta = message.get('delta')
            if delta:
                chunks.append(
                    self.next_chunk(ChunkKind.AUDIO_OUT, payload=base64_decode(str(delta)))
                )
        elif event == 'response.audio_transcript.delta':
            chunks.append(self.next_chunk(ChunkKind.TRANSCRIPT, text=str(message.get('delta') or '')))
        elif event in ('response.audio_transcript.done', 'conversation.item.input_audio_transcription.completed'):
            chunks.append(
                self.next_chunk(ChunkKind.TRANSCRIPT, text=str(message.get('transcript') or ''), final=True)
            )
        elif event == 'conversation.item.input_audio_transcription.delta':
            chunks.append(self.next_chunk(ChunkKind.TRANSCRIPT, text=str(message.get('delta') or '')))
        elif event == 'session.updated':
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'setup_complete'}))
            self._record_live_session()
        elif event == 'response.done':
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'response_done'}))
        elif event == 'input_audio_buffer.committed':
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'input_committed'}))
        elif event == 'error':
            error = message.get('error')
            chunks.append(
                self.next_chunk(
                    ChunkKind.CONTROL,
                    metadata={'event': 'error', 'error': dict(error) if isinstance(error, Mapping) else {}},
                )
            )
        return chunks

    def _record_live_session(self) -> None:
        """Count a live session only when a live connector carried it."""
        connector = self.transport.connector
        if connector is not None and getattr(connector, 'is_live', False):
            self.transport.record_live_session()
