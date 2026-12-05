"""The honest voice capability report."""

from __future__ import annotations

from jarvis.voice.adapters import build_default_providers
from jarvis.voice.capability import capability_report
from jarvis.voice.credentials import InMemoryCredentialStore
from jarvis.voice.models import CapabilityState


def test_the_report_has_the_shape_the_hud_needs():
    report = capability_report()
    assert report['package'] == 'jarvis.voice'
    assert report['network'] is False
    assert 'generated_at' in report
    assert isinstance(report['providers'], list)
    assert isinstance(report['capabilities'], dict)
    assert isinstance(report['not_configured'], list)
    assert isinstance(report['notes'], list)


def test_every_capability_has_a_status_and_a_reason():
    report = capability_report()
    assert report['capabilities']
    for name, entry in report['capabilities'].items():
        assert entry['status'] in {status.value for status in CapabilityState}, name
        assert entry['detail'], name


def test_the_live_audio_capability_is_not_claimed():
    report = capability_report()
    assert report['capabilities']['live_audio']['status'] == CapabilityState.NOT_TESTED.value


def test_the_remote_providers_are_reported_as_not_authorised():
    report = capability_report()
    rows = {row['provider_id']: row for row in report['providers']}
    assert rows['gemini_live']['status'] == 'not_authorised'
    assert rows['gemini_live']['authorised'] is False
    assert rows['local']['status'] == 'ok'


def test_no_provider_is_reported_as_using_the_network():
    report = capability_report()
    assert all(row['network'] is False for row in report['providers'])


def test_a_credential_without_a_transport_is_reported_honestly():
    credentials = InMemoryCredentialStore({'gemini_live': 'secret'})
    report = capability_report(credentials=credentials)
    rows = {row['provider_id']: row for row in report['providers']}
    assert rows['gemini_live']['status'] == 'authorised_no_transport'
    assert rows['gemini_live']['authorised'] is True
    assert 'live_provider' not in report['not_configured']
    assert any('no transport' in note for note in report['notes'])


def test_without_a_credential_the_live_provider_is_not_configured():
    report = capability_report()
    assert 'live_provider' in report['not_configured']


def test_the_credentials_present_map_is_explicit():
    report = capability_report()
    assert set(report['credentials_present']) == {'gemini_live', 'openai', 'minimax', 'groq', 'local'}
    assert report['credentials_present']['gemini_live'] is False
    assert report['credentials_present']['local'] is False


def test_the_report_can_use_an_injected_registry():
    providers = build_default_providers()
    report = capability_report(providers=providers)
    assert len(report['providers']) == len(providers)


def test_the_report_is_deterministic():
    first = capability_report(clock=lambda: 1000.0)
    second = capability_report(clock=lambda: 1000.0)
    assert first['providers'] == second['providers']
    assert first['capabilities'] == second['capabilities']
