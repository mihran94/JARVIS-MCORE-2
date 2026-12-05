"""The natural conversation state machine, barge-in and interruption handling.

The session moves through `idle -> listening -> thinking -> speaking -> interrupted ->
listening`, or it ends. Every transition is checked against the legal table, so an
illegal move raises :class:`jarvis.core.errors.InvalidState` instead of producing an
impossible state.

Two budgets bound the session: the number of turns and the number of interruptions. An
interruption always cancels playback and is always recorded, with the reason and the
number of chunks that were dropped.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..core.clock import now
from ..core.errors import InvalidState, Refused
from .models import (
    AudioChunk,
    ConversationState,
    InterruptionRecord,
    TurnRecord,
    VoicePlanRequest,
    deterministic_ids,
)
from .selection import DecisionRecorder

#: The legal transitions.
TRANSITIONS: dict[ConversationState, frozenset[ConversationState]] = {
    ConversationState.IDLE: frozenset({ConversationState.LISTENING, ConversationState.ENDED}),
    ConversationState.LISTENING: frozenset({ConversationState.THINKING, ConversationState.ENDED}),
    ConversationState.THINKING: frozenset(
        {ConversationState.SPEAKING, ConversationState.LISTENING, ConversationState.ENDED}
    ),
    ConversationState.SPEAKING: frozenset(
        {ConversationState.INTERRUPTED, ConversationState.LISTENING, ConversationState.ENDED}
    ),
    ConversationState.INTERRUPTED: frozenset({ConversationState.LISTENING, ConversationState.ENDED}),
    ConversationState.ENDED: frozenset(),
}

#: The states a session can no longer leave.
TERMINAL: frozenset[ConversationState] = frozenset({ConversationState.ENDED})

#: Default number of turns a session may take.
DEFAULT_MAX_TURNS = 12

#: Default number of interruptions a session may take.
DEFAULT_MAX_INTERRUPTIONS = 3


def can_transition(current: ConversationState, target: ConversationState) -> bool:
    """True when the move is legal."""
    return target in TRANSITIONS.get(current, frozenset())


def assert_transition(current: ConversationState, target: ConversationState) -> None:
    """Raise :class:`jarvis.core.errors.InvalidState` for an illegal move."""
    if not can_transition(current, target):
        raise InvalidState(f'Illegal conversation transition {current.value} -> {target.value}')


class PlaybackController:
    """Tracks the audio output of a session and cancels it on barge-in.

    Once cancelled, every further output chunk is dropped instead of being emitted.
    """

    def __init__(self):
        self._playing = False
        self._cancelled = False
        self.emitted_chunks = 0
        self.dropped_chunks = 0
        self.cancel_reason: str | None = None

    @property
    def playing(self) -> bool:
        """True while output is being produced."""
        return self._playing

    @property
    def cancelled(self) -> bool:
        """True once playback was cancelled."""
        return self._cancelled

    def start(self) -> None:
        """Start producing output."""
        self._playing = True
        self._cancelled = False
        self.cancel_reason = None

    def push(self, chunk: AudioChunk) -> bool:
        """Emit one output chunk. Returns `False` when playback was cancelled."""
        if self._cancelled:
            self.dropped_chunks += 1
            return False
        self.emitted_chunks += 1
        return True

    def cancel(self, reason: str) -> int:
        """Cancel playback. Returns how many chunks were dropped."""
        self._cancelled = True
        self._playing = False
        self.cancel_reason = reason
        return self.dropped_chunks

    def stop(self) -> None:
        """Stop producing output without cancelling it."""
        self._playing = False


class ConversationSession:
    """One natural conversation.

    The session owns the state machine, the turn budget, the interruption budget and
    the playback controller. It never executes anything: it records a plan request for
    the caller to act on.
    """

    def __init__(
        self,
        *,
        session_id: str | None = None,
        max_turns: int = DEFAULT_MAX_TURNS,
        max_interruptions: int = DEFAULT_MAX_INTERRUPTIONS,
        clock: Callable[[], float] = now,
        id_factory: Callable[[], str] | None = None,
        recorder: DecisionRecorder | None = None,
    ):
        if max_turns < 1:
            raise Refused('A conversation needs at least one turn')
        if max_interruptions < 0:
            raise Refused('A conversation cannot have a negative interruption budget')
        self.session_id = session_id or 'ses_voice'
        self.max_turns = max_turns
        self.max_interruptions = max_interruptions
        self._clock = clock
        self._ids = id_factory or deterministic_ids('trn')
        self._interruption_ids = id_factory or deterministic_ids('int')
        self._recorder = recorder
        self._state = ConversationState.IDLE
        self._turns: list[TurnRecord] = []
        self._interruptions: list[InterruptionRecord] = []
        self._refused_interruptions: list[dict[str, Any]] = []
        self._open_turn: TurnRecord | None = None
        self.playback = PlaybackController()

    # -------------------------------------------------------------------- state
    @property
    def state(self) -> ConversationState:
        """The current state."""
        return self._state

    @property
    def turns(self) -> tuple[TurnRecord, ...]:
        """Every turn recorded so far."""
        return tuple(self._turns)

    @property
    def interruptions(self) -> tuple[InterruptionRecord, ...]:
        """Every interruption recorded so far."""
        return tuple(self._interruptions)

    @property
    def refused_interruptions(self) -> tuple[dict[str, Any], ...]:
        """The interruptions that were refused because the budget was spent."""
        return tuple(self._refused_interruptions)

    def _move(self, target: ConversationState) -> None:
        assert_transition(self._state, target)
        self._state = target

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> ConversationState:
        """Start listening. Legal only from `idle`."""
        self._move(ConversationState.LISTENING)
        return self._state

    def begin_turn(
        self,
        *,
        transcript: str = '',
        language: str | None = None,
        plan: VoicePlanRequest | None = None,
    ) -> TurnRecord:
        """Begin a turn: the transcript arrived and the session starts thinking.

        Raises :class:`jarvis.core.errors.Refused` when the turn budget is spent. The
        session is ended in that case, so the refusal is a hard stop.
        """
        if len(self._turns) >= self.max_turns:
            self._end_session('turn_budget_exhausted')
            raise Refused(f'Conversation turn budget of {self.max_turns} turn(s) is exhausted')
        self._move(ConversationState.THINKING)
        record = TurnRecord(
            turn_id=self._ids(),
            index=len(self._turns),
            started_at=self._clock(),
            transcript=transcript,
            language=language,
            from_state=ConversationState.LISTENING,
            to_state=ConversationState.THINKING,
            plan=plan,
        )
        self._turns.append(record)
        self._open_turn = record
        return record

    def speak(self) -> ConversationState:
        """Start speaking the reply."""
        self._move(ConversationState.SPEAKING)
        self.playback.start()
        return self._state

    def finish_turn(self) -> ConversationState:
        """Finish the reply and go back to listening."""
        self._move(ConversationState.LISTENING)
        self.playback.stop()
        if self._open_turn is not None:
            updated = self._open_turn.model_copy(
                update={'ended_at': self._clock(), 'to_state': ConversationState.LISTENING}
            )
            self._open_turn = updated
            for index, record in enumerate(self._turns):
                if record.turn_id == updated.turn_id:
                    self._turns[index] = updated
                    break
        return self._state

    def interrupt(self, *, reason: str, source: str = 'vad') -> InterruptionRecord:
        """Cancel playback because the owner spoke over the reply.

        Raises :class:`jarvis.core.errors.Refused` when the interruption budget is
        spent. The refusal is recorded, and playback keeps running: a session does not
        stop answering because the owner interrupted too often.
        """
        if not isinstance(reason, str) or not reason.strip():
            raise Refused('An interruption needs a reason')
        if len(self._interruptions) >= self.max_interruptions:
            self._refused_interruptions.append(
                {
                    'at': self._clock(),
                    'reason': reason.strip(),
                    'source': source,
                    'code': 'interruption_budget_exhausted',
                }
            )
            raise Refused(
                f'Conversation interruption budget of {self.max_interruptions} interruption(s) is exhausted'
            )
        self._move(ConversationState.INTERRUPTED)
        dropped = self.playback.cancel(reason.strip())
        record = InterruptionRecord(
            interruption_id=self._interruption_ids(),
            at=self._clock(),
            reason=reason.strip(),
            source=source,
            dropped_chunks=dropped,
            cancelled_playback=True,
        )
        self._interruptions.append(record)
        if self._recorder is not None:
            self._recorder.append(
                event='voice.interruption',
                actor='voice',
                reason=record.reason,
                metadata={
                    'session_id': self.session_id,
                    'interruption_id': record.interruption_id,
                    'source': record.source,
                    'dropped_chunks': record.dropped_chunks,
                    'interruptions': len(self._interruptions),
                },
            )
        return record

    def resume(self) -> ConversationState:
        """Resume listening after an interruption."""
        self._move(ConversationState.LISTENING)
        return self._state

    def end(self, *, reason: str = 'owner_ended') -> ConversationState:
        """End the session."""
        self._end_session(reason)
        return self._state

    def push_output(self, chunk: AudioChunk) -> bool:
        """Push one output chunk through the playback controller.

        Returns `False` when the chunk was dropped because playback was cancelled.
        """
        return self.playback.push(chunk)

    # ------------------------------------------------------------------ reports
    def records(self) -> dict[str, Any]:
        """A summary of the session for the HUD and the audit trail."""
        return {
            'session_id': self.session_id,
            'state': self._state.value,
            'turns': len(self._turns),
            'max_turns': self.max_turns,
            'interruptions': len(self._interruptions),
            'max_interruptions': self.max_interruptions,
            'refused_interruptions': len(self._refused_interruptions),
            'playback_cancelled': self.playback.cancelled,
            'dropped_chunks': self.playback.dropped_chunks,
        }

    # ------------------------------------------------------------------ internals
    def _end_session(self, reason: str) -> None:
        if self._state in TERMINAL:
            return
        self._state = ConversationState.ENDED
        self.playback.stop()
        if self._recorder is not None:
            self._recorder.append(
                event='voice.conversation_ended',
                actor='voice',
                reason=reason,
                metadata={'session_id': self.session_id, 'state': self._state.value},
            )
