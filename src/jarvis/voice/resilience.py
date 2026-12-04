"""Bounded retries, timeouts, reconnects and recorded fallbacks.

A provider call is retried a bounded number of times with a bounded backoff. When the
primary provider is exhausted the caller may hand over a fallback provider, and that
handover is always recorded with a reason. When the retry budget *and* the fallback
budget are both spent the run stops hard: the outcome is recorded and
:class:`jarvis.core.errors.Refused` is raised, so nothing keeps retrying in the
background.

The operation receives the number of seconds left before its deadline. It is the
operation's job to honour that budget, which keeps the whole mechanism testable
without any wall-clock waiting.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import monotonic
from ..core.errors import DeadlineExceeded, Refused, ValidationFailed
from .models import FallbackRecord, ResilienceOutcome, deterministic_ids
from .selection import DecisionRecorder


class RetryPolicy(BaseModel):
    """How hard a provider call is retried."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    #: Attempts against one provider before it is considered exhausted.
    max_attempts: int = Field(default=3, ge=1, le=10)
    #: The first backoff delay.
    backoff_base_seconds: float = Field(default=0.25, ge=0.0, le=60.0)
    #: The backoff growth factor.
    backoff_factor: float = Field(default=2.0, ge=1.0, le=10.0)
    #: The longest backoff delay.
    max_backoff_seconds: float = Field(default=5.0, ge=0.0, le=300.0)
    #: The deadline for one attempt.
    timeout_seconds: float = Field(default=10.0, gt=0.0, le=600.0)
    #: How many providers may be tried in turn.
    max_fallbacks: int = Field(default=1, ge=0, le=5)


class VoiceResilience:
    """Runs a provider call with bounded retries and recorded fallbacks."""

    def __init__(
        self,
        *,
        policy: RetryPolicy | None = None,
        clock: Callable[[], float] = monotonic,
        sleep: Callable[[float], None] = time.sleep,
        recorder: DecisionRecorder | None = None,
        id_factory: Callable[[], str] | None = None,
    ):
        self.policy = policy or RetryPolicy()
        self._clock = clock
        self._sleep = sleep
        self._recorder = recorder
        self._ids = id_factory or deterministic_ids('fbk')
        self._records: list[ResilienceOutcome] = []

    def records(self) -> tuple[ResilienceOutcome, ...]:
        """Every outcome recorded so far, oldest first."""
        return tuple(self._records)

    def run(
        self,
        operation: Callable[[float], Any],
        *,
        provider_id: str,
        fallback_operation: Callable[[float], Any] | None = None,
        fallback_provider_id: str | None = None,
        fallback_reason: str | None = None,
    ) -> ResilienceOutcome:
        """Run `operation` against a provider, retrying within the budget.

        The operation is called with the number of seconds left before the attempt
        deadline. It signals a timeout by raising
        :class:`jarvis.core.errors.DeadlineExceeded`.

        When the primary provider is exhausted and a fallback operation is given, the
        fallback is tried and the handover is recorded with its reason. When the
        fallback is exhausted too the budget is spent: the outcome is recorded and
        :class:`jarvis.core.errors.Refused` is raised.
        """
        if not callable(operation):
            raise Refused('A provider operation must be callable')
        if fallback_provider_id is not None and fallback_operation is None:
            raise ValidationFailed('A fallback needs both a provider id and an operation')

        started = self._clock()
        fallbacks: list[FallbackRecord] = []
        current = provider_id
        current_operation = operation
        remaining_fallbacks = self.policy.max_fallbacks
        used_fallback = False

        while True:
            attempts = 0
            last_error: Exception | None = None
            deadline = self._clock() + self.policy.timeout_seconds

            while attempts < self.policy.max_attempts:
                attempts += 1
                remaining = deadline - self._clock()
                if remaining <= 0:
                    last_error = DeadlineExceeded(f'Attempt deadline for {current!r} passed')
                    break
                try:
                    result = current_operation(remaining)
                except DeadlineExceeded as exc:
                    last_error = exc
                except Exception as exc:  # noqa: BLE001 - a provider may raise anything
                    last_error = exc
                else:
                    outcome = ResilienceOutcome(
                        provider_id=current,
                        status='succeeded',
                        attempts=attempts,
                        elapsed_seconds=round(max(0.0, self._clock() - started), 6),
                        reason='the provider answered within the budget',
                        result=result,
                        fallbacks=tuple(fallbacks),
                    )
                    self._record(outcome)
                    return outcome
                self._sleep(self._backoff(attempts))

            if fallback_provider_id and fallback_operation and remaining_fallbacks > 0:
                reason = fallback_reason or f'{current!r} exhausted its retry budget'
                fallbacks.append(
                    FallbackRecord(
                        from_provider_id=current,
                        to_provider_id=fallback_provider_id,
                        reason=reason,
                        at=self._clock(),
                        automatic=True,
                    )
                )
                current = fallback_provider_id
                current_operation = fallback_operation
                remaining_fallbacks -= 1
                used_fallback = True
                continue

            hard_stop = used_fallback or (fallback_provider_id is not None and remaining_fallbacks <= 0)
            outcome = ResilienceOutcome(
                provider_id=current,
                status='exhausted' if hard_stop else 'failed',
                attempts=attempts,
                elapsed_seconds=round(max(0.0, self._clock() - started), 6),
                reason=_reason(last_error),
                fallbacks=tuple(fallbacks),
                hard_stop=hard_stop,
            )
            self._record(outcome)
            if hard_stop:
                raise Refused(
                    f'Voice provider budget exhausted for {current!r} after {attempts} attempt(s): '
                    f'{outcome.reason}'
                )
            return outcome

    def run_strict(
        self,
        operation: Callable[[float], Any],
        *,
        provider_id: str,
        fallback_operation: Callable[[float], Any] | None = None,
        fallback_provider_id: str | None = None,
        fallback_reason: str | None = None,
    ) -> ResilienceOutcome:
        """Like :meth:`run`, but any non-success is a refusal."""
        outcome = self.run(
            operation,
            provider_id=provider_id,
            fallback_operation=fallback_operation,
            fallback_provider_id=fallback_provider_id,
            fallback_reason=fallback_reason,
        )
        if outcome.status != 'succeeded':
            raise Refused(f'Voice provider {provider_id!r} failed: {outcome.reason}')
        return outcome

    # ------------------------------------------------------------------ internals
    def _backoff(self, attempt: int) -> float:
        delay = self.policy.backoff_base_seconds * (self.policy.backoff_factor ** max(0, attempt - 1))
        return min(self.policy.max_backoff_seconds, delay)

    def _record(self, outcome: ResilienceOutcome) -> None:
        self._records.append(outcome)
        if self._recorder is not None:
            self._recorder.append(
                event='voice.provider_call',
                actor='voice',
                reason=outcome.reason,
                metadata={
                    'provider_id': outcome.provider_id,
                    'status': outcome.status,
                    'attempts': outcome.attempts,
                    'fallbacks': [
                        {'from': item.from_provider_id, 'to': item.to_provider_id, 'reason': item.reason}
                        for item in outcome.fallbacks
                    ],
                },
            )


def _reason(error: Exception | None) -> str:
    if error is None:
        return 'the provider did not answer'
    return f'{type(error).__name__}: {error}'
