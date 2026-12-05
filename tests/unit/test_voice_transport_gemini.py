"""The Gemini Live transport: the documented wire shape and the two gates.

The transport is exercised against a fake connector: no socket is opened, no clock
ticks on its own and nothing is random.
"""

from __future__ import annotations

import base64
import json

import pytest

from jarvis.core.errors import Refused, ToolFailed
from jarvis.voice.base import make_session_spec
from jarvis.voice.credentials import InMemoryCredentialStore
from jarvis.voice.models import AudioChunk, ChunkKind
from jarvis.voice.transports import (
    GEMINI_LIVE_ENDPOINT,
    GeminiLiveConfig,
    GeminiLiveTransport,
    TransportState,
)
from voice_transport_support import (
    FakeClock,
    FakeConnection,
    FakeConnector,
    FakeSleeper,
    LiveFakeConnector,
)

SECRET = 'super-secret-credential-value'


@pytest.fixture
def store():
    return InMemoryCredentialStore({'gemini_live': SECRET})


@pytest.fixture
def connector():
    return FakeConnector([FakeConnection()])


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def sleeper():
    return FakeSleeper()


def build(store, connector, clock, sleeper, **config):
    settings = {'live_authorised': True}
    settings.update(config)
    return GeminiLiveTransport(
        credentials=store,
        config=GeminiLiveConfig(**settings),
        connector=connector,
        clock=clock,
        sleep=sleeper,
        id_factory=lambda: 'chn_test',
    )


def spec(**kwargs):
    settings = {'session_id': 'ses_1', 'created_at': 1000.0}
    settings.update(kwargs)
    return make_session_spec('gemini_live', **settings)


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


# --------------------------------------------------------------------- the gates
def test_a_transport_without_a_credential_refuses_to_open(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    transport._credentials = None
    with pytest.raises(Refused) as excinfo:
        transport.open(spec())
    assert 'not authorised' in str(excinfo.value)
    assert connector.calls == []


def test_a_transport_without_the_live_flag_refuses_to_open(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper, live_authorised=False)
    with pytest.raises(Refused) as excinfo:
        transport.open(spec())
    assert 'live authorisation flag' in str(excinfo.value)
    assert connector.calls == []


def test_an_insecure_endpoint_is_refused(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper, endpoint='ws://example.test/ws')
    with pytest.raises(Refused) as excinfo:
        transport.open(spec())
    assert 'wss://' in str(excinfo.value)
    assert connector.calls == []


def test_the_endpoint_and_the_auth_header_come_from_the_configuration(store, clock, sleeper):
    connector = FakeConnector([FakeConnection()])
    transport = build(
        store,
        connector,
        clock,
        sleeper,
        endpoint='wss://example.test/ws',
        auth_mode='header',
        auth_header='x-test-key',
    )
    transport.open(spec())
    assert connector.calls[0]['url'] == 'wss://example.test/ws'
    assert connector.calls[0]['headers'] == {'x-test-key': SECRET}


def test_the_documented_endpoint_carries_no_credential(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    transport.open(spec())
    assert connector.calls[0]['url'] == GEMINI_LIVE_ENDPOINT
    assert SECRET not in connector.calls[0]['url']


def test_the_query_key_auth_mode_puts_the_credential_in_the_url(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper, auth_mode='query_key')
    transport.open(spec())
    assert connector.calls[0]['url'].endswith('?key=' + SECRET)
    assert connector.calls[0]['headers'] == {}


# ------------------------------------------------------------------ the session
def test_the_setup_message_follows_the_documented_shape(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    transport.open(spec())
    sent = json.loads(connector.opened[0].sent[0])
    assert sent['setup']['model'] == 'models/gemini-2.0-flash-live-001'
    assert sent['setup']['generationConfig']['responseModalities'] == ['AUDIO']
    assert sent['setup']['inputAudioTranscription'] == {}
    assert sent['setup']['outputAudioTranscription'] == {}


def test_the_system_instruction_is_part_of_the_setup_message(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper, system_instruction='Be brief.')
    transport.open(spec())
    sent = json.loads(connector.opened[0].sent[0])
    assert sent['setup']['systemInstruction'] == {'parts': [{'text': 'Be brief.'}]}


def test_audio_in_is_sent_as_base64_pcm(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    session.send(audio_chunk(b'\x01\x02\x03\x04'))
    message = json.loads(session.connection.sent[-1])
    assert message == {
        'realtimeInput': {
            'audio': {
                'data': base64.b64encode(b'\x01\x02\x03\x04').decode('ascii'),
                'mimeType': 'audio/pcm;rate=16000',
            }
        }
    }


def test_a_barge_in_sends_a_content_free_client_content_message(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    session.send(
        AudioChunk(
            chunk_id='chn_ctl',
            seq=1,
            kind=ChunkKind.CONTROL,
            timestamp=1000.0,
            metadata={'event': 'interrupt'},
        )
    )
    assert json.loads(session.connection.sent[-1]) == {'clientContent': {}}


def test_an_unknown_control_event_is_refused(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    with pytest.raises(Refused):
        session.send(
            AudioChunk(
                chunk_id='chn_ctl',
                seq=1,
                kind=ChunkKind.CONTROL,
                timestamp=1000.0,
                metadata={'event': 'not-a-real-event'},
            )
        )


def test_a_transcript_chunk_cannot_be_sent_to_the_live_api(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    with pytest.raises(Refused):
        session.send(
            AudioChunk(
                chunk_id='chn_txt',
                seq=1,
                kind=ChunkKind.TRANSCRIPT,
                timestamp=1000.0,
                text='hello',
            )
        )


def test_audio_out_is_decoded_into_a_chunk(store, clock, sleeper):
    payload = b'\x04\x05'
    incoming = [
        json.dumps(
            {
                'serverContent': {
                    'modelTurn': {
                        'parts': [
                            {
                                'inlineData': {
                                    'mimeType': 'audio/pcm;rate=24000',
                                    'data': base64.b64encode(payload).decode('ascii'),
                                }
                            }
                        ]
                    }
                }
            }
        )
    ]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    chunks = list(session.receive())
    assert len(chunks) == 1
    assert chunks[0].kind is ChunkKind.AUDIO_OUT
    assert chunks[0].payload == payload
    assert chunks[0].sample_rate == 24000


def test_the_input_transcription_is_decoded_into_a_transcript_chunk(store, clock, sleeper):
    incoming = [json.dumps({'serverContent': {'inputTranscription': {'text': 'hello jarvis'}}})]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    chunks = list(session.receive())
    assert chunks[0].kind is ChunkKind.TRANSCRIPT
    assert chunks[0].text == 'hello jarvis'
    assert chunks[0].final is False


def test_a_transcription_that_arrives_with_the_end_of_the_turn_is_final(store, clock, sleeper):
    incoming = [
        json.dumps(
            {
                'serverContent': {
                    'inputTranscription': {'text': 'hello jarvis'},
                    'turnComplete': True,
                }
            }
        )
    ]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    chunks = list(session.receive())
    assert chunks[0].final is True


def test_the_output_transcription_is_decoded_into_a_transcript_chunk(store, clock, sleeper):
    incoming = [json.dumps({'outputTranscription': {'text': 'how can I help'}})]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    chunks = list(session.receive())
    assert chunks[0].kind is ChunkKind.TRANSCRIPT
    assert chunks[0].text == 'how can I help'


def test_an_interruption_is_reported_as_a_control_chunk(store, clock, sleeper):
    incoming = [json.dumps({'serverContent': {'interrupted': True}})]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    chunks = list(session.receive())
    assert chunks[0].kind is ChunkKind.CONTROL
    assert chunks[0].metadata['event'] == 'interrupted'


def test_a_tool_call_is_reported_and_never_executed(store, clock, sleeper):
    incoming = [json.dumps({'toolCall': {'id': 'call_1', 'name': 'do_something'}})]
    connector = FakeConnector([FakeConnection(incoming)])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    chunks = list(session.receive())
    assert chunks[0].metadata['event'] == 'tool_call'
    assert 'never executes' in chunks[0].metadata['note']


def test_a_message_that_cannot_be_parsed_is_dropped(store, clock, sleeper):
    connector = FakeConnector([FakeConnection(['not json at all'])])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    assert list(session.receive()) == []


# ------------------------------------------------------------ timeout and retry
def test_a_failed_connection_is_retried_a_bounded_number_of_times(store, clock, sleeper):
    connector = FakeConnector([FakeConnection()], failures=2)
    transport = build(store, connector, clock, sleeper, max_attempts=3, retry_backoff_seconds=0.5)
    transport.open(spec())
    assert len(connector.calls) == 3
    assert sleeper.waits == [0.5, 1.0]


def test_a_connection_that_never_works_fails_after_the_bounded_attempts(store, clock, sleeper):
    connector = FakeConnector([], failures=9)
    transport = build(store, connector, clock, sleeper, max_attempts=2, retry_backoff_seconds=0.1)
    with pytest.raises(ToolFailed) as excinfo:
        transport.open(spec())
    assert '2 attempt(s)' in str(excinfo.value)
    assert len(connector.calls) == 2


def test_a_dropped_connection_is_reconnected(store, clock, sleeper):
    first = FakeConnection([json.dumps({'serverContent': {'inputTranscription': {'text': 'one'}}})])
    second = FakeConnection([json.dumps({'serverContent': {'inputTranscription': {'text': 'two'}}})])
    connector = FakeConnector([first, second])
    transport = build(store, connector, clock, sleeper, max_attempts=2)
    session = transport.open(spec())
    chunks = list(session.receive())
    assert [chunk.text for chunk in chunks] == ['one', 'two']
    # one call for the session, one for the reconnect that worked and two for the
    # bounded reconnect attempts that failed
    assert len(connector.calls) == 4
    assert json.loads(second.sent[0])['setup']['model'] == 'models/gemini-2.0-flash-live-001'


def test_a_session_that_only_times_out_ends_when_its_budget_is_spent(store, clock, sleeper):
    connector = FakeConnector([FakeConnection([], on_empty='timeout')])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec(session_id='ses_2', max_duration_seconds=2.0))
    assert list(session.receive()) == []
    assert session.closed is True


def test_a_closed_session_sends_nothing_more(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    session.close()
    session.close()
    with pytest.raises(Refused):
        session.send(audio_chunk())
    assert session.closed is True


# ------------------------------------------------------------------- the status
def test_the_status_is_not_authorised_without_a_credential(connector, clock, sleeper):
    transport = GeminiLiveTransport(
        credentials=None,
        config=GeminiLiveConfig(live_authorised=True),
        connector=connector,
        clock=clock,
        sleep=sleeper,
    )
    status = transport.status()
    assert status.state is TransportState.NOT_AUTHORISED
    assert status.authorised is False


def test_the_status_is_not_authorised_without_the_live_flag(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper, live_authorised=False)
    status = transport.status()
    assert status.state is TransportState.NOT_AUTHORISED
    assert 'live authorisation flag' in status.detail


def test_the_status_is_transport_ready_once_both_gates_are_open(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    status = transport.status()
    assert status.state is TransportState.TRANSPORT_READY
    assert status.authorised is True
    assert status.live_sessions == 0


def test_a_fake_session_never_reaches_the_live_tested_state(store, clock, sleeper):
    connector = FakeConnector([FakeConnection([json.dumps({'setupComplete': {}})])])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    list(session.receive())
    assert transport.status().state is TransportState.TRANSPORT_READY


def test_a_live_session_is_counted_when_a_live_connector_carried_it(store, clock, sleeper):
    connector = LiveFakeConnector([FakeConnection([json.dumps({'setupComplete': {}})])])
    transport = build(store, connector, clock, sleeper)
    session = transport.open(spec())
    list(session.receive())
    status = transport.status()
    assert status.state is TransportState.LIVE_TESTED
    assert status.live_sessions == 1


def test_the_status_never_carries_the_credential(store, connector, clock, sleeper):
    transport = build(store, connector, clock, sleeper)
    status = transport.status()
    assert SECRET not in status.detail
    assert SECRET not in repr(status)
