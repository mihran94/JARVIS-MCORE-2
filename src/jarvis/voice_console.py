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

from typing import Any

from .core.clock import now
from .core.errors import ValidationFailed
from .voice.agent import FixtureSpeaker, VoiceAgent, VoiceTurn
from .voice.models import AudioChunk, ChunkKind

#: The phrases that wake the agent. The first is the one the acoustic detector
#: is configured with; the last is the Tamil spelling of the same signal.
#:
#: A Tamil word ends in a combining vowel sign, so a word boundary never matches
#: inside one. These phrases are matched as whole substrings of the folded text.
WAKE_PHRASES: tuple[str, ...] = (
    'hey jarvis',
    'ஹே ஜார்விஸ்',
)

#: How the wake gate is decided for one turn.
WAKE_MODES: tuple[str, ...] = ('auto', 'always', 'never')

#: The locales the task layer accepts.
TASK_LOCALES: tuple[str, ...] = ('en', 'fr', 'ta', 'tanglish')


def folded(text: str) -> str:
    """The text as the wake check reads it: folded and with single spaces."""
    return ' '.join(text.casefold().split())


def detect_wake(text: str, mode: str = 'auto') -> bool:
    """True when this turn carries the wake signal.

    In 'auto' the phrase is looked for in the text. 'always' and 'never' are the
    owner's explicit override, and they are how a test proves the gate holds.
    """
    if mode not in WAKE_MODES:
        raise ValidationFailed(f'Unknown wake mode {mode!r}; allowed: {", ".join(WAKE_MODES)}')
    if mode == 'always':
        return True
    if mode == 'never':
        return False
    haystack = folded(text)
    return any(phrase in haystack for phrase in WAKE_PHRASES)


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
                'error_detail': row.get('error_detail'),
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
    return {
        'status': turn.status,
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
        'actions': view.get('actions', []),
        'spoken_chunks': spoken,
        'speaker': 'live' if is_live else 'fixture',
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
    'TASK_LOCALES',
    'WAKE_MODES',
    'WAKE_PHRASES',
    'build_agent',
    'detect_wake',
    'folded',
    'run_goal',
    'task_view',
    'voice_doctor',
    'voice_turn',
]
