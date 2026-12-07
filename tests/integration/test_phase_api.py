"""The Phase 2 / 5 / 6 status endpoints: read-only, session-protected, honest.

Every endpoint here reports capability status. None of them performs an effect, none of
them may be reached without an owner session, and none of them may claim a live
integration that does not exist.
"""

from __future__ import annotations

import pytest

ENDPOINTS = (
    '/api/memory/capabilities',
    '/api/scheduler/capabilities',
    '/api/mcp/capabilities',
    '/api/integrations/capabilities',
    '/api/voice/capabilities',
    '/api/creative/status',
    '/api/youtube/status',
    '/api/phase6/hardware',
    '/api/phase6/offline',
    '/api/phase6/mobile',
    '/api/phase6/agents',
    '/api/phase6/office',
    '/api/phase6/markets',
    '/api/capabilities/extended',
)


@pytest.fixture
def client(api_client):
    """The authenticated TestClient. ``api_client`` yields ``(client, csrf_token)``."""
    return api_client[0]


@pytest.mark.parametrize('path', ENDPOINTS)
def test_every_status_endpoint_requires_a_session(api_factory, path: str) -> None:
    client, _csrf = api_factory(authenticated=False)
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()['error_code'] == 'unauthenticated'


@pytest.mark.parametrize('path', ENDPOINTS)
def test_every_status_endpoint_answers_with_json(client, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, dict)
    assert payload


def test_the_voice_report_never_claims_an_authorised_live_provider(client) -> None:
    report = client.get('/api/voice/capabilities').json()
    assert report['network'] is False
    providers = {item['provider_id']: item for item in report['providers']}
    for provider_id in ('gemini_live', 'openai', 'minimax', 'groq'):
        assert provider_id in providers
        assert providers[provider_id]['authorised'] is False
        assert providers[provider_id]['status'] in ('not_authorised', 'not_configured', 'unavailable')


def test_the_youtube_report_cannot_publish(client) -> None:
    report = client.get('/api/youtube/status').json()
    capabilities = report['capabilities']
    assert capabilities['publishing']['automatic'] is False
    assert capabilities['upload']['visibility_options'] == ['private']
    assert capabilities['analytics']['mode'] == 'read_only'


def test_the_markets_report_declares_simulation_only(client) -> None:
    report = client.get('/api/phase6/markets').json()
    capabilities = report['capabilities']
    # A capability status is a word, never a boolean: 'available' would be a claim.
    for forbidden in ('live_broker', 'real_money_trading', 'payments'):
        assert capabilities[forbidden] == 'not_implemented', capabilities
    assert report['simulation']['mode'] == 'simulation'
    assert report['simulation']['real_money'] is False
    assert report['simulation']['live_broker'] is False
    assert report['research']['live_data'] is False


def test_the_hardware_report_marks_unknown_facts_unavailable(client) -> None:
    report = client.get('/api/phase6/hardware').json()
    assert report['profile']['profile'] in ('lite', 'hybrid', 'ultra')
    assert isinstance(report['unknown_facts'], list)


def test_the_offline_report_lists_degraded_commands(client) -> None:
    report = client.get('/api/phase6/offline').json()
    assert report['network_requests'] is False
    assert set(report['counts']) == {'supported', 'degraded', 'unavailable'}
    for command in report['commands']:
        assert command['status'] in ('supported', 'degraded', 'unavailable')


def test_the_mobile_report_never_exposes_the_service(client) -> None:
    report = client.get('/api/phase6/mobile').json()
    transport = report['transport']
    assert transport['lan_exposure'] is False
    assert transport['public_exposure'] is False
    assert report['packaging'] == 'none'


def test_the_agents_report_forbids_self_approval(client) -> None:
    report = client.get('/api/phase6/agents').json()
    features = report['features']
    assert features['agent_to_agent_approval'] == 'not_implemented'
    assert features['unbounded_spawning'] == 'not_implemented'
    assert features['central_gateway'] == 'available'
    assert features['bounded_spawning'] == 'available'


def test_the_aggregated_report_contains_every_section(client) -> None:
    payload = client.get('/api/capabilities/extended').json()
    for section in (
        'voice',
        'creative',
        'youtube',
        'hardware',
        'offline',
        'mobile',
        'agents',
        'office',
        'markets',
    ):
        assert section in payload, section
        assert isinstance(payload[section], dict)
    assert 'note' in payload


def test_the_memory_endpoints_are_owner_scoped(client, app) -> None:
    listing = client.get('/api/memory').json()
    assert listing['items'] == []
    assert listing['counts']

    export = client.get('/api/memory/export').json()
    assert isinstance(export, dict)

    report = client.get('/api/memory/capabilities').json()
    capabilities = report['capabilities']
    assert 'owner_review_and_correction' in capabilities
    assert 'memory_deletion' in capabilities


def test_the_memory_listing_requires_a_session(api_factory) -> None:
    client, _csrf = api_factory(authenticated=False)
    assert client.get('/api/memory').status_code == 401


def test_memory_deletion_requires_the_csrf_header(api_factory) -> None:
    client, _csrf = api_factory()
    # A state change without the CSRF header must be refused.
    response = client.delete('/api/memory/does-not-exist')
    assert response.status_code == 403
    assert response.json()['error_code'] == 'csrf_failed'


def test_no_mcp_server_is_trusted_by_default(client) -> None:
    report = client.get('/api/mcp/capabilities').json()
    assert report['servers'] == [] or all(server.get('enabled') is False for server in report['servers'])


def test_every_external_integration_is_disabled_by_default(client) -> None:
    report = client.get('/api/integrations/capabilities').json()
    for name, capability in report['capabilities'].items():
        assert capability['status'] in ('disabled', 'not_authorised', 'not_configured'), (name, capability)


def test_no_status_endpoint_performs_an_effect(client, app) -> None:
    before = app.repos.counts()
    for path in ENDPOINTS:
        assert client.get(path).status_code == 200
    assert app.repos.counts() == before


def test_voice_capabilities_has_one_unambiguous_get_route(api_client):
    client, _ = api_client
    routes = [route for route in client.app.routes
              if getattr(route, 'path', None) == '/api/voice/capabilities'
              and 'GET' in getattr(route, 'methods', set())]
    assert len(routes) == 1
    assert client.get('/api/voice/capabilities').status_code == 200
