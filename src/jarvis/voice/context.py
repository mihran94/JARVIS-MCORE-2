"""Bounded conversation context.

The context handed to a backend is capped in characters and redacted. Redaction happens
before the cap is applied, so a secret never influences the cap decision either, and
the oldest entries are dropped first so the newest context survives.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from ..core.clock import now
from ..core.errors import ValidationFailed
from ..core.redaction import redact_text
from .models import ContextEntry, ContextRole, ConversationContext

#: Default ceiling for the assembled context.
DEFAULT_MAX_CHARS = 4000


def assemble_context(
    entries: Sequence[ContextEntry],
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    system_prompt: str | None = None,
    clock: Callable[[], float] = now,
) -> ConversationContext:
    """Assemble a redacted, character-capped conversation context.

    The result never exceeds `max_chars` characters. The system prompt is kept and
    is never dropped; the oldest entries are dropped first, and the newest entry is
    truncated when even it does not fit.

    Raises :class:`jarvis.core.errors.ValidationFailed` for a non-positive ceiling.
    """
    if max_chars <= 0:
        raise ValidationFailed('The context ceiling must be a positive number of characters')

    redacted = False
    budget = max_chars

    prompt_entry: ContextEntry | None = None
    if system_prompt and system_prompt.strip():
        safe = redact_text(system_prompt)
        redacted = redacted or safe != system_prompt
        if len(safe) > budget:
            safe = safe[:budget]
        prompt_entry = ContextEntry(
            role=ContextRole.SYSTEM,
            text=safe,
            at=clock(),
        )
        budget -= len(safe)

    prepared: list[ContextEntry] = []
    for entry in entries:
        safe = redact_text(entry.text)
        redacted = redacted or safe != entry.text
        prepared.append(entry.model_copy(update={'text': safe}))

    kept: list[ContextEntry] = []
    dropped = 0
    truncated = False
    for entry in reversed(prepared):
        cost = len(entry.text)
        if cost <= budget:
            kept.append(entry)
            budget -= cost
            continue
        if not kept and budget > 0:
            trimmed = entry.text[:budget]
            kept.append(entry.model_copy(update={'text': trimmed}))
            budget -= len(trimmed)
            truncated = True
            continue
        dropped += 1
        truncated = True

    kept.reverse()
    if prompt_entry is not None:
        kept.insert(0, prompt_entry)

    used = sum(len(entry.text) for entry in kept)
    if prompt_entry is not None and len(prompt_entry.text) < len(system_prompt or ''):
        truncated = True

    return ConversationContext(
        entries=tuple(kept),
        max_chars=max_chars,
        used_chars=used,
        truncated=truncated,
        dropped_entries=dropped,
        redacted=redacted,
    )


def context_text(context: ConversationContext) -> str:
    """Render the context as plain text, one entry per line."""
    return '\n'.join(f'{entry.role.value}: {entry.text}' for entry in context.entries)
