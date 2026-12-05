"""Bounded retries, timeouts and recorded fallbacks."""

from __future__ import annotations

import pytest

from jarvis.core.errors import DeadlineExceeded, Refused
from jarvis.voice.resilience import RetryPolicy, VoiceResilience


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class Sleeper:
    def __init__(self, clock: Clock):
        self.clock = clock
        self.delays: list[float] = []

    def __call__(self, delay: float) -> None:
        self.delays.append(delay)
        self.clock.now += delay


def resilience(clock: Clock, sleeper: Sleeper, **overrides) -> VoiceResilience:
    policy = RetryPolicy(
        max_attempts=3,
        backoff_base_seconds=0.5,
        backoff_factor=2.0,
        max_backoff_seconds=10.0,
        timeout_seconds=30.0,
        max_fallbacks=1,
    )
    return VoiceResilience(
        policy=policy.model_copy(update=overrides) if overrides else policy,
        clock=clock,
        sleep=sleeper,
    )


def test_the_first_attempt_is_used_when_it_works():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    outcome = runner.run(lambda remaining: 'ok', provider_id='local')
    assert outcome.status == 'succeeded'
    assert outcome.attempts == 1
    assert outcome.result == 'ok'
    assert sleeper.delays == []


def test_a_failing_call_is_retried():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    calls: list[float] = []

    def operation(remaining: float):
        calls.append(remaining)
        if len(calls) < 3:
            raise RuntimeError('boom')
        return 'ok'

    outcome = runner.run(operation, provider_id='local')
    assert outcome.status == 'succeeded'
    assert outcome.attempts == 3
    assert sleeper.delays == [0.5, 1.0]


def test_the_backoff_is_bounded():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper, max_attempts=4, max_backoff_seconds=1.0)
    with pytest.raises(Refused):
        runner.run(
            lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            provider_id='local',
            fallback_operation=lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            fallback_provider_id='groq',
        )
    assert max(sleeper.delays) <= 1.0


def test_a_timeout_is_retried_like_any_other_failure():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    calls: list[float] = []

    def operation(remaining: float):
        calls.append(remaining)
        if len(calls) < 2:
            raise DeadlineExceeded('the provider was too slow')
        return 'ok'

    outcome = runner.run(operation, provider_id='local')
    assert outcome.status == 'succeeded'
    assert outcome.attempts == 2


def test_the_operation_receives_the_remaining_budget():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper, timeout_seconds=5.0)
    seen: list[float] = []
    runner.run(lambda remaining: seen.append(remaining) or 'ok', provider_id='local')
    assert seen[0] == pytest.approx(5.0)


def test_a_failure_without_a_fallback_is_reported():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    outcome = runner.run(
        lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
        provider_id='local',
    )
    assert outcome.status == 'failed'
    assert outcome.hard_stop is False
    assert 'boom' in outcome.reason


def test_the_fallback_is_used_and_recorded():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    with pytest.raises(Refused):
        runner.run(
            lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            provider_id='gemini_live',
            fallback_operation=lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            fallback_provider_id='groq',
            fallback_reason='the provider timed out',
        )
    outcome = runner.records()[-1]
    assert outcome.status == 'exhausted'
    assert outcome.provider_id == 'groq'
    assert outcome.hard_stop is True
    assert outcome.fallbacks[0].from_provider_id == 'gemini_live'
    assert outcome.fallbacks[0].to_provider_id == 'groq'
    assert outcome.fallbacks[0].reason == 'the provider timed out'


def test_the_budget_exhaustion_is_a_hard_stop():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    with pytest.raises(Refused) as excinfo:
        runner.run(
            lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            provider_id='gemini_live',
            fallback_operation=lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            fallback_provider_id='groq',
            fallback_reason='the provider timed out',
        )
    assert 'budget exhausted' in str(excinfo.value)
    assert runner.records()[-1].status == 'exhausted'


def test_a_fallback_that_answers_wins():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    calls: list[str] = []

    def operation(remaining: float):
        calls.append('primary')
        raise RuntimeError('boom')

    def fallback(remaining: float):
        calls.append('fallback')
        return 'ok'

    outcome = runner.run_strict(
        operation,
        provider_id='gemini_live',
        fallback_operation=fallback,
        fallback_provider_id='groq',
        fallback_reason='the provider timed out',
    )
    assert outcome.status == 'succeeded'
    assert calls == ['primary', 'primary', 'primary', 'fallback']


def test_the_fallback_budget_is_bounded():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper, max_fallbacks=1)
    with pytest.raises(Refused):
        runner.run(
            lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            provider_id='gemini_live',
            fallback_operation=lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
            fallback_provider_id='groq',
        )
    assert len(runner.records()[-1].fallbacks) == 1


def test_a_fallback_without_an_operation_is_refused():
    from jarvis.core.errors import ValidationFailed

    clock = Clock()
    runner = resilience(clock, Sleeper(clock))
    with pytest.raises(ValidationFailed):
        runner.run(
            lambda remaining: 'ok',
            provider_id='gemini_live',
            fallback_provider_id='groq',
        )


def test_every_outcome_is_recorded():
    clock = Clock()
    sleeper = Sleeper(clock)
    runner = resilience(clock, sleeper)
    runner.run(lambda remaining: 'ok', provider_id='local')
    runner.run(
        lambda remaining: (_ for _ in ()).throw(RuntimeError('boom')),
        provider_id='local',
    )
    assert len(runner.records()) == 2


def test_an_operation_that_is_not_callable_is_refused():
    clock = Clock()
    runner = resilience(clock, Sleeper(clock))
    with pytest.raises(Refused):
        runner.run('not callable', provider_id='local')
