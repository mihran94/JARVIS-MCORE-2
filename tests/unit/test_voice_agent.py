"""The voice agent: the wake gate, the task, and the spoken answer.

The service below is the real one, so the test proves the path the owner uses
and not a stub of it.
"""

from __future__ import annotations

from jarvis.voice.agent import (
    STATUS_ANSWERED,
    STATUS_IGNORED,
    FixtureSpeaker,
    VoiceAgent,
)
from jarvis.voice.models import AudioChunk, ChunkKind
from jarvis.voice.service import VoiceService


def _service() -> VoiceService:
    return VoiceService.create()


def _spoken(text: str, *, kind: ChunkKind = ChunkKind.TRANSCRIPT) -> AudioChunk:
    return AudioChunk(
        chunk_id='chn_1', seq=0, kind=kind, timestamp=1000.0, text=text
    )


def _answer_audio() -> AudioChunk:
    return AudioChunk(
        chunk_id='chn_out', seq=1, kind=ChunkKind.AUDIO_OUT, timestamp=1000.0,
        payload=b'\x01\x02', sample_rate=24000,
    )


def test_a_turn_without_the_wake_word_is_not_acted_on():
    service = _service()
    ran: list[str] = []
    agent = VoiceAgent(
        service=service,
        runner=lambda goal: ran.append(goal),
        speaker=FixtureSpeaker([_answer_audio()]),
    )

    turn = agent.handle([_spoken('check my pc status')])

    assert turn.status == STATUS_IGNORED
    assert turn.wake_triggered is False
    assert ran == []
    assert turn.spoken == ()
    assert 'wake word' in turn.reason


def test_a_turn_with_the_wake_word_runs_the_task_and_speaks_the_answer():
    service = _service()
    ran: list[str] = []
    agent = VoiceAgent(
        service=service,
        runner=lambda goal: ran.append(goal) or {
            'task': {'task_id': 'tsk_1', 'status': 'SUCCEEDED'}
        },
        speaker=FixtureSpeaker([_answer_audio()]),
    )

    turn = agent.handle([_spoken('check my pc status')], wake_triggered=True)

    assert turn.status == STATUS_ANSWERED
    assert ran == ['check my pc status']
    assert turn.task_id == 'tsk_1'
    assert turn.spoke is True
    assert len(turn.spoken) == 1
    assert turn.answer.startswith('Done.')
    assert turn.wake_triggered is True


def test_the_agent_speaks_what_happened_and_not_what_it_hoped():
    service = _service()
    agent = VoiceAgent(
        service=service,
        runner=lambda goal: {'task': {'task_id': 'tsk_2', 'status': 'BLOCKED'}},
        speaker=FixtureSpeaker([_answer_audio()]),
    )

    turn = agent.handle([_spoken('do the thing')], wake_triggered=True)

    assert 'could not finish' in turn.answer
    assert 'Done.' not in turn.answer


def test_an_uncertain_task_is_not_reported_as_done():
    service = _service()
    agent = VoiceAgent(
        service=service,
        runner=lambda goal: {'task': {'task_id': 'tsk_3', 'status': 'NEEDS_RECONCILIATION'}},
        speaker=FixtureSpeaker([_answer_audio()]),
    )

    turn = agent.handle([_spoken('do the thing')], wake_triggered=True)

    assert 'not saying it is done' in turn.answer


def test_the_answer_is_bounded():
    service = _service()
    agent = VoiceAgent(
        service=service,
        runner=lambda goal: {'task': {'task_id': 'tsk_4', 'status': 'SUCCEEDED'}},
        speaker=FixtureSpeaker(),
        max_answer_chars=40,
    )

    turn = agent.handle([_spoken('do the thing')], wake_triggered=True)

    assert len(turn.answer) <= 40


def test_the_reply_language_follows_the_policy():
    service = _service()
    agent = VoiceAgent(
        service=service,
        runner=lambda goal: {'task': {'task_id': 'tsk_5', 'status': 'SUCCEEDED'}},
        speaker=FixtureSpeaker(),
    )

    turn = agent.handle([_spoken('கணினி நிலை என்ன')], wake_triggered=True)

    assert turn.reply_language == 'ta'
    assert turn.answer == 'வேலை முடிந்தது.'


def test_an_empty_turn_is_ignored_even_when_it_woke():
    service = _service()
    agent = VoiceAgent(service=service, runner=lambda goal: {'task': {}})

    turn = agent.handle([], wake_triggered=True)

    assert turn.status == STATUS_IGNORED
    assert turn.goal == ''


def test_the_offline_speaker_never_claims_to_be_live():
    speaker = FixtureSpeaker([_answer_audio()])
    assert speaker.is_live is False
    assert len(speaker.speak('anything')) == 1
