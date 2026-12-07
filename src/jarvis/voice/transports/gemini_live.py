"""The Gemini Live transport.

Documentation followed
----------------------
This transport implements the wire shape published by Google for the Live API:

* "Get started with Gemini Live API using WebSockets"
  https://ai.google.dev/gemini-api/docs/live-api/get-started-websocket
  (endpoint, the setup message, realtime input audio, the server content shapes and
  the transcription fields)
* "Live API - WebSockets API reference"
  https://ai.google.dev/api/live
  (BidiGenerateContentSetup, BidiGenerateContentRealtimeInput,
  BidiGenerateContentClientContent, BidiGenerateContentServerContent, GoAway)
* "Live API capabilities guide"
  https://ai.google.dev/gemini-api/docs/live-api/capabilities
  (audio format: raw little endian 16 bit PCM, input 16 kHz, output always 24 kHz)
* "Session management with Live API"
  https://ai.google.dev/gemini-api/docs/live-api/session-management
  (the GoAway message, session resumption, and the connection lifetime, which
  the vendor now publishes as fifteen minutes for audio only and two minutes for
  audio with video)
* "Gemini Live API reference" (Vertex AI and Gemini Enterprise)
  https://docs.cloud.google.com/vertex-ai/generative-ai/docs/model-reference/multimodal-live
  (the server message set, including the top level inputTranscription and
  outputTranscription messages)

The shape implemented here
--------------------------
The first message of a session is the setup message:

    {"setup": {"model": "models/<MODEL>",
               "generationConfig": {"responseModalities": ["AUDIO"]},
               "systemInstruction": {"parts": [{"text": "..."}]},
               "inputAudioTranscription": {},
               "outputAudioTranscription": {}}}

Audio in is sent as a realtime input message with one inline audio blob:

    {"realtimeInput": {"audio": {"data": "<base64 pcm16>",
                                 "mimeType": "audio/pcm;rate=16000"}}}

Audio out arrives in the server content, one inline blob per part:

    {"serverContent": {"modelTurn": {"parts": [{"inlineData":
        {"mimeType": "audio/pcm;rate=24000", "data": "<base64 pcm16>"}}]}}}

The transcriptions arrive either inside the server content or as their own message:
inputTranscription is the user's speech, outputTranscription is the model's speech.
The server also reports the life cycle of a turn: generationComplete, turnComplete
and, when the user talks over the model, interrupted.

A barge-in is a clientContent message: the vendor documents that a clientContent
message interrupts the current model generation. This transport sends a content free
clientContent message, so nothing is appended to the conversation history.

What could not be verified
--------------------------
* No live call was made from this machine. Nothing in this file was exercised
  against the vendor, so the transport reports transport_ready, never live_tested.
* The model id, the availability of the Live models for a given account and the
  exact transcription configuration fields change over time. The endpoint, the
  model and the transcription switches are configuration, not constants.
* The vendor's WebSocket quickstart puts the API key in the query string. This
  transport defaults to the x-goog-api-key header instead, so the secret does not
  end up in a URL that a log line could capture. The query_key auth mode exists for
  an integrator who needs the documented URL form.
* The wire names are written in the camelCase form the current quickstarts use.
  The server accepts the original proto field names as well, and the decoder
  accepts both forms.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from pydantic import ConfigDict

from ...core.errors import Refused, ToolFailed
from ..models import AudioChunk, ChunkKind, VoiceSessionSpec
from .base import (
    RealtimeSession,
    RealtimeTransportConfig,
    WebsocketConnection,
    WebsocketRealtimeTransport,
    base64_decode,
    base64_encode,
)

#: The endpoint published by the vendor. The credential is never part of it: the
#: credential comes from the credential store and is added by the auth mode.
GEMINI_LIVE_ENDPOINT = (
    'wss://generativelanguage.googleapis.com/ws/'
    'google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent'
)

#: The model the Live API documents. The integrator overrides it with the model
#: their account can actually reach.
GEMINI_LIVE_MODEL = 'models/gemini-4-live'

#: The input sample rate the Live API documents for microphone audio.
GEMINI_LIVE_INPUT_RATE = 16000

#: The output sample rate the Live API always uses.
GEMINI_LIVE_OUTPUT_RATE = 24000

_RATE_PATTERN = re.compile(r'rate=(\d+)')


class GeminiLiveConfig(RealtimeTransportConfig):
    """The configuration of the Gemini Live transport."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str = 'gemini_live'
    endpoint: str = GEMINI_LIVE_ENDPOINT
    model_name: str = GEMINI_LIVE_MODEL
    auth_mode: str = 'header'
    auth_header: str = 'x-goog-api-key'
    auth_query_param: str = 'key'
    response_modalities: tuple[str, ...] = ('AUDIO',)
    input_audio_transcription: bool = True
    output_audio_transcription: bool = True
    speech_config: dict[str, Any] | None = None
    send_turn_complete_on_close: bool = False


class GeminiLiveTransport(WebsocketRealtimeTransport):
    """The live Gemini transport.

    It is reachable only when the credential store holds a credential for
    gemini_live and the configuration carries the explicit live_authorised flag.
    """

    provider_id = 'gemini_live'
    connector_module = 'websockets.sync.client'
    evidence = (
        'the wire shape follows the Gemini Live API documentation; no live call was made in this build'
    )

    def new_session(self, spec: VoiceSessionSpec, connection: WebsocketConnection) -> GeminiLiveSession:
        """Build a Gemini Live session."""
        return GeminiLiveSession(self, spec, connection, **self.session_arguments())


class GeminiLiveSession(RealtimeSession):
    """One live Gemini Live session."""

    transport: GeminiLiveTransport

    def send_setup(self) -> None:
        """Send the setup message the vendor requires as the first message."""
        self.send_message(self.setup_message())

    def setup_message(self) -> dict[str, Any]:
        """Build the setup message for this session."""
        config = self.transport.config
        setup: dict[str, Any] = {
            'model': config.model_name,
            'generationConfig': {'responseModalities': list(config.response_modalities)},
        }
        if config.system_instruction:
            setup['systemInstruction'] = {'parts': [{'text': config.system_instruction}]}
        if config.speech_config:
            setup['generationConfig']['speechConfig'] = dict(config.speech_config)
        if config.input_audio_transcription:
            setup['inputAudioTranscription'] = {}
        if config.output_audio_transcription:
            setup['outputAudioTranscription'] = {}
        return {'setup': setup}

    def encode(self, chunk: AudioChunk) -> dict[str, Any] | None:
        """Turn one outgoing chunk into a Live API message."""
        if chunk.kind is ChunkKind.AUDIO_IN:
            return {
                'realtimeInput': {
                    'audio': {
                        'data': base64_encode(chunk.payload),
                        'mimeType': f'audio/pcm;rate={chunk.sample_rate}',
                    }
                }
            }
        if chunk.kind is ChunkKind.CONTROL:
            event = chunk.metadata.get('event')
            if event == 'interrupt':
                return {'clientContent': {}}
            if event == 'audio_stream_end':
                return {'realtimeInput': {'audioStreamEnd': True}}
            raise Refused(f'Unknown control event {event!r} for the Gemini Live transport')
        raise Refused(f'A {chunk.kind.value} chunk cannot be sent to the Gemini Live API')

    def decode(self, message: Mapping[str, Any]) -> list[AudioChunk]:
        """Turn one incoming message into chunks."""
        chunks: list[AudioChunk] = []
        server_content = message.get('serverContent') or message.get('server_content')
        if isinstance(server_content, Mapping):
            chunks.extend(self._decode_server_content(server_content))
        for key in ('inputTranscription', 'input_transcription'):
            transcription = message.get(key)
            if isinstance(transcription, Mapping):
                chunks.append(self._transcript_chunk(transcription.get('text') or ''))
        for key in ('outputTranscription', 'output_transcription'):
            transcription = message.get(key)
            if isinstance(transcription, Mapping):
                chunks.append(self._transcript_chunk(transcription.get('text') or ''))
        if 'setupComplete' in message or 'setup_complete' in message:
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'setup_complete'}))
            self._record_live_session()
        go_away = message.get('goAway') or message.get('go_away')
        if isinstance(go_away, Mapping):
            chunks.append(
                self.next_chunk(
                    ChunkKind.CONTROL,
                    metadata={'event': 'go_away', 'time_left': str(go_away.get('timeLeft') or '')},
                )
            )
        tool_call = message.get('toolCall') or message.get('tool_call')
        if isinstance(tool_call, Mapping):
            chunks.append(
                self.next_chunk(
                    ChunkKind.CONTROL,
                    metadata={
                        'event': 'tool_call',
                        'tool_call': dict(tool_call),
                        'note': 'the voice stack never executes a tool call',
                    },
                )
            )
        cancelled = message.get('toolCallCancellation') or message.get('tool_call_cancellation')
        if isinstance(cancelled, Mapping):
            chunks.append(
                self.next_chunk(
                    ChunkKind.CONTROL,
                    metadata={'event': 'tool_call_cancelled', 'tool_call': dict(cancelled)},
                )
            )
        usage = message.get('usageMetadata') or message.get('usage_metadata')
        if isinstance(usage, Mapping):
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'usage', 'usage': dict(usage)}))
        return chunks

    def close(self) -> None:
        """Close the session, telling the vendor the turn is over when asked."""
        if not self.closed:
            config = self.transport.config
            if config.send_turn_complete_on_close:
                try:
                    self.send_message({'clientContent': {'turnComplete': True}})
                except (Refused, ToolFailed) as exc:
                    self._last_error = str(exc)
        super().close()

    # ------------------------------------------------------------------ internals
    def _decode_server_content(self, server_content: Mapping[str, Any]) -> list[AudioChunk]:
        chunks: list[AudioChunk] = []
        model_turn = server_content.get('modelTurn') or server_content.get('model_turn')
        if isinstance(model_turn, Mapping):
            parts = model_turn.get('parts')
            if isinstance(parts, list):
                for part in parts:
                    if not isinstance(part, Mapping):
                        continue
                    inline = part.get('inlineData') or part.get('inline_data')
                    if not isinstance(inline, Mapping):
                        continue
                    data = inline.get('data')
                    if not data:
                        continue
                    mime = str(inline.get('mimeType') or inline.get('mime_type') or '')
                    chunks.append(
                        self.next_chunk(
                            ChunkKind.AUDIO_OUT,
                            payload=base64_decode(str(data)),
                            sample_rate=_sample_rate(mime, GEMINI_LIVE_OUTPUT_RATE),
                        )
                    )
        final = bool(server_content.get('generationComplete') or server_content.get('turnComplete'))
        for key in ('inputTranscription', 'input_transcription'):
            transcription = server_content.get(key)
            if isinstance(transcription, Mapping):
                chunks.append(self._transcript_chunk(transcription.get('text') or '', final=final))
        for key in ('outputTranscription', 'output_transcription'):
            transcription = server_content.get(key)
            if isinstance(transcription, Mapping):
                chunks.append(self._transcript_chunk(transcription.get('text') or '', final=final))
        if server_content.get('interrupted'):
            chunks.append(
                self.next_chunk(
                    ChunkKind.CONTROL,
                    metadata={'event': 'interrupted', 'note': 'the model turn was interrupted'},
                )
            )
        if server_content.get('generationComplete'):
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'generation_complete'}))
        if server_content.get('turnComplete'):
            chunks.append(self.next_chunk(ChunkKind.CONTROL, metadata={'event': 'turn_complete'}))
        return chunks

    def _transcript_chunk(self, text: str, *, final: bool = False) -> AudioChunk:
        return self.next_chunk(ChunkKind.TRANSCRIPT, text=text, final=final)

    def _record_live_session(self) -> None:
        """Count a live session only when a live connector carried it."""
        connector = self.transport.connector
        if connector is not None and getattr(connector, 'is_live', False):
            self.transport.record_live_session()


def _sample_rate(mime_type: str, fallback: int) -> int:
    """Read the sample rate out of a mime type such as audio/pcm;rate=24000."""
    match = _RATE_PATTERN.search(mime_type)
    if match is None:
        return fallback
    try:
        rate = int(match.group(1))
    except ValueError:
        return fallback
    if rate < 8000 or rate > 48000:
        return fallback
    return rate


__all__ = [
    'GEMINI_LIVE_ENDPOINT',
    'GEMINI_LIVE_INPUT_RATE',
    'GEMINI_LIVE_MODEL',
    'GEMINI_LIVE_OUTPUT_RATE',
    'GeminiLiveConfig',
    'GeminiLiveSession',
    'GeminiLiveTransport',
]
