"""API spending limits and usage monitoring."""

from __future__ import annotations

import pytest

from jarvis.core.errors import BudgetExceeded
from jarvis.voice.costs import CostGuard
from jarvis.voice.models import CostPolicy


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_the_default_ceiling_is_zero():
    guard = CostGuard()
    assert guard.policy('gemini_live').max_cost == 0.0


def test_a_spend_is_refused_by_default():
    guard = CostGuard()
    with pytest.raises(BudgetExceeded) as excinfo:
        guard.check('gemini_live', estimated_cost=0.01)
    assert 'gemini_live' in str(excinfo.value)


def test_a_free_call_is_allowed_by_default():
    guard = CostGuard()
    guard.check('gemini_live', estimated_cost=0.0)


def test_a_raised_ceiling_allows_spending_up_to_the_limit():
    guard = CostGuard(policies={'gemini_live': CostPolicy(provider_id='gemini_live', max_cost=1.0)})
    guard.check('gemini_live', estimated_cost=0.6)
    guard.record('gemini_live', cost=0.5)
    with pytest.raises(BudgetExceeded):
        guard.check('gemini_live', estimated_cost=0.6)


def test_the_usage_counters_accumulate():
    guard = CostGuard(
        policies={'gemini_live': CostPolicy(provider_id='gemini_live', max_cost=10.0)},
        clock=Clock(),
    )
    guard.record('gemini_live', cost=0.25, input_tokens=10, output_tokens=5, audio_seconds=2.5)
    guard.record('gemini_live', cost=0.25, input_tokens=1, output_tokens=1, audio_seconds=0.5)
    usage = guard.usage()['gemini_live']
    assert usage.requests == 2
    assert usage.cost == pytest.approx(0.5)
    assert usage.input_tokens == 11
    assert usage.output_tokens == 6
    assert usage.audio_seconds == pytest.approx(3.0)
    assert usage.last_used_at == 1000.0


def test_the_audio_ceiling_is_enforced():
    guard = CostGuard(
        policies={'gemini_live': CostPolicy(provider_id='gemini_live', max_cost=10.0, max_audio_seconds=5.0)}
    )
    guard.record('gemini_live', audio_seconds=4.0)
    with pytest.raises(BudgetExceeded):
        guard.check('gemini_live', estimated_cost=0.0, audio_seconds=2.0)


def test_the_minute_window_resets():
    clock = Clock()
    guard = CostGuard(
        policies={'gemini_live': CostPolicy(provider_id='gemini_live', max_cost=10.0, max_cost_per_minute=1.0)},
        clock=clock,
    )
    guard.record('gemini_live', cost=0.9)
    with pytest.raises(BudgetExceeded):
        guard.check('gemini_live', estimated_cost=0.2)
    clock.now += 61.0
    guard.check('gemini_live', estimated_cost=0.2)


def test_a_negative_estimate_is_refused():
    guard = CostGuard()
    with pytest.raises(BudgetExceeded):
        guard.check('gemini_live', estimated_cost=-1.0)


def test_the_report_shows_the_spend_against_the_ceiling():
    guard = CostGuard(policies={'gemini_live': CostPolicy(provider_id='gemini_live', max_cost=1.0)})
    guard.record('gemini_live', cost=0.25)
    report = guard.report()['gemini_live']
    assert report['cost'] == pytest.approx(0.25)
    assert report['ceiling'] == 1.0
    assert report['remaining'] == pytest.approx(0.75)
    assert report['exhausted'] is False


def test_an_exhausted_ceiling_is_reported():
    guard = CostGuard(policies={'gemini_live': CostPolicy(provider_id='gemini_live', max_cost=0.5)})
    guard.record('gemini_live', cost=0.5)
    assert guard.report()['gemini_live']['exhausted'] is True


def test_a_policy_can_be_replaced():
    guard = CostGuard()
    guard.set_policy(CostPolicy(provider_id='groq', max_cost=2.0))
    assert guard.policy('groq').max_cost == 2.0
    assert guard.policy('minimax').max_cost == 0.0
