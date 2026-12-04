"""The Groq transport.

Groq is not a duplex audio backend: the vendor documents an OpenAI compatible
transcription endpoint. This transport therefore speaks that protocol: it buffers the
audio of a turn, sends it once and yields the transcript. It never claims to be a
live voice backend.

Documentation followed
----------------------
* "Speech to Text" https://console.groq.com/docs/speech-to-text
  (the transcription endpoint and the whisper model ids)
* "API Reference" https://console.groq.com/docs/api-reference
  (the request body: model, file, language, prompt and response_format)

The shape implemented here
--------------------------
    POST https://api.groq.com/openai/v1/audio/transcriptions
    Authorization: Bearer <credential>
    multipart/form-data: file=<wav>, model=whisper-large-v3-turbo, response_format=json

    {"text": "..."}

What could not be verified
--------------------------
* No live call was made from this machine, so nothing here was exercised against
  the vendor. The transport reports transport_ready, never live_tested.
* The vendor does not document a streaming transcription response for this endpoint,
  so the transport performs one request per turn and yields one transcript.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from typing import Any, Protocol, runtime_checkable

from pydantic import ConfigDict

from ...core.errors import Refused, ToolFailed
from ...core.ids import new_id
from ..credentials import CredentialStore
from ..models import AudioChunk, ChunkKind, VoiceSessionSpec
from ..runtime import runtime_module
from .base import BaseTransport, RealtimeTransportConfig, auth_target

#: The endpoint published by the vendor.
GROQ_TRANSCRIPTION_ENDPOINT = 'https://api.groq.com/openai/v1/audio/transcriptions'

#: The transcription model the vendor documents.
GROQ_TRANSCRIPTION_MODEL = 'whisper-large-v3-turbo'


@runtime_checkable
class HttpPoster(Protocol):
    """The little bit of an HTTP client this transport needs."""

    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        files: Mapping[str, Any],
        data: Mapping[str, str],
    ) -> Any:
        """Post one multipart request and return the response."""
        ...


class GroqConfig(RealtimeTransportConfig):
    """The configuration of the Groq transport."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str = 'groq'
    endpoint: str = GROQ_TRANSCRIPTION_ENDPOINT
    model_name: str = GROQ_TRANSCRIPTION_MODEL
    auth_mode: str = 'bearer'
    language: str = ''
    prompt: str = ''
    response_format: str = 'json'


class GroqTransport(BaseTransport):
    """The live Groq transcription transport."""

    provider_id = 'groq'
    connector_module = 'httpx'
    evidence = (
        'the wire shape follows the Groq transcription documentation; no live call was made in this build'
    )

    def __init__(
        self,
        *,
        credentials: CredentialStore | None = None,
        config: GroqConfig | None = None,
        connector: HttpPoster | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
        id_factory: Callable[[], str] | None = None,
    ):
        kwargs: dict[str, Any] = {
            'credentials': credentials,
            'config': config if config is not None else GroqConfig(),
            'connector': connector,
        }
        if clock is not None:
            kwargs['clock'] = clock
        if sleep is not None:
            kwargs['sleep'] = sleep
        if id_factory is not None:
            kwargs['id_factory'] = id_factory
        super().__init__(**kwargs)

    # ----------------------------------------------------------------- contract
    def open(self, spec: VoiceSessionSpec) -> GroqSession:
        """Open a Groq session. The gate runs before anything is sent."""
        self.refuse_unless_authorised()
        self._opened += 1
        return GroqSession(
            self,
            spec,
            clock=self._clock,
            id_factory=self._id_factory,
        )

    def validate_endpoint(self) -> None:
        """Refuse an endpoint that would carry the credential in the clear."""
        validate_http_endpoint(self._config.endpoint, allow_insecure=self._config.allow_insecure_endpoint)

    def post(self, *, url: str, headers: Mapping[str, str], files: Mapping[str, Any], data: Mapping[str, str]) -> Any:
        """Post one request with the real client, resolved now."""
        client = self._connector
        if client is None:
            module = runtime_module('httpx', purpose='the Groq transcription transport')
            client = module.Client(timeout=self._config.open_timeout_seconds)
        try:
            return client.post(url, headers=dict(headers), files=dict(files), data=dict(data))
        except Exception as exc:
            raise ToolFailed(f'The Groq transport could not transcribe the audio: {exc}') from exc


class GroqSession:
    """One Groq transcription session: buffer the audio, commit, read the transcript."""

    def __init__(
        self,
        transport: GroqTransport,
        spec: VoiceSessionSpec,
        *,
        clock: Callable[[], float],
        id_factory: Callable[[], str] | None = None,
    ):
        self.transport = transport
        self.spec = spec
        self._clock = clock
        self._id_factory = id_factory or (lambda: new_id('chn'))
        self._buffer = bytearray()
        self._pending: list[AudioChunk] = []
        self._closed = False
        self._seq = 0

    @property
    def closed(self) -> bool:
        """True once the session was closed."""
        return self._closed

    def send(self, chunk: AudioChunk) -> None:
        """Buffer the audio of a turn, or commit it."""
        if self._closed:
            raise Refused('The voice session is closed')
        if chunk.kind is ChunkKind.AUDIO_IN:
            self._buffer.extend(chunk.payload)
            return
        if chunk.kind is ChunkKind.CONTROL:
            event = chunk.metadata.get('event')
            if event == 'commit':
                self.transcribe()
                return
            raise Refused(f'Unknown control event {event!r} for the Groq transport')
        raise Refused(f'A {chunk.kind.value} chunk cannot be sent to the Groq transcription API')

    def receive(self) -> Iterator[AudioChunk]:
        """Yield the transcript of the committed turn."""
        while self._pending:
            yield self._pending.pop(0)
        self._closed = True

    def close(self) -> None:
        """Close the session. Safe to call twice."""
        self._closed = True
        self._buffer.clear()

    # ------------------------------------------------------------------ internals
    def transcribe(self) -> None:
        """Send the buffered audio and queue the transcript."""
        if not self._buffer:
            raise Refused('There is no audio to transcribe')
        config = self.transport.config
        url, headers = auth_target(config, self.transport.credential())
        wav = wav_bytes(bytes(self._buffer), sample_rate=self.spec.sample_rate, channels=self.spec.channels)
        response = self.transport.post(
            url=url,
            headers=headers,
            files={'file': ('audio.wav', wav, 'audio/wav')},
            data={
                'model': config.model_name,
                'response_format': config.response_format,
                **({'language': config.language} if config.language else {}),
                **({'prompt': config.prompt} if config.prompt else {}),
            },
        )
        status_code = int(getattr(response, 'status_code', 200))
        if status_code >= 400:
            raise ToolFailed(f'The Groq transcription endpoint answered with status {status_code}')
        payload = response.json()
        text = str(payload.get('text') or '') if isinstance(payload, Mapping) else ''
        self._pending.append(
            AudioChunk(
                chunk_id=self._id_factory(),
                seq=self._seq,
                kind=ChunkKind.TRANSCRIPT,
                timestamp=self._clock(),
                text=text,
                final=True,
            )
        )
        self._seq += 1
        self._buffer.clear()


def validate_http_endpoint(endpoint: str, *, allow_insecure: bool = False) -> None:
    """Refuse an endpoint that would carry the credential in the clear."""
    if endpoint.startswith('https://'):
        return
    if allow_insecure and endpoint.startswith('http://'):
        return
    raise Refused('A live transcription endpoint must use https:// so the credential is never sent in the clear')


def wav_bytes(pcm: bytes, *, sample_rate: int, channels: int) -> bytes:
    """Wrap raw PCM16 in a WAV container the vendor accepts."""
    byte_rate = sample_rate * channels * 2
    header = b'RIFF' + (36 + len(pcm)).to_bytes(4, 'little') + b'WAVEfmt '
    header += (16).to_bytes(4, 'little')
    header += (1).to_bytes(2, 'little')
    header += channels.to_bytes(2, 'little')
    header += sample_rate.to_bytes(4, 'little')
    header += byte_rate.to_bytes(4, 'little')
    header += (channels * 2).to_bytes(2, 'little')
    header += (16).to_bytes(2, 'little')
    header += b'data' + len(pcm).to_bytes(4, 'little')
    return header + pcm
