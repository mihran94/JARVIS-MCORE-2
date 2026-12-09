import urllib.request

import pytest

from jarvis.selfdev.models import Budget, PromptBundle
from jarvis.selfdev.providers import build_providers, provider_report


@pytest.mark.parametrize('provider_id,variable', [('openai', 'OPENAI_API_KEY'), ('minimax', 'MINIMAX_API_KEY')])
def test_zero_budget_cloud_coding_has_no_network(monkeypatch, provider_id, variable):
    monkeypatch.setenv(variable, 'synthetic-value')
    monkeypatch.setattr(urllib.request, 'urlopen', lambda *_a, **_kw: pytest.fail('unexpected request'))
    provider = build_providers(authorised=(provider_id,), http_models={provider_id: 'fixture-model'})[provider_id]
    bundle = PromptBundle(provider_id=provider_id, gap_id='test', system='test', user='test')

    result = provider.complete(bundle, budget=Budget(max_cost=0))

    assert result.error and 'no request was sent' in result.error
    assert not result.text


def test_groq_coding_is_distinct_from_voice_and_stays_unavailable(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'synthetic-value')
    monkeypatch.setattr(urllib.request, 'urlopen', lambda *_a, **_kw: pytest.fail('unexpected request'))
    providers = build_providers(authorised=('groq',), http_models={'groq': 'fixture-model'})
    groq = providers['groq']
    status = next(item for item in provider_report(providers) if item['provider_id'] == 'groq')

    assert groq.endpoint == 'https://api.groq.com/openai/v1/chat/completions'
    assert status['configured'] and not status['available']
    assert status['status'] == 'budget_not_verified'
    bundle = PromptBundle(provider_id='groq', gap_id='test', system='test', user='test')
    assert groq.complete(bundle, budget=Budget(max_cost=1)).error
