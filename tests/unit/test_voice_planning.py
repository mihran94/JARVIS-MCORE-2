"""Turning a transcript into a typed plan request."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused, ValidationFailed
from jarvis.voice.planning import (
    MAX_GOAL_CHARS,
    SUPPORTED_LOCALES,
    SUPPORTED_SOURCES,
    describe_plan,
    plan_from_transcript,
)


def test_the_wake_phrase_is_stripped_from_the_goal():
    request = plan_from_transcript('hey jarvis check my pc status')
    assert request.goal == 'check my pc status'
    assert request.source == 'voice'
    assert request.locale == 'en'
    assert request.locale_source == 'detected'


def test_the_wake_phrase_is_stripped_with_punctuation():
    request = plan_from_transcript('Jarvis, create a file named notes')
    assert request.goal == 'create a file named notes'


def test_the_fillers_are_stripped():
    request = plan_from_transcript('please can you check my pc status')
    assert request.goal == 'check my pc status'


def test_the_transcript_is_kept_next_to_the_goal():
    request = plan_from_transcript('hey jarvis check my pc status')
    assert request.transcript == 'hey jarvis check my pc status'
    assert request.utterance_id
    assert request.created_at > 0


def test_the_locale_follows_the_detected_language():
    request = plan_from_transcript('bonjour, cree un rapport systeme')
    assert request.locale == 'fr'


def test_a_tanglish_turn_keeps_its_own_locale():
    request = plan_from_transcript('vanakkam, epdi irukka?')
    assert request.locale == 'tanglish'


def test_an_unknown_locale_falls_back_to_the_first_allowed_one():
    request = plan_from_transcript('zzzz qqqq', language='de')
    assert request.locale == 'en'
    assert request.locale_source == 'default'


def test_a_transcript_without_a_goal_is_refused():
    with pytest.raises(Refused):
        plan_from_transcript('hey jarvis')


def test_an_empty_transcript_is_refused():
    with pytest.raises(ValidationFailed):
        plan_from_transcript('   ')


def test_a_transcript_that_is_not_a_string_is_refused():
    with pytest.raises(ValidationFailed):
        plan_from_transcript(None)


def test_control_characters_are_refused():
    with pytest.raises(ValidationFailed):
        plan_from_transcript('check my pc\x00status')


def test_an_oversized_transcript_is_refused():
    with pytest.raises(ValidationFailed):
        plan_from_transcript('a' * (MAX_GOAL_CHARS + 1))


def test_an_unsupported_source_is_refused():
    with pytest.raises(ValidationFailed):
        plan_from_transcript('check my pc status', source='telepathy')


def test_the_request_carries_no_execution_fields():
    request = plan_from_transcript('check my pc status')
    assert set(request.model_dump()) == {
        'goal',
        'locale',
        'source',
        'utterance_id',
        'transcript',
        'language',
        'confidence',
        'locale_source',
        'wake_triggered',
        'created_at',
    }


def test_the_defaults_match_the_task_layer():
    from jarvis.tasks.orchestrator import ALLOWED_LOCALES, ALLOWED_SOURCES

    assert tuple(SUPPORTED_LOCALES) == tuple(ALLOWED_LOCALES)
    assert 'voice' in tuple(ALLOWED_SOURCES)
    assert tuple(SUPPORTED_SOURCES) == ('voice',)


def test_the_plan_can_be_described_for_a_log():
    request = plan_from_transcript('hey jarvis check my pc status')
    described = describe_plan(request)
    assert described['goal_chars'] == len('check my pc status')
    assert described['locale'] == 'en'
    assert 'goal' not in described
