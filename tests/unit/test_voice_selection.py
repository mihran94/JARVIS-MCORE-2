"""Provider selection is explicit, scored and recorded."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused
from jarvis.voice.adapters import build_default_providers
from jarvis.voice.credentials import InMemoryCredentialStore
from jarvis.voice.selection import ProviderSelector, score_provider
from jarvis.voice.streaming import FixtureTransport, build_fixture_chunks


class Recorder:
    """Captures the decisions the selector records."""

    def __init__(self):
        self.events: list[dict] = []

    def append(self, *, event, actor='system', reason=None, metadata=None):
        self.events.append({'event': event, 'reason': reason, 'metadata': metadata or {}})
        return len(self.events)


def transport_factory():
    def factory(spec):
        return FixtureTransport(build_fixture_chunks()).open(spec)

    return factory


@pytest.fixture
def selector():
    return ProviderSelector(build_default_providers())


def test_an_unauthorised_provider_scores_zero_on_authorisation(selector):
    score = score_provider(selector.provider('gemini_live'))
    assert score.parts['authorisation'] == 0.0
    assert score.eligible is False
    assert 'not authorised' in score.reason


def test_the_score_covers_all_five_criteria(selector):
    score = score_provider(selector.provider('local'))
    assert set(score.parts) == {'authorisation', 'language_coverage', 'streaming', 'latency', 'cost'}
    assert score.total > 0


def test_language_coverage_is_proportional(selector):
    score = score_provider(selector.provider('groq'), required_languages=('en', 'fr', 'ta'))
    assert score.parts['language_coverage'] == pytest.approx(2 / 3, abs=1e-3)


def test_an_explicit_selection_is_recorded(selector):
    decision = selector.select(provider_id='local')
    assert decision.provider_id == 'local'
    assert decision.explicit is True
    assert decision.automatic is False
    assert len(selector.history()) == 1
    assert selector.history()[0].decision_id == decision.decision_id


def test_an_unknown_explicit_provider_is_refused(selector):
    with pytest.raises(Refused):
        selector.select(provider_id='does-not-exist')


def test_an_unauthorised_explicit_provider_is_refused_and_the_refusal_is_recorded(selector):
    with pytest.raises(Refused):
        selector.select(provider_id='gemini_live')
    history = selector.history()
    assert len(history) == 1
    assert history[0].provider_id == 'gemini_live'
    assert history[0].explicit is True


def test_an_automatic_selection_picks_the_best_eligible_provider(selector):
    decision = selector.select()
    assert decision.provider_id == 'local'
    assert decision.explicit is False
    assert decision.automatic is True
    assert decision.considered


def test_an_authorised_provider_with_a_transport_outscores_the_local_one():
    providers = build_default_providers(
        credentials=InMemoryCredentialStore({'gemini_live': 'secret'}),
        transports={'gemini_live': transport_factory()},
    )
    selector = ProviderSelector(providers)
    decision = selector.select()
    assert decision.provider_id == 'gemini_live'
    assert decision.score.parts['authorisation'] == 1.0


def test_a_fallback_is_recorded_with_its_reason(selector):
    with pytest.raises(Refused):
        selector.select(provider_id='gemini_live')
    decision = selector.fallback('gemini_live', reason='the provider timed out')
    assert decision.provider_id == 'local'
    assert decision.fallback_from == 'gemini_live'
    assert decision.fallback_reason == 'the provider timed out'
    assert decision.automatic is True
    assert len(selector.history()) == 2


def test_a_fallback_without_a_reason_is_refused(selector):
    from jarvis.core.errors import ValidationFailed

    with pytest.raises(ValidationFailed):
        selector.fallback('gemini_live', reason='   ')


def test_a_fallback_never_selects_the_provider_that_just_failed():
    providers = build_default_providers(
        credentials=InMemoryCredentialStore({'gemini_live': 'secret', 'groq': 'secret'}),
        transports={'gemini_live': transport_factory(), 'groq': transport_factory()},
    )
    selector = ProviderSelector(providers)
    decision = selector.fallback('gemini_live', reason='provider timed out')
    assert decision.provider_id != 'gemini_live'


def test_a_fallback_without_an_alternative_is_refused():
    selector = ProviderSelector({'local': build_default_providers()['local']})
    with pytest.raises(Refused):
        selector.fallback('local', reason='provider timed out')


def test_every_decision_is_handed_to_the_recorder():
    recorder = Recorder()
    selector = ProviderSelector(build_default_providers(), recorder=recorder)
    selector.select(provider_id='local')
    assert len(recorder.events) == 1
    assert recorder.events[0]['event'] == 'voice.provider_selected'
    assert recorder.events[0]['metadata']['provider_id'] == 'local'


def test_the_history_keeps_every_decision_in_order(selector):
    selector.select(provider_id='local')
    selector.select()
    assert [decision.provider_id for decision in selector.history()] == ['local', 'local']
