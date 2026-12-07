"""The live voice path, end to end over a real socket.

The fixture is a real websocket server on the loopback interface that speaks the
vendor's documented wire shape, and the client is the real client. So the whole
path is exercised here: the credential gate, the setup message, the audio frame
in, the transcription out, and the budget.

What this proves is the plumbing and the wire. It proves nothing about the
provider, and the transport must never say otherwise: a loopback endpoint is not
a provider, so the live-session counter stays at zero and the state stays
transport_ready.
"""

from __future__ import annotations

import base64
import json
import threading

import pytest

from jarvis.core.errors import Refused
from jarvis.voice.base import make_session_spec
from jarvis.voice.credentials import InMemoryCredentialStore
from jarvis.voice.models import AudioChunk, ChunkKind
from jarvis.voice.transports.base import TransportState
from jarvis.voice.transports.gemini_live import GeminiLiveConfig, GeminiLiveTransport
from jarvis.voice.transports.openai_realtime import OpenAIRealtimeConfig, OpenAIRealtimeTransport

websockets = pytest.importorskip('websockets', reason='the websocket client is needed for the live path')

REPLY_TEXT = 'the system report is ready'


class ProtocolFixture:
    """A real websocket server that speaks the two vendor wire shapes."""

    def __init__(self) -> None:
        self.received: list[dict] = []
        self.connections = 0
        self._server = None
        self._thread: threading.Thread | None = None

    def endpoint(self) -> str:
        return f'ws://127.0.0.1:{self.port}/live'

    def start(self) -> None:
        from websockets.sync.server import serve

        self._server = serve(self._handle, '127.0.0.1', 0)
        self.port = self._server.socket.getsockname()[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()

    def _handle(self, connection) -> None:
        self.connections += 1
        try:
            setup = json.loads(connection.recv())
            self.received.append(setup)
            if 'setup' in setup:
                connection.send(json.dumps({'setupComplete': {}}))
            else:
                connection.send(json.dumps({'type': 'session.updated', 'session': {}}))
            audio = json.loads(connection.recv())
            self.received.append(audio)
            if 'setup' in setup:
                connection.send(json.dumps({'serverContent': {'modelTurn': {'parts': [
                    {'inlineData': {'mimeType': 'audio/pcm;rate=24000', 'data': base64.b64encode(b'\x01\x02').decode()}},
                ]}}}))
                connection.send(json.dumps({'serverContent': {'outputTranscription': {'text': REPLY_TEXT}}}))
            else:
                connection.send(json.dumps({
                    'type': 'response.audio.delta', 'delta': base64.b64encode(b'\x01\x02').decode(),
                }))
                connection.send(json.dumps({
                    'type': 'response.audio_transcript.done', 'transcript': REPLY_TEXT,
                }))
        except Exception:  # noqa: BLE001 - the fixture stops when the client stops
            return


@pytest.fixture(scope='module')
def fixture_server():
    server = ProtocolFixture()
    server.start()
    try:
        yield server
    finally:
        server.stop()


def _store() -> InMemoryCredentialStore:
    return InMemoryCredentialStore({'gemini_live': 'test-key', 'openai': 'test-key'})


def _spec(provider_id: str):
    return make_session_spec(provider_id, session_id='ses_live', created_at=1000.0)


def _audio() -> AudioChunk:
    return AudioChunk(
        chunk_id='chn_in', seq=0, kind=ChunkKind.AUDIO_IN, timestamp=1000.0,
        payload=b'\x01\x02', sample_rate=16000,
    )


def test_the_gemini_live_path_opens_a_real_socket_and_carries_a_turn(fixture_server):
    transport = GeminiLiveTransport(
        credentials=_store(),
        config=GeminiLiveConfig(
            live_authorised=True,
            endpoint=fixture_server.endpoint(),
            allow_insecure_endpoint=True,
        ),
    )
    session = transport.open(_spec('gemini_live'))
    session.send(_audio())
    chunks = []
    for chunk in session.receive():
        chunks.append(chunk)
        if len(chunks) >= 3:
            break
    session.close()

    setup = fixture_server.received[0]
    assert 'setup' in setup
    assert setup['setup']['generationConfig']['responseModalities'] == ['AUDIO']
    assert setup['setup']['model'].startswith('models/')
    audio = fixture_server.received[1]
    assert 'realtimeInput' in audio
    assert audio['realtimeInput']['audio']['mimeType'] == 'audio/pcm;rate=16000'
    transcripts = [chunk for chunk in chunks if chunk.kind is ChunkKind.TRANSCRIPT]
    assert any(chunk.text == REPLY_TEXT for chunk in transcripts)


def test_the_openai_realtime_path_opens_a_real_socket_and_carries_a_turn(fixture_server):
    transport = OpenAIRealtimeTransport(
        credentials=_store(),
        config=OpenAIRealtimeConfig(
            live_authorised=True,
            endpoint=fixture_server.endpoint(),
            allow_insecure_endpoint=True,
        ),
    )
    session = transport.open(_spec('openai'))
    session.send(_audio())
    chunks = []
    for chunk in session.receive():
        chunks.append(chunk)
        if len(chunks) >= 3:
            break
    session.close()

    setup = fixture_server.received[-2]
    assert setup.get('type') == 'session.update'
    assert setup['session']['modalities'] == ['text', 'audio']
    audio = fixture_server.received[-1]
    assert audio.get('type') == 'input_audio_buffer.append'
    assert audio['audio']
    transcripts = [chunk for chunk in chunks if chunk.kind is ChunkKind.TRANSCRIPT]
    assert any(chunk.text == REPLY_TEXT for chunk in transcripts)


def test_a_loopback_session_is_never_counted_as_a_live_vendor_session(fixture_server):
    """The wire is proved; the provider is not."""
    transport = GeminiLiveTransport(
        credentials=_store(),
        config=GeminiLiveConfig(
            live_authorised=True,
            endpoint=fixture_server.endpoint(),
            allow_insecure_endpoint=True,
        ),
    )
    session = transport.open(_spec('gemini_live'))
    session.send(_audio())
    for _ in session.receive():
        break
    session.close()

    status = transport.status()
    assert status.state is TransportState.TRANSPORT_READY
    assert status.live_sessions == 0
    assert status.opened_sessions == 1


def test_no_loopback_endpoint_is_ever_counted_as_a_live_vendor_session(fixture_server):
    """The whole loopback range, and the names that hide an address."""
    endpoints = (
        'ws://127.0.0.1:8080/live',
        'ws://127.0.0.2:8080/live',
        'ws://127.1:8080/live',
        'ws://[::1]:8080/live',
        'ws://2130706433:8080/live',
        'ws://127.0.0.1.nip.io:8080/live',
        'ws://localhost:8080/live',
        'ws://10.0.0.1:8080/live',
    )
    for endpoint in endpoints:
        transport = GeminiLiveTransport(
            credentials=_store(),
            config=GeminiLiveConfig(
                live_authorised=True, endpoint=endpoint, allow_insecure_endpoint=True,
            ),
        )
        assert transport.endpoint_is_loopback() is True, endpoint
        transport.record_live_session()
        status = transport.status()
        assert status.state is TransportState.TRANSPORT_READY, endpoint
        assert status.live_sessions == 0, endpoint


def test_a_vendor_endpoint_is_not_taken_for_a_loopback_one():
    transport = GeminiLiveTransport(
        credentials=_store(), config=GeminiLiveConfig(live_authorised=True),
    )
    assert transport.endpoint_is_loopback() is False
    transport.record_live_session()
    assert transport.status().state is TransportState.LIVE_TESTED
    assert transport.status().live_sessions == 1


def test_the_client_refuses_rather_than_carry_the_credential_through_a_proxy():
    """A client that cannot switch the proxy off must not be used."""
    from jarvis.voice.transports.base import ModuleConnector

    def old_client(url, **kwargs):
        raise TypeError("connect() got an unexpected keyword argument 'proxy'")

    connector = ModuleConnector(old_client)
    with pytest.raises(Refused) as exc:
        connector.connect(
            'wss://example.invalid/live', headers={}, open_timeout=1.0, close_timeout=1.0,
        )
    assert 'proxy' in str(exc.value)


def test_without_a_credential_no_socket_is_opened(fixture_server):
    transport = GeminiLiveTransport(
        credentials=InMemoryCredentialStore({}),
        config=GeminiLiveConfig(
            live_authorised=True,
            endpoint=fixture_server.endpoint(),
            allow_insecure_endpoint=True,
        ),
    )
    before = fixture_server.connections
    with pytest.raises(Refused) as exc:
        transport.open(_spec('gemini_live'))
    assert 'not authorised' in str(exc.value)
    assert fixture_server.connections == before


def test_the_live_flag_stops_the_session_even_with_a_credential(fixture_server):
    transport = GeminiLiveTransport(
        credentials=_store(),
        config=GeminiLiveConfig(
            live_authorised=False,
            endpoint=fixture_server.endpoint(),
            allow_insecure_endpoint=True,
        ),
    )
    before = fixture_server.connections
    with pytest.raises(Refused) as exc:
        transport.open(_spec('gemini_live'))
    assert 'not authorised' in str(exc.value)
    assert fixture_server.connections == before


def test_an_insecure_endpoint_is_refused_without_the_explicit_permission(fixture_server):
    transport = GeminiLiveTransport(
        credentials=_store(),
        config=GeminiLiveConfig(
            live_authorised=True,
            endpoint=fixture_server.endpoint(),
        ),
    )
    with pytest.raises(Refused) as exc:
        transport.open(_spec('gemini_live'))
    assert 'wss://' in str(exc.value)


def test_the_voice_service_refuses_a_remote_session_without_a_budget(fixture_server):
    """The budget is checked before any socket is opened."""
    from jarvis.voice.service import VoiceService

    service = VoiceService.create(
        credentials=_store(),
        transports={
            'gemini_live': GeminiLiveTransport(
                credentials=_store(),
                config=GeminiLiveConfig(
                    live_authorised=True,
                    endpoint=fixture_server.endpoint(),
                    allow_insecure_endpoint=True,
                ),
            ),
        },
    )
    before = fixture_server.connections
    with pytest.raises(Refused) as exc:
        service.open_session(provider_id='gemini_live', estimated_cost=0.0)
    assert 'cost estimate' in str(exc.value)
    assert fixture_server.connections == before
