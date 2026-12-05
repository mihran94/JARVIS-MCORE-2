"""Provider adapters: one contract, five backends, and no network call."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused
from jarvis.voice.adapters import (
    GeminiLiveProvider,
    GroqProvider,
    LocalProvider,
    MiniMaxProvider,
    OpenAIRealtimeProvider,
    build_default_providers,
)
from jarvis.voice.base import make_session_spec
from jarvis.voice.credentials import (
    CREDENTIAL_ENV_VARS,
    EnvironmentCredentialStore,
    InMemoryCredentialStore,
)
from jarvis.voice.models import ProviderStatus
from jarvis.voice.streaming import FixtureTransport, build_fixture_chunks

REMOTE_IDS = ('gemini_live', 'openai', 'minimax', 'groq')


def transport_factory(chunks):
    def factory(spec):
        return FixtureTransport(chunks).open(spec)

    return factory


@pytest.fixture
def chunks():
    return build_fixture_chunks(text='hello jarvis')


@pytest.fixture
def transports(chunks):
    return {provider_id: transport_factory(chunks) for provider_id in (*REMOTE_IDS, 'local')}


def test_every_adapter_implements_the_same_contract():
    providers = build_default_providers()
    assert set(providers) == {'gemini_live', 'openai', 'minimax', 'groq', 'local'}
    for provider in providers.values():
        capabilities = provider.capabilities()
        assert capabilities.provider_id in providers
        assert capabilities.network is False
        health = provider.health()
        assert health.provider_id == capabilities.provider_id
        assert health.status in tuple(ProviderStatus)


def test_gemini_live_is_the_first_candidate_and_declares_realtime_audio():
    capabilities = GeminiLiveProvider().capabilities()
    assert capabilities.provider_id == 'gemini_live'
    assert capabilities.live_audio is True
    assert capabilities.streaming_input is True
    assert capabilities.streaming_output is True
    assert capabilities.latency_class.value == 'realtime'
    assert 'ta' in capabilities.languages
    assert 'tanglish' not in capabilities.languages


def test_remote_adapters_are_not_authorised_without_a_credential():
    for provider_id in REMOTE_IDS:
        provider = build_default_providers()[provider_id]
        health = provider.health()
        assert health.status is ProviderStatus.NOT_AUTHORISED
        assert health.authorised is False


def test_remote_adapter_refuses_to_open_a_session_without_a_credential(chunks):
    provider = GeminiLiveProvider()
    spec = make_session_spec('gemini_live', session_id='ses_1')
    with pytest.raises(Refused) as excinfo:
        provider.open_session(spec)
    assert 'not authorised' in str(excinfo.value)


def test_a_credential_alone_still_gives_no_transport():
    store = InMemoryCredentialStore({'gemini_live': 'secret-value'})
    provider = GeminiLiveProvider(credentials=store)
    health = provider.health()
    assert health.status is ProviderStatus.AUTHORISED_NO_TRANSPORT
    assert health.authorised is True
    spec = make_session_spec('gemini_live', session_id='ses_1')
    with pytest.raises(Refused):
        provider.open_session(spec)


def test_an_authorised_provider_with_a_transport_opens_and_closes_a_session(transports):
    store = InMemoryCredentialStore({'gemini_live': 'secret-value'})
    provider = GeminiLiveProvider(credentials=store, transport_factory=transports['gemini_live'])
    health = provider.health()
    assert health.status is ProviderStatus.OK
    assert health.authorised is True

    spec = make_session_spec('gemini_live', session_id='ses_1')
    session = provider.open_session(spec)
    received = list(session.receive())
    assert received
    provider.close_session('ses_1')
    assert session.closed is True


def test_the_local_adapter_needs_no_credential_and_is_usable():
    provider = LocalProvider(transport_factory=transport_factory(build_fixture_chunks()))
    health = provider.health()
    assert health.status is ProviderStatus.OK
    assert 'no network call' in health.detail
    session = provider.open_session(make_session_spec('local', session_id='ses_2'))
    assert list(session.receive())


def test_closing_an_unknown_session_is_safe():
    provider = LocalProvider(transport_factory=transport_factory(()))
    provider.close_session('ses_never_opened')
    provider.close_session('ses_never_opened')


def test_a_session_spec_for_another_provider_is_refused(transports):
    store = InMemoryCredentialStore({'openai': 'secret-value'})
    provider = OpenAIRealtimeProvider(credentials=store, transport_factory=transports['openai'])
    spec = make_session_spec('gemini_live', session_id='ses_3')
    with pytest.raises(Refused):
        provider.open_session(spec)


def test_the_credential_store_never_reveals_a_blank_credential():
    store = InMemoryCredentialStore()
    store.set('groq', 'value')
    assert store.has('groq') is True
    assert store.get('groq') == 'value'
    assert store.has('minimax') is False
    assert store.get('minimax') is None
    assert store.provider_ids() == ('groq',)


def test_the_credential_store_refuses_an_empty_value():
    from jarvis.core.errors import ValidationFailed

    store = InMemoryCredentialStore()
    with pytest.raises(ValidationFailed):
        store.set('groq', '   ')


def test_the_environment_store_reads_a_named_variable_only():
    env = {CREDENTIAL_ENV_VARS['gemini_live']: 'from-env'}
    store = EnvironmentCredentialStore(env)
    assert store.has('gemini_live') is True
    assert store.has('groq') is False
    assert store.has('unknown-provider') is False


def test_provider_ids_and_titles_are_distinct():
    providers = build_default_providers()
    ids = [provider.provider_id for provider in providers.values()]
    assert len(set(ids)) == len(ids)
    titles = [provider.capabilities().title for provider in providers.values()]
    assert len(set(titles)) == len(titles)


def test_groq_does_not_claim_live_audio_and_minimax_does_not_claim_echo_cancellation():
    assert GroqProvider().capabilities().live_audio is False
    assert MiniMaxProvider().capabilities().echo_cancellation is False
