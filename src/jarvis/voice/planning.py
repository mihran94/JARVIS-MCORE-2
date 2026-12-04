"""Voice-to-task planning.

The planner turns a transcript into a typed *plan request*: a goal, a locale and a
source. It never executes anything, and it does not import the task layer, so a spoken
instruction cannot reach a tool, the broker or the policy gateway from here. Handing
the returned request to the task layer is a separate, explicit step that the caller
performs.

The locale and source sets are declared here rather than imported, on purpose: a
planner that imported the orchestrator would drag its execution paths along with it.
The unit tests check that these defaults still match the task layer.
"""

from __future__ import annotations

import re

from ..core.clock import now
from ..core.errors import Refused, ValidationFailed
from ..core.ids import new_id
from .language import detect_language
from .models import MAX_TRANSCRIPT_CHARS, VoicePlanRequest

#: Locales the planner may name. Mirrors the task layer's allowed locales.
SUPPORTED_LOCALES: tuple[str, ...] = ('en', 'fr', 'ta', 'tanglish')

#: Sources the planner may name. A spoken turn is always sourced as `voice`.
SUPPORTED_SOURCES: tuple[str, ...] = ('voice',)

#: Longest goal the planner produces. Mirrors the task layer's goal ceiling.
MAX_GOAL_CHARS = 2000

#: The wake phrase that is stripped from the front of a transcript.
WAKE_PHRASE = 'hey jarvis'

#: Leading words that carry no intent and are stripped from the front of a goal.
_FILLERS: tuple[str, ...] = (
    'i would like you to',
    'i want you to',
    'could you please',
    'can you please',
    'would you please',
    'can you',
    'could you',
    'would you',
    'will you',
    'please',
    'jarvis',
    'okay',
    'hey',
    'now',
)

_WAKE_RE = re.compile(r'^(?:hey[\s]+jarvis|jarvis)\b[\s,:;!?-]*', re.IGNORECASE)
_FILLER_RE = re.compile(
    r'^(?:' + '|'.join(re.escape(filler) for filler in sorted(_FILLERS, key=len, reverse=True)) + r')\b[\s,:;!?-]*',
    re.IGNORECASE,
)


def plan_from_transcript(
    transcript: str,
    *,
    language: str | None = None,
    confidence: float = 1.0,
    utterance_id: str | None = None,
    created_at: float | None = None,
    wake_triggered: bool = False,
    allowed_locales: tuple[str, ...] = SUPPORTED_LOCALES,
    allowed_sources: tuple[str, ...] = SUPPORTED_SOURCES,
    source: str = 'voice',
) -> VoicePlanRequest:
    """Turn a spoken transcript into a plan request.

    The result is a request, not an execution: it names a goal, a locale and a source
    and nothing else.

    Raises :class:`jarvis.core.errors.ValidationFailed` for an empty, oversized or
    malformed transcript and for an unsupported locale or source, and
    :class:`jarvis.core.errors.Refused` when the transcript carries no goal at all.
    """
    if not isinstance(transcript, str):
        raise ValidationFailed('A transcript must be a string')
    if not transcript.strip():
        raise ValidationFailed('A transcript must not be empty')
    if len(transcript) > MAX_TRANSCRIPT_CHARS:
        raise ValidationFailed(f'A transcript must not exceed {MAX_TRANSCRIPT_CHARS} characters')
    if any(ord(char) < 32 and char not in '\t\n' for char in transcript):
        raise ValidationFailed('A transcript must not contain control characters')
    if source not in allowed_sources:
        raise ValidationFailed(f'Unsupported source {source!r}; allowed: {", ".join(allowed_sources)}')

    detected = language
    if detected is None:
        detected = detect_language(transcript).language

    goal = _goal_from_transcript(transcript)
    if not goal:
        raise Refused('The transcript carries no goal once the wake phrase and fillers are removed')

    if len(goal) > MAX_GOAL_CHARS:
        raise ValidationFailed(f'A goal must not exceed {MAX_GOAL_CHARS} characters')

    locale = detected if detected in allowed_locales else None
    locale_source = 'detected' if locale else 'default'
    if locale is None:
        locale = allowed_locales[0] if allowed_locales else 'en'

    return VoicePlanRequest(
        goal=goal,
        locale=locale,
        source=source,
        utterance_id=utterance_id or new_id('utr'),
        transcript=transcript.strip(),
        language=detected,
        confidence=confidence,
        locale_source=locale_source,
        wake_triggered=wake_triggered,
        created_at=now() if created_at is None else created_at,
    )


def _goal_from_transcript(transcript: str) -> str:
    """Strip the wake phrase and the fillers, then normalise what is left."""
    text = transcript.strip()
    match = _WAKE_RE.match(text)
    if match is not None:
        text = text[match.end() :]
    while True:
        filler = _FILLER_RE.match(text)
        if filler is None:
            break
        remainder = text[filler.end() :].strip()
        if not remainder:
            break
        text = remainder
    text = re.sub(r'\s+', ' ', text).strip()
    return text.strip(' .,;:!?-')


def describe_plan(request: VoicePlanRequest) -> dict[str, object]:
    """A short, log-safe description of a plan request."""
    return {
        'utterance_id': request.utterance_id,
        'goal_chars': len(request.goal),
        'locale': request.locale,
        'source': request.source,
        'language': request.language,
        'locale_source': request.locale_source,
        'confidence': request.confidence,
        'wake_triggered': request.wake_triggered,
    }
