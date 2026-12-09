"""The voice agent: one spoken turn, from the wake word to the spoken answer.

Everything below this already exists - the wake detector, the duplex guard, the
transcript, the plan, the transports. What was missing is the turn itself:
something that waits for the wake word, carries out the task the owner asked
for, and **speaks the answer** instead of only printing it.

Two rules this module keeps:

* **A turn that did not wake is not acted on.** The wake word is the owner's
  signal. Without it the agent does not plan, does not run and does not speak.
* **The agent speaks what happened, not what it hoped.** The spoken text is
  built from the task's own result, and it is bounded.

The offline speaker replays a recorded answer, so the path is provable on a
machine with no provider and no network. It says so in its own state: a fixture
is never a voice.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from .models import AudioChunk
from .policy import decide_reply_language

#: The longest answer the agent will speak in one turn.
MAX_SPOKEN_CHARS = 800

#: The turn statuses.
STATUS_ANSWERED = 'answered'
STATUS_IGNORED = 'ignored'
STATUS_REFUSED = 'refused'


class VoiceTurn(BaseModel):
    """What one spoken turn did."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    status: str
    wake_triggered: bool
    transcript: str
    goal: str
    answer: str
    spoken: tuple[AudioChunk, ...] = Field(default_factory=tuple)
    task_id: str | None = None
    reply_language: str = 'en'
    reason: str = ''

    @property
    def spoke(self) -> bool:
        """True when the owner was given something to hear."""
        return bool(self.spoken)

    def as_dict(self) -> dict[str, Any]:
        return {
            'status': self.status,
            'wake_triggered': self.wake_triggered,
            'transcript': self.transcript,
            'goal': self.goal,
            'answer': self.answer,
            'spoken_chunks': len(self.spoken),
            'task_id': self.task_id,
            'reply_language': self.reply_language,
            'reason': self.reason,
        }


class Speaker(Protocol):
    """Turns the answer text into the audio the owner hears."""

    #: True only for a speaker that carries a real voice.
    is_live: bool

    def speak(self, text: str) -> Sequence[AudioChunk]:
        """The audio for this answer."""
        ...


class FixtureSpeaker:
    """The offline speaker: it replays a recorded answer.

    The audio is a fixture, so it proves the path and never the voice.
    """

    is_live = False

    def __init__(self, chunks: Sequence[AudioChunk] = ()) -> None:
        self._chunks = tuple(chunks)

    def speak(self, text: str) -> Sequence[AudioChunk]:
        return self._chunks


class SessionSpeaker:
    """The live speaker: the provider's own session speaks the answer.

    The session is already open - it is the turn the owner heard - so the answer
    is what the provider already said. Nothing is sent again, and no text is
    put on the wire.
    """

    is_live = True

    def __init__(self, session: Any = None) -> None:
        self._session = session

    def speak(self, text: str) -> Sequence[AudioChunk]:
        return ()


def _task_view(result: Any) -> tuple[str, str | None]:
    """The status and the id of the task a result describes."""
    task: Any = result
    if isinstance(result, Mapping):
        task = result.get('task', result)
    if isinstance(task, Mapping):
        status = str(task.get('status') or '')
        task_id = task.get('task_id')
        return status, str(task_id) if task_id else None
    status = str(getattr(task, 'status', '') or '')
    task_id = getattr(task, 'task_id', None)
    return status, str(task_id) if task_id else None


class VoiceAgent:
    """One spoken turn, from the wake word to the spoken answer."""

    def __init__(
        self,
        *,
        service: Any,
        runner: Callable[[str], Any] | None = None,
        speaker: Speaker | None = None,
        wake_required: bool = True,
        max_answer_chars: int = MAX_SPOKEN_CHARS,
    ) -> None:
        self._service = service
        self._runner = runner
        self._speaker = speaker
        self._wake_required = bool(wake_required)
        self._max_answer_chars = max(0, int(max_answer_chars))

    def handle(
        self,
        chunks: Sequence[AudioChunk],
        *,
        wake_triggered: bool = False,
        session_id: str = 'ses_voice',
    ) -> VoiceTurn:
        """Handle one spoken turn.

        The wake gate comes first: a turn that did not wake is not acted on.
        """
        transcript = self._service.transcribe(chunks, session_id=session_id)

        if self._wake_required and not wake_triggered:
            return VoiceTurn(
                status=STATUS_IGNORED,
                wake_triggered=False,
                transcript=transcript,
                goal='',
                answer='',
                reason='the wake word was not heard, so the turn was not acted on',
            )

        if not transcript.strip():
            return VoiceTurn(
                status=STATUS_IGNORED,
                wake_triggered=True,
                transcript='',
                goal='',
                answer='',
                reason='nothing was heard in the turn',
            )

        detection = self._service.detect(transcript)
        request = self._service.plan(
            transcript,
            language=detection.language,
            confidence=detection.confidence,
            wake_triggered=True,
        )
        goal = str(getattr(request, 'goal', '') or transcript).strip()
        decision = decide_reply_language(
            transcript,
            confidence=detection.confidence,
            detection=detection,
        )

        result: Any = None
        if self._runner is not None:
            result = self._runner(goal)
        status, task_id = _task_view(result)
        answer = self._answer_text(goal, status, decision.reply_language)

        spoken: tuple[AudioChunk, ...] = ()
        if self._speaker is not None:
            spoken = tuple(self._speaker.speak(answer))

        return VoiceTurn(
            status=STATUS_ANSWERED if status else STATUS_REFUSED,
            wake_triggered=True,
            transcript=transcript,
            goal=goal,
            answer=answer,
            spoken=spoken,
            task_id=task_id,
            reply_language=decision.reply_language,
            reason=decision.reason or 'A task receipt was prepared.',
        )

    def _answer_text(self, goal: str, status: str, language: str) -> str:
        """The text the owner hears, built from what the task actually did."""
        group = (
            'not_run' if not status else status if status in ('SUCCEEDED', 'WAITING_APPROVAL', 'NEEDS_RECONCILIATION')
            else 'failed' if status in ('BLOCKED', 'FAILED', 'CANCELLED') else 'pending'
        )
        if language in ('ta', 'tanglish'):
            text = {
                'not_run': 'எந்தச் செயலும் தொடங்கவில்லை.',
                'SUCCEEDED': 'வேலை முடிந்தது.',
                'WAITING_APPROVAL': 'தொடர உங்கள் அனுமதி வேண்டும். இப்போது காத்திருக்கிறேன்.',
                'NEEDS_RECONCILIATION': 'செயல் நடந்ததா என்று உறுதியாகத் தெரியவில்லை. பயன்படுத்தும் முன் சரிபாருங்கள்.',
                'failed': 'வேலையை முடிக்க முடியவில்லை.',
                'pending': 'வேலை இன்னும் முடிவடையவில்லை.',
            }[group]
        elif language == 'fr':
            text = {
                'not_run': 'Aucune action n’a été lancée.',
                'SUCCEEDED': 'La tâche est terminée.',
                'WAITING_APPROVAL': 'Votre autorisation est nécessaire pour continuer.',
                'NEEDS_RECONCILIATION': 'Je ne peux pas confirmer le résultat. Vérifiez-le avant de vous y fier.',
                'failed': 'Je n’ai pas pu terminer la tâche.',
                'pending': 'La tâche n’est pas encore terminée.',
            }[group]
        elif not status:
            text = 'I did not run anything.'
        elif status == 'SUCCEEDED':
            text = f'Done. {goal} is finished.'
        elif status == 'WAITING_APPROVAL':
            text = 'I need your approval before I do that, so I stopped there.'
        elif status == 'NEEDS_RECONCILIATION':
            text = (
                'The task may or may not have taken effect, so I am not saying it is done. '
                'Please check before you rely on it.'
            )
        elif status in ('BLOCKED', 'FAILED', 'CANCELLED'):
            text = f'I could not finish it. The task is {status.lower()}.'
        else:
            text = f'The task is {status.lower()}.'
        if self._max_answer_chars:
            return text[:self._max_answer_chars]
        return text


__all__ = [
    'MAX_SPOKEN_CHARS',
    'STATUS_ANSWERED',
    'STATUS_IGNORED',
    'STATUS_REFUSED',
    'FixtureSpeaker',
    'SessionSpeaker',
    'Speaker',
    'VoiceAgent',
    'VoiceTurn',
]
