"""The prompt engine assembles bounded, deterministic prompts."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from jarvis.core.errors import ValidationFailed
from jarvis.creative.models import PromptSpec, parse_model
from jarvis.creative.prompts import (
    MAX_PROMPT_CHARS,
    MIN_PROMPT_CHARS,
    build_cinematic_prompt,
    build_photorealistic_prompt,
    build_prompt,
    build_video_prompt,
)


def spec(**overrides) -> PromptSpec:
    payload = {
        'subject': 'a field engineer holding a measuring tablet',
        'action': 'walks towards the workbench',
        'environment': 'a bright workshop with high windows',
    }
    payload.update(overrides)
    return PromptSpec(**payload)


def test_cinematic_prompt_names_the_cinematic_tokens():
    prompt = build_cinematic_prompt(spec())
    assert 'cinematic film still' in prompt.text
    assert 'motivated lighting' in prompt.text
    assert prompt.text.startswith('Subject: a field engineer')


def test_photorealistic_prompt_names_its_own_family():
    prompt = build_photorealistic_prompt(spec())
    assert 'photorealistic photograph' in prompt.text
    assert 'natural skin texture' in prompt.text
    assert 'cinematic film still' not in prompt.text


def test_the_prompt_is_deterministic():
    first = build_prompt(spec())
    second = build_prompt(spec())
    assert first.text == second.text
    assert first.spec_digest == second.spec_digest


def test_the_prompt_stays_inside_the_default_bound():
    prompt = build_prompt(spec())
    assert prompt.char_count == len(prompt.text)
    assert prompt.char_count <= MAX_PROMPT_CHARS
    assert prompt.truncated is False


def test_the_prompt_records_every_segment_it_used():
    prompt = build_prompt(spec())
    assert prompt.tokens
    assert all(prompt.text.count(token) == 1 for token in prompt.tokens)


def test_optional_segments_are_dropped_before_the_bound_is_breached():
    core_length = len(build_prompt(spec(), max_chars=MAX_PROMPT_CHARS).text)
    prompt = build_prompt(spec(quality_tags=('ultra detailed',)), max_chars=core_length + 10)
    assert prompt.char_count <= core_length + 10
    assert 'Quality:' not in prompt.text
    assert prompt.truncated is False


def test_a_long_prompt_is_cut_at_a_word_boundary():
    prompt = build_prompt(spec(subject='bronze ' * 40), max_chars=200)
    assert prompt.truncated is True
    assert prompt.char_count <= 200
    assert prompt.text.endswith('bronze')


def test_the_video_prompt_states_the_motion_and_the_continuity():
    prompt = build_video_prompt(spec())
    assert 'Motion:' in prompt.text
    assert 'consistent across every frame' in prompt.text


def test_a_bound_below_the_minimum_is_refused():
    with pytest.raises(ValidationFailed):
        build_prompt(spec(), max_chars=MIN_PROMPT_CHARS - 1)


def test_an_unknown_style_is_refused():
    with pytest.raises(ValidationError):
        PromptSpec(subject='a subject', style='baroque')


def test_an_untrusted_payload_is_refused_with_the_jarvis_error():
    with pytest.raises(ValidationFailed):
        parse_model(PromptSpec, {'subject': 'a subject', 'style': 'baroque'})


def test_recovery_a_larger_bound_restores_the_whole_prompt():
    refused = build_prompt(spec(subject='bronze ' * 40), max_chars=200)
    assert refused.truncated is True
    recovered = build_prompt(spec(subject='bronze ' * 40), max_chars=MAX_PROMPT_CHARS)
    assert recovered.truncated is False
    assert len(recovered.text) > len(refused.text)


def test_the_video_prompt_falls_back_when_the_motion_would_not_fit():
    prompt = build_video_prompt(spec(subject='bronze ' * 40), max_chars=200)
    assert 'Motion:' not in prompt.text
    assert prompt.truncated is True
