"""The conversation state machine, barge-in and bounded interruptions."""

from __future__ import annotations

import pytest

from jarvis.core.errors import InvalidState, Refused
from jarvis.voice.conversation import (
    TRANSITIONS,
    ConversationSession,
    PlaybackController,
    assert_transition,
    can_transition,
)
from jarvis.voice.models import AudioChunk, ChunkKind, ConversationState


class Recorder:
    def __init__(self):
        self.events: list[dict] = []

    def append(self, *, event, actor='system', reason=None, metadata=None):
        self.events.append({'event': event, 'reason': reason, 'metadata': metadata or {}})
        return len(self.events)


def chunk(kind: ChunkKind = ChunkKind.AUDIO_OUT) -> AudioChunk:
    return AudioChunk(chunk_id='chn_1', seq=0, kind=kind, timestamp=0.0)


def session(**overrides) -> ConversationSession:
    kwargs = {'max_turns': 3, 'max_interruptions': 2}
    kwargs.update(overrides)
    return ConversationSession(**kwargs)


def test_the_happy_path_is_legal():
    conversation = session()
    assert conversation.state is ConversationState.IDLE
    assert conversation.start() is ConversationState.LISTENING
    assert conversation.begin_turn(transcript='hello') is not None
    assert conversation.state is ConversationState.THINKING
    assert conversation.speak() is ConversationState.SPEAKING
    assert conversation.finish_turn() is ConversationState.LISTENING


def test_the_legal_transitions_are_declared():
    assert TRANSITIONS[ConversationState.ENDED] == frozenset()
    assert can_transition(ConversationState.SPEAKING, ConversationState.INTERRUPTED)
    assert not can_transition(ConversationState.IDLE, ConversationState.SPEAKING)
    with pytest.raises(InvalidState):
        assert_transition(ConversationState.IDLE, ConversationState.SPEAKING)


def test_an_illegal_transition_is_refused():
    conversation = session()
    with pytest.raises(InvalidState):
        conversation.speak()


def test_the_turn_record_is_kept():
    conversation = session()
    conversation.start()
    conversation.begin_turn(transcript='check my pc', language='en')
    conversation.speak()
    conversation.finish_turn()
    turns = conversation.turns
    assert len(turns) == 1
    assert turns[0].transcript == 'check my pc'
    assert turns[0].language == 'en'
    assert turns[0].ended_at is not None
    assert turns[0].index == 0


def test_the_turn_budget_is_bounded():
    conversation = session(max_turns=2)
    conversation.start()
    for _ in range(2):
        conversation.begin_turn(transcript='hello')
        conversation.speak()
        conversation.finish_turn()
    with pytest.raises(Refused):
        conversation.begin_turn(transcript='hello')
    assert conversation.state is ConversationState.ENDED


def test_a_barge_in_cancels_the_playback_and_is_recorded():
    recorder = Recorder()
    conversation = session(recorder=recorder)
    conversation.start()
    conversation.begin_turn(transcript='tell me a story')
    conversation.speak()
    conversation.push_output(chunk())

    record = conversation.interrupt(reason='the owner spoke over the reply', source='vad')
    assert conversation.state is ConversationState.INTERRUPTED
    assert record.cancelled_playback is True
    assert record.reason == 'the owner spoke over the reply'
    assert record.source == 'vad'
    assert conversation.playback.cancelled is True
    assert recorder.events
    assert recorder.events[0]['event'] == 'voice.interruption'


def test_no_output_is_emitted_after_a_barge_in():
    conversation = session()
    conversation.start()
    conversation.begin_turn()
    conversation.speak()
    assert conversation.push_output(chunk()) is True
    conversation.interrupt(reason='barge in')
    assert conversation.push_output(chunk()) is False
    assert conversation.playback.dropped_chunks == 1


def test_the_interruption_budget_is_bounded():
    conversation = session(max_interruptions=1)
    conversation.start()
    conversation.begin_turn()
    conversation.speak()
    conversation.interrupt(reason='first barge in')
    conversation.resume()
    conversation.begin_turn(transcript='again')
    conversation.speak()
    with pytest.raises(Refused):
        conversation.interrupt(reason='second barge in')
    assert len(conversation.interruptions) == 1
    assert len(conversation.refused_interruptions) == 1
    assert conversation.refused_interruptions[0]['code'] == 'interruption_budget_exhausted'


def test_the_session_keeps_answering_after_a_refused_interruption():
    conversation = session(max_interruptions=1)
    conversation.start()
    conversation.begin_turn()
    conversation.speak()
    conversation.interrupt(reason='first barge in')
    conversation.resume()
    conversation.begin_turn(transcript='again')
    conversation.speak()
    with pytest.raises(Refused):
        conversation.interrupt(reason='second barge in')
    assert conversation.state is ConversationState.SPEAKING
    assert conversation.push_output(chunk()) is True


def test_an_interruption_without_a_reason_is_refused():
    conversation = session()
    conversation.start()
    conversation.begin_turn()
    conversation.speak()
    with pytest.raises(Refused):
        conversation.interrupt(reason='  ')


def test_the_session_can_be_ended():
    conversation = session()
    conversation.start()
    conversation.end(reason='owner ended')
    assert conversation.state is ConversationState.ENDED
    with pytest.raises(InvalidState):
        conversation.start()


def test_the_records_summarise_the_session():
    conversation = session()
    conversation.start()
    conversation.begin_turn(transcript='hello')
    conversation.speak()
    conversation.interrupt(reason='barge in')
    records = conversation.records()
    assert records['state'] == 'interrupted'
    assert records['turns'] == 1
    assert records['interruptions'] == 1
    assert records['playback_cancelled'] is True


def test_the_playback_controller_drops_chunks_after_a_cancel():
    playback = PlaybackController()
    playback.start()
    assert playback.push(chunk()) is True
    playback.cancel('stop')
    assert playback.push(chunk()) is False
    assert playback.dropped_chunks == 1
    assert playback.emitted_chunks == 1
