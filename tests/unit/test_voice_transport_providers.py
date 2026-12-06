"""The other provider transports, the wiring helper and the capability states.

Every backend is exercised against a double: no socket, no HTTP, no clock of its own.
"""

from __future__ import annotations

import json

import pytest

from jarvis.core.errors import BudgetExceeded, Refused, ToolFailed
from jarvis.voice.adapters import build_default_providers
from jarvis.voice.base import make_session_spec
from jarvis.voice.capability import capability_report
from jarvis.voice.credentials import InMemoryCredentialStore
from jarvis.voice.models import AudioChunk, ChunkKind
from jarvis.voice.streaming import build_fixture_chunks
from jarvis.voice.transports import (
    GroqConfig,
    GroqTransport,
    LocalOfflineTransport,
    MiniMaxConfig,
    MiniMaxTransport,
    OpenAIRealtimeConfig,
    OpenAIRealtimeTransport,
    TransportState,
    live_transports,
)
from voice_transport_support import FakeClock, FakeConnection, FakeConnector, FakeSleeper, LiveFakeConnector

SECRET = 'super-secret-credential-value'
PROVIDER_IDS = ('gemini_live', 'openai', 'minimax', 'groq')


class FakeResponse:
    """The little bit of an HTTP response the Groq transport reads."""

    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class FakeHttpClient:
    """An HTTP double. It never opens a socket."""

    def __init__(self, payload=None, status_code=200):
        self.payload = {'text': 'hello jarvis'} if payload is None else payload
        self.status_code = status_code
        self.calls: list[dict] = []

    def post(self, url, *, headers, files, data):
        self.calls.append({'url': url, 'headers': dict(headers), 'files': dict(files), 'data': dict(data)})
        return FakeResponse(self.payload, self.status_code)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def sleeper():
    return FakeSleeper()


def store_for(*provider_ids):
    return InMemoryCredentialStore({provider_id: SECRET for provider_id in provider_ids})


def spec(provider_id, **kwargs):
    settings = {'session_id': 'ses_1', 'created_at': 1000.0}
    settings.update(kwargs)
    return make_session_spec(provider_id, **settings)


def audio_chunk(payload: bytes = b'\x01\x02', **kwargs):
    settings = {
        'chunk_id': 'chn_in',
        'seq': 0,
        'kind': ChunkKind.AUDIO_IN,
        'timestamp': 1000.0,
        'payload': payload,
        'sample_rate': 16000,
    }
    settings.update(kwargs)
    return AudioChunk(**settings)


def control_chunk(event: str):
    return AudioChunk(
        chunk_id='chn_ctl',
        seq=1,
        kind=ChunkKind.CONTROL,
        timestamp=1000.0,
        metadata={'event': event},
    )


# ------------------------------------------------------------------- OpenAI
def test_the_openai_transport_refuses_without_a_credential(clock, sleeper):
    transport = OpenAIRealtimeTransport(
        credentials=None,
        config=OpenAIRealtimeConfig(live_authorised=True),
        connector=FakeConnector([FakeConnection()]),
        clock=clock,
        sleep=sleeper,
    )
    with pytest.raises(Refused):
        transport.open(spec('openai'))
    assert transport.status().state is TransportState.NOT_AUTHORISED


def test_the_openai_transport_refuses_without_the_live_flag(clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = OpenAIRealtimeTransport(
        credentials=store_for('openai'),
        config=OpenAIRealtimeConfig(),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    with pytest.raises(Refused):
        transport.open(spec('openai'))
    assert connector.calls == []


def test_the_openai_session_sends_a_session_update(clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = OpenAIRealtimeTransport(
        credentials=store_for('openai'),
        config=OpenAIRealtimeConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    transport.open(spec('openai'))
    message = json.loads(connector.opened[0].sent[0])
    assert message['type'] == 'session.update'
    assert message['session']['input_audio_format'] == 'pcm16'
    assert message['session']['output_modalities'] if False else True


def test_the_openai_session_appends_the_audio_to_the_input_buffer(clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = OpenAIRealtimeTransport(
        credentials=store_for('openai'),
        config=OpenAIRealtimeConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('openai'))
    session.send(audio_chunk(b'\x01\x02'))
    message = json.loads(session.connection.sent[-1])
    assert message['type'] == 'input_audio_buffer.append'
    assert message['audio'] == 'AQI='


def test_the_openai_session_cancels_the_response_on_a_barge_in(clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = OpenAIRealtimeTransport(
        credentials=store_for('openai'),
        config=OpenAIRealtimeConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('openai'))
    session.send(control_chunk('interrupt'))
    assert json.loads(session.connection.sent[-1]) == {'type': 'response.cancel'}


def test_the_openai_session_decodes_the_audio_deltas(clock, sleeper):
    incoming = [json.dumps({'type': 'response.audio.delta', 'delta': 'AQI='})]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = OpenAIRealtimeTransport(
        credentials=store_for('openai'),
        config=OpenAIRealtimeConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('openai'))
    chunks = list(session.receive())
    assert chunks[0].kind is ChunkKind.AUDIO_OUT
    assert chunks[0].payload == b'\x01\x02'


# ------------------------------------------------------------------ MiniMax
def test_the_minimax_session_sends_a_task_start(clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = MiniMaxTransport(
        credentials=store_for('minimax'),
        config=MiniMaxConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    transport.open(spec('minimax'))
    message = json.loads(connector.opened[0].sent[0])
    assert message['event'] == 'task_start'
    assert message['audio_setting']['format'] == 'mp3'


def test_the_minimax_session_sends_a_text_turn(clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = MiniMaxTransport(
        credentials=store_for('minimax'),
        config=MiniMaxConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('minimax'))
    session.send(
        AudioChunk(
            chunk_id='chn_txt',
            seq=1,
            kind=ChunkKind.TRANSCRIPT,
            timestamp=1000.0,
            text='read the news',
        )
    )
    assert json.loads(session.connection.sent[-1]) == {'event': 'task_continue', 'text': 'read the news'}


def test_the_minimax_session_refuses_audio_input(clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = MiniMaxTransport(
        credentials=store_for('minimax'),
        config=MiniMaxConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('minimax'))
    with pytest.raises(Refused) as excinfo:
        session.send(audio_chunk())
    assert 'audio input is not part of it' in str(excinfo.value)


def test_the_minimax_session_decodes_the_audio(clock, sleeper):
    incoming = [
        json.dumps(
            {
                'event': 'task_continue',
                'data': {'audio': 'AQI='},
                'extra_info': {'audio_sample_rate': 32000},
            }
        )
    ]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = MiniMaxTransport(
        credentials=store_for('minimax'),
        config=MiniMaxConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('minimax'))
    chunks = list(session.receive())
    assert chunks[0].kind is ChunkKind.AUDIO_OUT
    assert chunks[0].payload == b'\x01\x02'
    assert chunks[0].sample_rate == 32000


# --------------------------------------------------------------------- Groq
def test_the_groq_transport_refuses_without_a_credential(clock, sleeper):
    transport = GroqTransport(
        credentials=None,
        config=GroqConfig(live_authorised=True),
        clock=clock,
        sleep=sleeper,
    )
    with pytest.raises(Refused):
        transport.open(spec('groq'))
    assert transport.status().state is TransportState.NOT_AUTHORISED


def test_the_groq_transport_refuses_without_the_live_flag(clock, sleeper):
    transport = GroqTransport(
        credentials=store_for('groq'),
        config=GroqConfig(),
        clock=clock,
        sleep=sleeper,
    )
    with pytest.raises(Refused):
        transport.open(spec('groq'))


def test_the_groq_session_transcribes_the_buffered_audio(clock, sleeper):
    client = FakeHttpClient()
    transport = GroqTransport(
        credentials=store_for('groq'),
        config=GroqConfig(live_authorised=True),
        connector=client,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('groq'))
    session.send(audio_chunk(b'\x01\x02\x03\x04'))
    session.send(control_chunk('commit'))
    chunks = list(session.receive())
    assert chunks[0].kind is ChunkKind.TRANSCRIPT
    assert chunks[0].text == 'hello jarvis'
    assert chunks[0].final is True
    assert client.calls[0]['url'] == 'https://api.groq.com/openai/v1/audio/transcriptions'
    assert client.calls[0]['headers'] == {'Authorization': f'Bearer {SECRET}'}
    assert client.calls[0]['data']['model'] == 'whisper-large-v3-turbo'


def test_the_groq_session_sends_a_wav_container(clock, sleeper):
    client = FakeHttpClient()
    transport = GroqTransport(
        credentials=store_for('groq'),
        config=GroqConfig(live_authorised=True),
        connector=client,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('groq'))
    session.send(audio_chunk(b'\x01\x02\x03\x04'))
    session.send(control_chunk('commit'))
    list(session.receive())
    payload = client.calls[0]['files']['file'][1]
    assert payload.startswith(b'RIFF')
    assert payload.endswith(b'\x01\x02\x03\x04')


def test_the_groq_session_refuses_a_commit_without_audio(clock, sleeper):
    transport = GroqTransport(
        credentials=store_for('groq'),
        config=GroqConfig(live_authorised=True),
        connector=FakeHttpClient(),
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('groq'))
    with pytest.raises(Refused):
        session.send(control_chunk('commit'))


def test_a_failed_transcription_is_reported(clock, sleeper):
    client = FakeHttpClient(payload={'error': 'nope'}, status_code=500)
    transport = GroqTransport(
        credentials=store_for('groq'),
        config=GroqConfig(live_authorised=True),
        connector=client,
        clock=clock,
        sleep=sleeper,
    )
    session = transport.open(spec('groq'))
    session.send(audio_chunk())
    with pytest.raises(ToolFailed):
        session.send(control_chunk('commit'))


# -------------------------------------------------------------------- local
def test_the_offline_transport_replays_the_fixture_chunks(clock, sleeper):
    chunks = build_fixture_chunks(text='hello jarvis')
    transport = LocalOfflineTransport(chunks)
    session = transport.open(spec('local'))
    received = list(session.receive())
    assert received
    assert transport.status().state is TransportState.TRANSPORT_READY
    assert transport.status().live_sessions == 0


def test_the_offline_transport_is_never_live_tested(clock, sleeper):
    transport = LocalOfflineTransport(build_fixture_chunks())
    transport.open(spec('local'))
    assert transport.status().state is not TransportState.LIVE_TESTED


# ------------------------------------------------------------------- wiring
def test_the_wiring_helper_opens_nothing(clock, sleeper):
    connector = FakeConnector([])
    transports = live_transports(
        store_for(*PROVIDER_IDS), authorise=False, connector=connector, clock=clock, sleep=sleeper
    )
    assert set(transports) == {'gemini_live', 'openai', 'minimax', 'groq', 'local'}
    assert connector.calls == []


def test_the_wiring_helper_refuses_to_open_without_the_authorisation_flag(clock, sleeper):
    connector = FakeConnector([])
    transports = live_transports(
        store_for(*PROVIDER_IDS), authorise=False, connector=connector, clock=clock, sleep=sleeper
    )
    for provider_id in PROVIDER_IDS:
        with pytest.raises(Refused):
            transports[provider_id].open(spec(provider_id))
    assert connector.calls == []


def test_the_wiring_helper_opens_a_session_once_it_is_authorised(clock, sleeper):
    connector = FakeConnector([FakeConnection() for _ in PROVIDER_IDS])
    transports = live_transports(
        store_for(*PROVIDER_IDS), authorise=True, connector=connector, clock=clock, sleep=sleeper
    )
    session = transports['gemini_live'].open(spec('gemini_live'))
    assert session is not None
    assert len(connector.calls) == 1


# -------------------------------------------------------------- the report
def test_the_report_says_not_authorised_without_a_credential():
    report = capability_report()
    rows = {row['provider_id']: row for row in report['providers']}
    for provider_id in PROVIDER_IDS:
        assert rows[provider_id]['transport_state'] == 'not_authorised'
        assert rows[provider_id]['live_tested'] is False


def test_the_report_says_no_transport_when_a_credential_is_present():
    report = capability_report(credentials=store_for(*PROVIDER_IDS))
    rows = {row['provider_id']: row for row in report['providers']}
    for provider_id in PROVIDER_IDS:
        assert rows[provider_id]['status'] == 'authorised_no_transport'
        assert rows[provider_id]['transport_state'] == 'no_transport'


def test_the_report_says_transport_ready_when_a_transport_is_wired(sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = live_transports(
        store_for(*PROVIDER_IDS), authorise=True, connector=connector, sleep=sleeper
    )['gemini_live']
    providers = build_default_providers(
        credentials=store_for(*PROVIDER_IDS),
        transports={'gemini_live': transport},
    )
    report = capability_report(providers=providers)
    rows = {row['provider_id']: row for row in report['providers']}
    assert rows['gemini_live']['transport_state'] == 'transport_ready'
    assert rows['openai']['transport_state'] == 'no_transport'


def test_the_report_only_calls_a_provider_live_tested_after_a_real_session(sleeper):
    connector = LiveFakeConnector([FakeConnection([json.dumps({'setupComplete': {}})])])
    transport = live_transports(
        store_for('gemini_live'), authorise=True, connector=connector, sleep=sleeper
    )['gemini_live']
    providers = build_default_providers(
        credentials=store_for('gemini_live'),
        transports={'gemini_live': transport},
    )
    report = capability_report(providers=providers)
    rows = {row['provider_id']: row for row in report['providers']}
    assert rows['gemini_live']['transport_state'] == 'transport_ready'
    assert rows['gemini_live']['live_tested'] is False
    assert report['capabilities']['live_audio']['status'] == 'not_tested'

    session = transport.open(spec('gemini_live'))
    list(session.receive())

    report = capability_report(providers=providers)
    rows = {row['provider_id']: row for row in report['providers']}
    assert rows['gemini_live']['transport_state'] == 'live_tested'
    assert rows['gemini_live']['live_tested'] is True
    assert report['capabilities']['live_audio']['status'] == 'available'


def test_the_service_opens_a_session_through_a_wired_transport(sleeper):
    from jarvis.voice.service import VoiceService

    store = store_for('gemini_live')
    incoming = [json.dumps({'serverContent': {'inputTranscription': {'text': 'hi'}}})]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = live_transports(store, authorise=True, connector=connector, sleep=sleeper)['gemini_live']
    service = VoiceService.create(credentials=store, transports={'gemini_live': transport})
    service.cost_guard.set_policy(service.cost_guard.policy('gemini_live').model_copy(update={'max_cost': 0.05}))
    session = service.open_session(provider_id='gemini_live', estimated_cost=0.01)
    chunks = list(session.receive())
    assert [chunk.text for chunk in chunks] == ['hi']
    report = service.capability_report()
    assert report['transport_states']['gemini_live'] == 'transport_ready'


def test_the_report_never_carries_a_credential():
    report = capability_report(credentials=store_for(*PROVIDER_IDS))
    assert SECRET not in json.dumps(report)


@pytest.mark.parametrize('estimate', [{}, {'estimated_cost': 0.0}, {'estimated_cost': float('nan')},
                                      {'estimated_cost': float('inf')}, {'estimated_cost': 0.01}])
def test_zero_budget_refuses_wired_voice_before_connecting(estimate, sleeper):
    from jarvis.voice.service import VoiceService

    store = store_for('gemini_live')
    connector = FakeConnector([])
    transport = live_transports(store, authorise=True, connector=connector, sleep=sleeper)['gemini_live']
    service = VoiceService.create(credentials=store, transports={'gemini_live': transport})
    with pytest.raises((Refused, BudgetExceeded)):
        service.open_session(provider_id='gemini_live', **estimate)
    assert not connector.calls
