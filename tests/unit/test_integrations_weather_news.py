"""Weather and news: disabled by default, and honest about what is missing."""

from __future__ import annotations

from jarvis.integrations import (
    FixtureNewsTransport,
    FixtureWeatherTransport,
    IntegrationStatus,
    NewsClient,
    WeatherClient,
)

NOW = 1_700_000_000.0


def test_weather_is_disabled_by_default():
    client = WeatherClient(transport=FixtureWeatherTransport(), clock=lambda: NOW)

    capability = client.capability()

    assert capability.status is IntegrationStatus.DISABLED
    assert capability.reason == 'integration_disabled_by_default'


def test_weather_needs_the_location_consent():
    client = WeatherClient(
        transport=FixtureWeatherTransport(), enabled=True, clock=lambda: NOW
    )

    capability = client.capability()

    assert capability.status is IntegrationStatus.NOT_AUTHORISED
    assert capability.reason == 'location_consent_required'


def test_weather_refuses_without_the_location_consent():
    transport = FixtureWeatherTransport()
    client = WeatherClient(transport=transport, enabled=True, clock=lambda: NOW)

    result = client.current(location='Chennai')

    assert result.status is IntegrationStatus.NOT_AUTHORISED
    assert transport.requested_locations == []


def test_weather_returns_the_observation_when_it_is_allowed():
    transport = FixtureWeatherTransport()
    client = WeatherClient(
        transport=transport, enabled=True, location_consent=True, clock=lambda: NOW
    )

    result = client.current(location='Chennai')

    assert result.ok
    assert result.data.temperature_c == 31.5
    assert result.data.condition == 'humid'
    assert result.data.observed_at == 1_700_000_000.0
    assert transport.requested_locations == ['Chennai']


def test_weather_reports_an_unsupported_location_honestly():
    client = WeatherClient(
        transport=FixtureWeatherTransport(),
        enabled=True,
        location_consent=True,
        clock=lambda: NOW,
    )

    result = client.current(location='Atlantis')

    assert result.ok
    assert result.data.condition == 'unavailable'


def test_weather_needs_a_location():
    client = WeatherClient(
        transport=FixtureWeatherTransport(),
        enabled=True,
        location_consent=True,
        clock=lambda: NOW,
    )

    result = client.current(location='  ')

    assert result.status is IntegrationStatus.NOT_CONFIGURED
    assert result.reason == 'location_required'


def test_news_is_disabled_by_default():
    client = NewsClient(transport=FixtureNewsTransport(), clock=lambda: NOW)

    assert client.capability().status is IntegrationStatus.DISABLED


def test_news_refuses_when_it_is_disabled():
    client = NewsClient(transport=FixtureNewsTransport(), clock=lambda: NOW)

    result = client.headlines()

    assert result.status is IntegrationStatus.DISABLED
    assert result.items() == []


def test_news_returns_the_headlines_with_their_publication_time():
    client = NewsClient(transport=FixtureNewsTransport(), enabled=True, clock=lambda: NOW)

    result = client.headlines()

    assert result.ok
    assert [item.headline for item in result.items()] == [
        'Local rail line resumes full service',
        'City council approves a new park',
    ]
    assert result.items()[0].published_at == 1_699_999_000.0


def test_news_needs_a_transport():
    client = NewsClient(enabled=True, clock=lambda: NOW)

    assert client.capability().status is IntegrationStatus.NOT_CONFIGURED
