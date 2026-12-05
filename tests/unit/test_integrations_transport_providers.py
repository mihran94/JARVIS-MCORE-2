"""The weather and news transports.

The provider answers come from an httpx mock transport, so no request ever leaves
the machine.
"""

from __future__ import annotations

from urllib.parse import parse_qsl

import httpx
import pytest

from jarvis.core.errors import Refused
from jarvis.integrations import IntegrationStatus, NewsClient, WeatherClient
from jarvis.integrations.transports import (
    NewsHttpTransport,
    ServiceBudget,
    WeatherHttpTransport,
    condition_for,
    parse_feed,
)

NOW = 1_700_000_000.0

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>City desk</title>
    <item>
      <title>Local rail line resumes full service</title>
      <link>https://news.example.com/rail</link>
      <description>The line runs every ten minutes again.</description>
      <pubDate>Tue, 14 Nov 2023 22:00:00 +0000</pubDate>
    </item>
    <item>
      <title>City council approves a new park</title>
      <link>https://news.example.com/park</link>
      <pubDate>Tue, 14 Nov 2023 20:00:00 +0000</pubDate>
    </item>
  </channel>
</rss>
"""

WEATHER_KEY = 'weather-provider-key-value'


def weather_handler(request: httpx.Request) -> httpx.Response:
    """The fake provider: a place lookup and an observation."""
    path = request.url.path
    if path == '/v1/search':
        name = dict(parse_qsl(request.url.query.decode('utf-8'))).get('name', '')
        if name == 'Atlantis':
            return httpx.Response(200, json={'results': []})
        return httpx.Response(
            200,
            json={'results': [{'name': 'Chennai', 'latitude': 13.08, 'longitude': 80.27}]},
        )
    if path == '/v1/forecast':
        return httpx.Response(
            200,
            json={
                'current': {
                    'time': '2023-11-14T22:13:20',
                    'temperature_2m': 31.5,
                    'relative_humidity_2m': 78,
                    'weather_code': 2,
                    'wind_speed_10m': 11.0,
                }
            },
        )
    return httpx.Response(404, json={'error': 'not found'})


def news_handler(request: httpx.Request) -> httpx.Response:
    """The fake feed."""
    if request.url.path == '/feed.xml':
        return httpx.Response(200, content=FEED.encode('utf-8'))
    return httpx.Response(404, content=b'not found')


def build_weather(**kwargs) -> WeatherHttpTransport:
    """A weather transport on a fake provider."""
    return WeatherHttpTransport(
        http=httpx.Client(transport=httpx.MockTransport(weather_handler)),
        clock=lambda: NOW,
        **kwargs,
    )


def build_news(**kwargs) -> NewsHttpTransport:
    """A news transport on a fake feed."""
    return NewsHttpTransport(
        feed_url='https://news.example.com/feed.xml',
        http=httpx.Client(transport=httpx.MockTransport(news_handler)),
        clock=lambda: NOW,
        **kwargs,
    )


# --------------------------------------------------------------------- weather
def test_the_weather_transport_reads_the_observation():
    transport = build_weather()

    observation = transport.current_weather(location='Chennai')

    assert observation['location'] == 'Chennai'
    assert observation['temperature_c'] == 31.5
    assert observation['humidity_percent'] == 78
    assert observation['wind_kph'] == 11.0
    assert observation['condition'] == 'partly cloudy'
    assert observation['observed_at'] == NOW


def test_an_unknown_place_is_reported_and_not_guessed():
    transport = build_weather()

    observation = transport.current_weather(location='Atlantis')

    assert observation['condition'] == 'unavailable'
    assert observation.get('temperature_c') is None
    assert observation['observed_at'] == NOW


def test_the_weather_key_travels_in_a_header_and_never_in_a_url():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return weather_handler(request)

    transport = WeatherHttpTransport(
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        clock=lambda: NOW,
        api_key=WEATHER_KEY,
    )
    transport.current_weather(location='Chennai')

    assert seen
    for request in seen:
        assert WEATHER_KEY not in str(request.url)
    assert seen[0].headers['x-api-key'] == WEATHER_KEY


def test_the_weather_integration_uses_the_transport():
    transport = build_weather()
    client = WeatherClient(
        transport=transport, enabled=True, location_consent=True, clock=lambda: NOW
    )

    result = client.current(location='Chennai')

    assert result.ok
    assert result.data.temperature_c == 31.5


def test_the_weather_integration_refuses_without_the_consent():
    transport = build_weather()
    client = WeatherClient(transport=transport, enabled=True, clock=lambda: NOW)

    result = client.current(location='Chennai')

    assert result.status is IntegrationStatus.NOT_AUTHORISED
    assert result.reason == 'location_consent_required'


def test_a_weather_code_becomes_a_condition():
    assert condition_for(0) == 'clear'
    assert condition_for(95) == 'thunderstorm'
    assert condition_for(1234) == 'unknown'
    assert condition_for(None) == 'unknown'


# ----------------------------------------------------------------------- news
def test_the_news_transport_reads_the_headlines():
    transport = build_news()

    headlines = transport.list_headlines(limit=5)

    assert [item['headline'] for item in headlines] == [
        'Local rail line resumes full service',
        'City council approves a new park',
    ]
    assert headlines[0]['source'] == 'City desk'
    assert headlines[0]['published_at'] == 1_699_999_200.0
    assert headlines[0]['url'] == 'https://news.example.com/rail'


def test_the_news_integration_uses_the_transport():
    transport = build_news()
    client = NewsClient(transport=transport, enabled=True, clock=lambda: NOW)

    result = client.headlines(limit=5)

    assert result.ok
    assert len(result.items()) == 2


def test_a_news_transport_without_a_feed_is_refused():
    transport = NewsHttpTransport(http=httpx.Client(transport=httpx.MockTransport(news_handler)))

    with pytest.raises(Refused) as failure:
        transport.list_headlines(limit=5)

    assert failure.value.code == 'news_feed_not_configured'


def test_a_feed_that_is_not_rss_is_refused():
    with pytest.raises(Refused) as failure:
        parse_feed('<html><body>not a feed</body></html>')

    assert failure.value.code == 'provider_unsupported_feed'


def test_a_feed_with_a_document_type_is_not_read():
    with pytest.raises(Refused) as failure:
        parse_feed('<!DOCTYPE rss [<!ENTITY a "b">]><rss></rss>')

    assert failure.value.code == 'provider_unsupported_feed'


def test_a_broken_feed_is_refused():
    with pytest.raises(Refused) as failure:
        parse_feed('<rss><channel><title>broken</title>')

    assert failure.value.code == 'provider_invalid_feed'


def test_a_headline_without_a_title_is_skipped():
    feed = '<rss version="2.0"><channel><title>Desk</title><item><link>https://x</link></item></channel></rss>'

    assert parse_feed(feed) == []


# --------------------------------------------------------------------- ceiling
def test_the_daily_ceiling_of_a_provider_is_respected():
    # One observation costs two calls: the place lookup and the observation itself.
    budget = ServiceBudget(service='weather', daily_ceiling=4, clock=lambda: NOW)
    transport = build_weather(budget=budget)

    transport.current_weather(location='Chennai')
    transport.current_weather(location='Chennai')
    with pytest.raises(Refused) as failure:
        transport.current_weather(location='Chennai')

    assert failure.value.code == 'daily_call_ceiling_reached'
    assert budget.calls_today() == 4


def test_a_provider_error_does_not_leak_the_key():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            500,
            json={'error': {'message': f'the key {WEATHER_KEY} was wrong'}},
        )

    transport = WeatherHttpTransport(
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        clock=lambda: NOW,
        api_key=WEATHER_KEY,
    )

    with pytest.raises(Refused) as failure:
        transport.current_weather(location='Chennai')

    assert WEATHER_KEY not in failure.value.message
    assert failure.value.code == 'provider_unavailable'
