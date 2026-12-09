"""The voice console: the voice agent, reachable from a terminal, the API and the HUD.

The voice stack already knows how to wake, plan and answer. What it lacked was a
door: the owner could not ask for a spoken turn without writing Python.

This module is that door, and it keeps the rules of the rest of the system:

* **A typed turn is a typed turn.** The transcript comes from the keyboard and
  never from a microphone, and every report says so. The wake gate, the language
  detection, the planning, the task and the spoken answer are the real ones.
* **The speaker is a fixture unless a live session carries the answer.** A fixture
  never claims to be a voice, and no audio is written to disk.
* **A task goes through the ordinary path.** The turn submits the goal to the
  orchestrator, so the policy gateway, the approval service, the broker and the
  audit log all apply. A turn that needs an approval says so; it never approves
  on the owner's behalf.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from unicodedata import category

from .core.clock import now
from .core.errors import ValidationFailed
from .voice.agent import STATUS_IGNORED, FixtureSpeaker, VoiceAgent, VoiceTurn
from .voice.models import AudioChunk, ChunkKind

#: Supported typed/transcript wake phrases, independent of acoustic templates.
WAKE_PHRASES: tuple[str, ...] = (
    'hey jarvis',
    'hi jarvis',
    'ஹே ஜார்விஸ்',
)

#: How the wake gate is decided for one turn.
WAKE_MODES: tuple[str, ...] = ('auto', 'always', 'never')

#: The locales the task layer accepts.
TASK_LOCALES: tuple[str, ...] = ('en', 'fr', 'ta', 'tanglish')

#: What happened to a turn, in one word a script can trust.
#:
#: The agent's own status says what the *turn* did - it answered, it ignored the
#: turn or it refused. The outcome says what happened to the *task*, and a task
#: that the policy gateway blocked is not a success, however good the answer was.
OUTCOME_SUCCEEDED = 'succeeded'
OUTCOME_AWAITING_APPROVAL = 'awaiting_approval'
OUTCOME_UNCERTAIN = 'uncertain'
OUTCOME_BLOCKED = 'blocked'
OUTCOME_IN_PROGRESS = 'in_progress'
OUTCOME_IGNORED = 'ignored'
OUTCOME_REFUSED = 'refused'


def folded(text: str) -> str:
    """The text as the wake check reads it: folded and with single spaces."""
    return ' '.join(text.casefold().split())


def _token_character(char: str) -> bool:
    # Unicode marks can be part of a word (including the final Tamil sign),
    # even though Python's regex word boundary treats them as non-word chars.
    kind = category(char)
    return kind[0] in 'LMN' or kind == 'Pc'


def _has_wake_phrase(text: str, phrase: str) -> bool:
    start = text.find(phrase)
    while start != -1:
        end = start + len(phrase)
        if (start == 0 or not _token_character(text[start - 1])) and (
            end == len(text) or not _token_character(text[end])
        ):
            return True
        start = text.find(phrase, start + 1)
    return False


def detect_wake(text: str, mode: str = 'auto') -> bool:
    """True when this turn carries the wake signal.

    In 'auto' the phrase must use whole tokens. 'always' and 'never' are the
    owner's explicit override, and they are how a test proves the gate holds.
    """
    if mode not in WAKE_MODES:
        raise ValidationFailed(f'Unknown wake mode {mode!r}; allowed: {", ".join(WAKE_MODES)}')
    if mode == 'always':
        return True
    if mode == 'never':
        return False
    haystack = folded(text)
    return any(_has_wake_phrase(haystack, phrase) for phrase in WAKE_PHRASES)


def _transcript_chunks(text: str) -> tuple[AudioChunk, ...]:
    """The transcript of a typed turn, as one final transcript chunk."""
    return (
        AudioChunk(
            chunk_id='chk_typed',
            seq=0,
            kind=ChunkKind.TRANSCRIPT,
            timestamp=now(),
            text=text,
            final=True,
        ),
    )


def _action_error_code(row: Mapping[str, Any]) -> str | None:
    """The failure code of one action, when the action failed.

    The action row carries no error detail of its own; the failure code lives in
    the execution result, and an action that never ran has none at all.
    """
    result = row.get('result')
    if not isinstance(result, Mapping):
        return None
    code = result.get('error_code')
    return str(code) if code else None


def outcome_for(turn_status: str, task_status: str | None) -> str:
    """What happened to the turn, in one word a script can trust.

    The turn's own status answers one question - did the agent speak? The
    outcome answers the other - did the task do what was asked? A turn that was
    ignored, a task that waits for an approval and a task the policy gateway
    blocked are three different outcomes, and none of them is a success.
    """
    if turn_status == STATUS_IGNORED:
        return OUTCOME_IGNORED
    status = str(task_status or '')
    if not status:
        return OUTCOME_REFUSED
    if status == 'SUCCEEDED':
        return OUTCOME_SUCCEEDED
    if status == 'WAITING_APPROVAL':
        return OUTCOME_AWAITING_APPROVAL
    if status == 'NEEDS_RECONCILIATION':
        return OUTCOME_UNCERTAIN
    if status in ('RECEIVED', 'PLANNED', 'QUEUED', 'RUNNING', 'VERIFYING'):
        return OUTCOME_IN_PROGRESS
    return OUTCOME_BLOCKED


def task_view(task: Any) -> dict[str, Any]:
    """The part of a task the owner needs to act on.

    The action hashes are included because the approval is given on the exact
    hash, never on the intent.
    """
    if not isinstance(task, dict):
        return {}
    inner = task.get('task')
    record = inner if isinstance(inner, dict) else {}
    actions = task.get('actions')
    rows = actions if isinstance(actions, list) else []
    return {
        'task_id': record.get('task_id'),
        'status': record.get('status'),
        'error_code': record.get('error_code'),
        'error_detail': record.get('error_detail'),
        'actions': [
            {
                'action_id': row.get('action_id'),
                'tool_id': row.get('tool_id'),
                'risk': row.get('risk'),
                'status': row.get('status'),
                'action_hash': row.get('action_hash'),
                'error_code': _action_error_code(row),
            }
            for row in rows
            if isinstance(row, dict)
        ],
    }


def build_agent(app: Any, speaker: Any = None, locale: str = 'en') -> VoiceAgent:
    """The voice agent for this installation.

    The speaker is the fixture unless the caller supplies a live one, so a turn
    that was never carried by a provider can never be reported as spoken audio.
    The locale is the one the turn was heard in, so a Tamil turn is planned in
    Tamil and not translated on the way in.
    """
    def runner(goal: str) -> Any:
        return run_goal(app, goal, locale=locale)

    return VoiceAgent(
        service=app.voice,
        runner=runner,
        speaker=speaker if speaker is not None else FixtureSpeaker(),
    )


def run_goal(app: Any, goal: str, *, locale: str = 'en') -> Any:
    """Run one goal through the ordinary task path.

    The goal is submitted to the orchestrator, so the policy gateway, the
    approval service and the audit log all apply. A task whose actions are
    already allowed is run; a task that waits for an approval is left waiting,
    because the owner is the only one who may approve.
    """
    task = app.orchestrator.submit(goal=goal, locale=locale, source='voice')
    status = str((task.get('task') or {}).get('status') or '')
    if status == 'QUEUED':
        task = app.orchestrator.run(task['task']['task_id'])
    return task


def turn_report(
    turn: VoiceTurn,
    task: Any,
    *,
    wake_mode: str,
    transcript_source: str,
    speaker: Any = None,
) -> dict[str, Any]:
    """The record of one turn, for the terminal, the API and the HUD.

    The speaker is named from the speaker itself, never from what this module
    hopes it is: a fixture says 'fixture' and a live one says 'live'. A report
    that hard-coded the name would lie the moment a live speaker was wired in.
    """
    view = task_view(task)
    spoken = len(turn.spoken)
    is_live = bool(getattr(speaker, 'is_live', False))
    task_status = view.get('status')
    return {
        'status': turn.status,
        'outcome': outcome_for(turn.status, task_status),
        'wake_triggered': turn.wake_triggered,
        'wake_mode': wake_mode,
        'transcript': turn.transcript,
        'transcript_source': transcript_source,
        'goal': turn.goal,
        'answer': turn.answer,
        'reply_language': turn.reply_language,
        'task_id': turn.task_id,
        'task_status': view.get('status'),
        'task_error_code': view.get('error_code'),
        'task_error_detail': view.get('error_detail'),
        'actions': view.get('actions', []),
        'spoken_chunks': spoken,
        'speaker': ('live' if spoken else 'not_played') if is_live else 'fixture',
        'audio_written': False,
        'reason': turn.reason,
    }


def voice_turn(app: Any, text: str, *, wake: str = 'auto') -> dict[str, Any]:
    """Run one typed turn and report what happened.

    The transcript is the typed text, so this proves the wake gate, the language
    detection, the planning, the task and the spoken answer. It never proves a
    microphone, a transcription or an audio output.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValidationFailed('A turn needs some text')
    if wake not in WAKE_MODES:
        raise ValidationFailed(f'Unknown wake mode {wake!r}; allowed: {", ".join(WAKE_MODES)}')

    detection = app.voice.detect(text)
    locale = detection.language if detection.language in TASK_LOCALES else 'en'

    # The fixture is the only speaker the console owns. A live speaker is a
    # provider session that carried the answer, and the console never opens one.
    speaker = FixtureSpeaker()
    agent = build_agent(app, speaker=speaker, locale=locale)
    wake_triggered = detect_wake(text, wake)
    turn = agent.handle(
        _transcript_chunks(text),
        wake_triggered=wake_triggered,
        session_id='ses_voice_console',
    )
    task = None
    if turn.task_id:
        task = app.orchestrator.get_task(turn.task_id)
    return turn_report(turn, task, wake_mode=wake, transcript_source='typed', speaker=speaker)


def voice_doctor(app: Any) -> dict[str, Any]:
    """The honest voice readiness of this installation.

    Every row says what is present and what is missing. Nothing here calls a
    vendor: a check that can cost money is not a check.
    """
    providers = [row.as_dict() for row in app.provider_settings.all()]

    transports: dict[str, Any] = {}
    for provider_id, transport in (getattr(app, 'voice_transports', None) or {}).items():
        status = transport.status()
        transports[provider_id] = {
            'state': str(getattr(status.state, 'value', status.state)),
            'detail': status.detail,
            'authorised': status.authorised,
            'opened_sessions': status.opened_sessions,
            'live_sessions': status.live_sessions,
            'evidence': status.evidence,
        }

    devices = app.voice.devices.backend_status()
    capability = app.voice.capability_report()

    return {
        'providers': providers,
        'transports': transports,
        'devices': {
            'backend': devices.backend,
            'state': str(getattr(devices.state, 'value', devices.state)),
            'detail': devices.detail,
            'device_count': devices.device_count,
        },
        'wake': {
            'phrases': list(WAKE_PHRASES),
            'typed_turn': 'the typed turn looks for the phrase in the text',
            'acoustic_detector': 'not_configured',
            'acoustic_detail': (
                'the acoustic wake detector needs a recorded template of the wake phrase '
                'and a live capture device; neither is wired in this build'
            ),
        },
        'usage': app.voice.usage(),
        'capabilities': capability,
        'live_sessions': sum(row['live_sessions'] for row in transports.values()),
        'note': (
            'This report opens no socket and calls no vendor. A live session is counted '
            'only when a live connector carried it and the vendor confirmed it.'
        ),
    }


__all__ = [
    'OUTCOME_AWAITING_APPROVAL',
    'OUTCOME_BLOCKED',
    'OUTCOME_IGNORED',
    'OUTCOME_IN_PROGRESS',
    'OUTCOME_REFUSED',
    'OUTCOME_SUCCEEDED',
    'OUTCOME_UNCERTAIN',
    'TASK_LOCALES',
    'WAKE_MODES',
    'WAKE_PHRASES',
    'build_agent',
    'detect_wake',
    'folded',
    'outcome_for',
    'run_goal',
    'task_view',
    'voice_doctor',
    'voice_turn',
]
