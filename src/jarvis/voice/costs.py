"""API spending limits and usage monitoring.

Every provider has a cost ceiling. The default ceiling is `0.0`: nothing may be
spent until the owner raises it. A call that would push a provider past its ceiling is
refused *before* it happens, with :class:`jarvis.core.errors.BudgetExceeded`, and the
usage counters stay visible either way.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from ..core.clock import now
from ..core.errors import BudgetExceeded
from .models import CostPolicy, UsageCounter

#: Length of the rolling window used by the per-minute ceiling.
WINDOW_SECONDS = 60.0


class CostGuard:
    """Enforces the spend ceiling of every provider and counts the usage."""

    def __init__(
        self,
        *,
        policies: Mapping[str, CostPolicy] | None = None,
        clock: Callable[[], float] = now,
    ):
        self._clock = clock
        self._policies: dict[str, CostPolicy] = dict(policies or {})
        self._usage: dict[str, UsageCounter] = {}

    # ------------------------------------------------------------------ policies
    def policy(self, provider_id: str) -> CostPolicy:
        """The ceiling of one provider. Unknown providers get the default ceiling."""
        return self._policies.get(provider_id, CostPolicy(provider_id=provider_id))

    def set_policy(self, policy: CostPolicy) -> None:
        """Set or replace the ceiling of one provider."""
        self._policies[policy.provider_id] = policy

    def policies(self) -> tuple[CostPolicy, ...]:
        """Every explicit ceiling, sorted by provider id."""
        return tuple(sorted(self._policies.values(), key=lambda item: item.provider_id))

    # ------------------------------------------------------------------- checks
    def check(
        self,
        provider_id: str,
        *,
        estimated_cost: float = 0.0,
        audio_seconds: float = 0.0,
    ) -> None:
        """Refuse a call that would exceed a ceiling.

        Raises :class:`jarvis.core.errors.BudgetExceeded` before anything happens,
        naming the provider and the ceiling that was reached.
        """
        if estimated_cost < 0 or audio_seconds < 0:
            raise BudgetExceeded('An estimated cost and audio duration must not be negative')

        policy = self.policy(provider_id)
        usage = self._counter(provider_id)
        window = self._window_cost(usage)

        if usage.cost + estimated_cost > policy.max_cost:
            raise BudgetExceeded(
                f'Voice provider {provider_id!r} would spend {usage.cost + estimated_cost:.4f} '
                f'but its ceiling is {policy.max_cost:.4f}'
            )
        if policy.max_cost_per_minute is not None and window + estimated_cost > policy.max_cost_per_minute:
            raise BudgetExceeded(
                f'Voice provider {provider_id!r} would spend {window + estimated_cost:.4f} '
                f'in the current minute but its ceiling is {policy.max_cost_per_minute:.4f}'
            )
        if (
            policy.max_audio_seconds is not None
            and usage.audio_seconds + audio_seconds > policy.max_audio_seconds
        ):
            raise BudgetExceeded(
                f'Voice provider {provider_id!r} would use '
                f'{usage.audio_seconds + audio_seconds:.1f} audio seconds '
                f'but its ceiling is {policy.max_audio_seconds:.1f}'
            )

    def record(
        self,
        provider_id: str,
        *,
        cost: float = 0.0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        audio_seconds: float = 0.0,
    ) -> UsageCounter:
        """Count one completed call against the provider's usage."""
        if cost < 0 or audio_seconds < 0 or input_tokens < 0 or output_tokens < 0:
            raise BudgetExceeded('Usage counters must not be negative')
        counter = self._counter(provider_id)
        stamp = self._clock()
        window = self._window_cost(counter)

        counter.requests += 1
        counter.input_tokens += input_tokens
        counter.output_tokens += output_tokens
        counter.audio_seconds += audio_seconds
        counter.cost += cost
        counter.window_cost = round(window + cost, 6)
        counter.window_started_at = counter.window_started_at or stamp
        counter.last_used_at = stamp
        return counter

    # ------------------------------------------------------------------- reports
    def usage(self) -> dict[str, UsageCounter]:
        """Every usage counter, sorted by provider id."""
        return {key: self._counter(key) for key in sorted(self._usage)}

    def report(self) -> dict[str, dict[str, object]]:
        """The spend of every provider against its ceiling."""
        out: dict[str, dict[str, object]] = {}
        for provider_id in sorted(set(self._usage) | set(self._policies)):
            policy = self.policy(provider_id)
            counter = self._counter(provider_id)
            out[provider_id] = {
                'cost': counter.cost,
                'ceiling': policy.max_cost,
                'remaining': round(policy.max_cost - counter.cost, 6),
                'requests': counter.requests,
                'input_tokens': counter.input_tokens,
                'output_tokens': counter.output_tokens,
                'audio_seconds': counter.audio_seconds,
                'exhausted': counter.cost >= policy.max_cost,
            }
        return out

    # ------------------------------------------------------------------ internals
    def _counter(self, provider_id: str) -> UsageCounter:
        counter = self._usage.get(provider_id)
        if counter is None:
            counter = UsageCounter(provider_id=provider_id)
            self._usage[provider_id] = counter
        return counter

    def _window_cost(self, counter: UsageCounter) -> float:
        """The spend inside the current rolling minute."""
        if counter.window_started_at is None:
            return 0.0
        if self._clock() - counter.window_started_at >= WINDOW_SECONDS:
            counter.window_cost = 0.0
            counter.window_started_at = self._clock()
            return 0.0
        return counter.window_cost
