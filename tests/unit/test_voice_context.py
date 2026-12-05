"""Bounded, redacted conversation context."""

from __future__ import annotations

import pytest

from jarvis.core.errors import ValidationFailed
from jarvis.voice.context import assemble_context, context_text
from jarvis.voice.models import ContextEntry, ContextRole


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


def entry(text: str, *, role: ContextRole = ContextRole.USER, index: int = 0) -> ContextEntry:
    return ContextEntry(role=role, text=text, at=float(index), language='en')


def test_the_context_keeps_everything_when_it_fits():
    entries = [entry('hello'), entry('how are you')]
    context = assemble_context(entries, max_chars=100)
    assert len(context.entries) == 2
    assert context.used_chars == len('hello') + len('how are you')
    assert context.truncated is False
    assert context.dropped_entries == 0


def test_the_ceiling_is_never_exceeded():
    entries = [entry('x' * 100, index=index) for index in range(10)]
    context = assemble_context(entries, max_chars=250)
    assert context.used_chars <= 250
    assert context.max_chars == 250


def test_the_oldest_entries_are_dropped_first():
    entries = [entry('one', index=0), entry('two', index=1), entry('three', index=2)]
    context = assemble_context(entries, max_chars=5)
    assert [item.text for item in context.entries] == ['three']
    assert context.dropped_entries == 2
    assert context.truncated is True


def test_the_newest_entry_is_truncated_when_it_does_not_fit():
    context = assemble_context([entry('abcdefghijklmnop')], max_chars=5)
    assert context.used_chars == 5
    assert context.entries[0].text == 'abcde'
    assert context.truncated is True


def test_a_secret_is_redacted():
    context = assemble_context([entry('my key is sk-abcdefghijklmnopqrstuvwx')])
    assert '[redacted]' in context.entries[0].text
    assert context.redacted is True


def test_a_bearer_token_is_redacted():
    context = assemble_context([entry('Authorization: bearer abcdefghijklmnopqrstuvwxyz')])
    assert 'abcdefghijklmnopqrstuvwxyz' not in context.entries[0].text
    assert context.redacted is True


def test_the_system_prompt_is_kept_first():
    context = assemble_context([entry('hello')], max_chars=40, system_prompt='You are Jarvis.')
    assert context.entries[0].role is ContextRole.SYSTEM
    assert context.entries[0].text == 'You are Jarvis.'
    assert context.entries[1].text == 'hello'


def test_a_ceiling_of_zero_is_refused():
    with pytest.raises(ValidationFailed):
        assemble_context([entry('hello')], max_chars=0)


def test_the_context_renders_as_text():
    context = assemble_context([entry('hello'), entry('hi', role=ContextRole.ASSISTANT)])
    text = context_text(context)
    assert 'user: hello' in text
    assert 'assistant: hi' in text


def test_the_assembly_is_deterministic():
    clock = Clock()
    entries = [entry('hello'), entry('world')]
    first = assemble_context(entries, max_chars=100, clock=clock)
    second = assemble_context(entries, max_chars=100, clock=Clock())
    assert [item.text for item in first.entries] == [item.text for item in second.entries]
