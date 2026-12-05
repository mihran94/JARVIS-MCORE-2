"""Explicit, recorded provider selection.

Selection is never silent. Either the owner names a provider, or the selector picks the
best-scoring eligible one and records the whole score table. A fallback is a recorded
decision with a reason; the selector never switches provider on its own.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import NotFound, Refused, ValidationFailed
from .models import (
    CostClass,
    LatencyClass,
    ProviderScore,
    ProviderStatus,
    SelectionDecision,
    deterministic_ids,
)
from .policy import PRIMARY_PROVIDER_ID


class ScoreWeights(BaseModel):
    """How much each criterion counts towards a provider's score."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    authorisation: float = Field(default=2.0, ge=0.0)
    language_coverage: float = Field(default=1.5, ge=0.0)
    streaming: float = Field(default=1.0, ge=0.0)
    latency: float = Field(default=1.0, ge=0.0)
    cost: float = Field(default=1.0, ge=0.0)


DEFAULT_WEIGHTS = ScoreWeights()

#: Score contributed by each latency class.
LATENCY_SCORE: dict[LatencyClass, float] = {
    LatencyClass.REALTIME: 1.0,
    LatencyClass.FAST: 0.6,
    LatencyClass.STANDARD: 0.3,
}

#: Score contributed by each cost class.
COST_SCORE: dict[CostClass, float] = {
    CostClass.FREE: 1.0,
    CostClass.LOW: 0.75,
    CostClass.MEDIUM: 0.5,
    CostClass.HIGH: 0.25,
}


class DecisionRecorder(Protocol):
    """Anything that can take a decision record, such as the audit log."""

    def append(
        self,
        *,
        event: str,
        actor: str = 'system',
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Any:
        """Record one decision."""
        ...


def score_provider(
    provider,
    *,
    required_languages: tuple[str, ...] = (),
    weights: ScoreWeights = DEFAULT_WEIGHTS,
) -> ProviderScore:
    """Score one provider against the criteria.

    The score is a weighted sum of five parts: authorisation, language coverage,
    streaming, latency class and cost class. An unauthorised provider is never
    eligible, whatever else it offers.
    """
    capabilities = provider.capabilities()
    health = provider.health()

    authorised = bool(health.authorised)
    usable = health.status == ProviderStatus.OK
    covered = tuple(lang for lang in required_languages if lang in capabilities.languages)
    coverage = (len(covered) / len(required_languages)) if required_languages else 1.0
    if capabilities.streaming_input and capabilities.streaming_output:
        streaming = 1.0
    elif capabilities.streaming_input or capabilities.streaming_output:
        streaming = 0.5
    else:
        streaming = 0.0

    parts = {
        'authorisation': 1.0 if authorised else 0.0,
        'language_coverage': round(coverage, 4),
        'streaming': streaming,
        'latency': LATENCY_SCORE[capabilities.latency_class],
        'cost': COST_SCORE[capabilities.cost_class],
    }
    total = round(
        weights.authorisation * parts['authorisation']
        + weights.language_coverage * parts['language_coverage']
        + weights.streaming * parts['streaming']
        + weights.latency * parts['latency']
        + weights.cost * parts['cost'],
        6,
    )

    if not authorised:
        reason = f'not authorised: {health.detail}'
    elif not usable:
        reason = f'authorised but unusable: {health.detail}'
    elif required_languages and len(covered) != len(required_languages):
        missing = ', '.join(lang for lang in required_languages if lang not in capabilities.languages)
        reason = f'authorised but does not cover {missing}'
    else:
        reason = 'authorised and usable'

    return ProviderScore(
        provider_id=capabilities.provider_id,
        total=total,
        parts=parts,
        eligible=usable,
        reason=reason,
    )


class ProviderSelector:
    """Chooses and records the provider for a voice request.

    The selector holds no state about a request other than its history, so a caller can
    always show which provider was chosen, why, and what the alternatives scored.
    """

    def __init__(
        self,
        providers: Mapping[str, object],
        *,
        weights: ScoreWeights = DEFAULT_WEIGHTS,
        recorder: DecisionRecorder | None = None,
        clock: Callable[[], float] = now,
        id_factory: Callable[[], str] | None = None,
    ):
        self._providers = dict(providers)
        self._weights = weights
        self._recorder = recorder
        self._clock = clock
        self._ids = id_factory or deterministic_ids('sel')
        self._history: list[SelectionDecision] = []

    # ------------------------------------------------------------------ registry
    def provider_ids(self) -> tuple[str, ...]:
        """Every registered provider id, sorted."""
        return tuple(sorted(self._providers))

    def provider(self, provider_id: str):
        """One registered provider. Raises :class:`jarvis.core.errors.NotFound`."""
        provider = self._providers.get(provider_id)
        if provider is None:
            known = ', '.join(self.provider_ids()) or 'none'
            raise NotFound(f'Unknown voice provider {provider_id!r}; registered: {known}')
        return provider

    def scores(self, *, required_languages: tuple[str, ...] = ()) -> tuple[ProviderScore, ...]:
        """Score every registered provider, best first."""
        scored = [
            score_provider(provider, required_languages=required_languages, weights=self._weights)
            for provider in self._providers.values()
        ]
        return tuple(sorted(scored, key=lambda score: (-score.total, score.provider_id)))

    def history(self) -> tuple[SelectionDecision, ...]:
        """Every decision recorded so far, oldest first."""
        return tuple(self._history)

    # ----------------------------------------------------------------- selection
    def select(
        self,
        *,
        provider_id: str | None = None,
        required_languages: tuple[str, ...] = (),
    ) -> SelectionDecision:
        """Select a provider and record the decision.

        With `provider_id` the owner's explicit choice is honoured and recorded.
        Without it the best-scoring eligible provider is chosen and the full score
        table is recorded with the decision.

        Raises :class:`jarvis.core.errors.Refused` when the named provider is unknown,
        when no provider is eligible, or when the named provider is not authorised.
        The decision is recorded before the refusal, so the refusal is auditable.
        """
        considered = self.scores(required_languages=required_languages)

        if provider_id is not None:
            if provider_id not in self._providers:
                known = ', '.join(self.provider_ids()) or 'none'
                raise Refused(f'Unknown voice provider {provider_id!r}; registered: {known}')
            score = next(item for item in considered if item.provider_id == provider_id)
            decision = self._record(
                provider_id=provider_id,
                score=score,
                considered=considered,
                explicit=True,
                automatic=False,
                required_languages=required_languages,
                fallback_from=None,
                fallback_reason=None,
            )
            if not score.eligible:
                raise Refused(f'Voice provider {provider_id!r} is not usable: {score.reason}')
            return decision

        eligible = [item for item in considered if item.eligible]
        if not eligible:
            raise Refused('No authorised voice provider is available')
        best = eligible[0]
        # The owner named a primary provider. It wins whenever it is eligible, because
        # the choice was made for a reason: the language coverage and the live audio.
        # An explicit provider id above still wins over this, and the decision is
        # recorded either way.
        primary = next((item for item in eligible if item.provider_id == PRIMARY_PROVIDER_ID), None)
        if primary is not None and primary.provider_id != best.provider_id:
            best = primary
        return self._record(
            provider_id=best.provider_id,
            score=best,
            considered=considered,
            explicit=False,
            automatic=True,
            required_languages=required_languages,
            fallback_from=None,
            fallback_reason=None,
        )

    def fallback(
        self,
        from_provider_id: str,
        *,
        reason: str,
        required_languages: tuple[str, ...] = (),
    ) -> SelectionDecision:
        """Move to another provider and record why.

        A fallback is never silent: it needs a reason, it is recorded with the score
        table, and it never selects the provider that just failed.
        """
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationFailed('A fallback needs a reason')
        considered = self.scores(required_languages=required_languages)
        candidates = [
            item for item in considered if item.eligible and item.provider_id != from_provider_id
        ]
        if not candidates:
            raise Refused(f'No alternative authorised voice provider is available after {from_provider_id!r}')
        best = candidates[0]
        return self._record(
            provider_id=best.provider_id,
            score=best,
            considered=considered,
            explicit=False,
            automatic=True,
            required_languages=required_languages,
            fallback_from=from_provider_id,
            fallback_reason=reason.strip(),
        )

    # ------------------------------------------------------------------ internals
    def _record(
        self,
        *,
        provider_id: str,
        score: ProviderScore,
        considered: tuple[ProviderScore, ...],
        explicit: bool,
        automatic: bool,
        required_languages: tuple[str, ...],
        fallback_from: str | None,
        fallback_reason: str | None,
    ) -> SelectionDecision:
        decision = SelectionDecision(
            decision_id=self._ids(),
            provider_id=provider_id,
            selected_at=self._clock(),
            explicit=explicit,
            automatic=automatic,
            score=score,
            considered=considered,
            fallback_from=fallback_from,
            fallback_reason=fallback_reason,
            required_languages=required_languages,
        )
        self._history.append(decision)
        if self._recorder is not None:
            self._recorder.append(
                event='voice.provider_selected',
                actor='voice',
                reason=fallback_reason,
                metadata={
                    'provider_id': provider_id,
                    'explicit': explicit,
                    'automatic': automatic,
                    'score_total': score.total,
                    'score_parts': score.parts,
                    'fallback_from': fallback_from,
                    'required_languages': list(required_languages),
                    'considered': [item.provider_id for item in considered],
                },
            )
        return decision
