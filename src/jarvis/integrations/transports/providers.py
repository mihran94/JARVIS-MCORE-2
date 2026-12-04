"""The transports of the weather and the news providers.

Both are plain HTTP reads. Neither needs a Google authorisation, but both are
disabled until the owner enables them, both respect a daily call ceiling and both
keep the key they may carry out of every message and out of every URL.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC
from email.utils import parsedate_to_datetime
from typing import Any
from xml.etree import ElementTree

from ...core.clock import now as clock_now
from ...core.errors import Refused
from ._http import HTTPX_ERRORS, SecretScrubber, ServiceBudget, TransportError, provider_error, require_httpx
from ._parsing import as_float, as_int, parse_instant

#: Where a place name is turned into coordinates.
OPEN_METEO_GEOCODE_URL = 'https://geocoding-api.open-meteo.com/v1/search'
#: Where the observation is read.
OPEN_METEO_FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'

#: The largest feed that is read in one call.
MAX_FEED_BYTES = 1_048_576

#: The weather codes of the provider, in the words of a human.
WEATHER_CONDITIONS: dict[int, str] = {
    0: 'clear',
    1: 'mainly clear',
    2: 'partly cloudy',
    3: 'overcast',
    45: 'fog',
    48: 'rime fog',
    51: 'light drizzle',
    53: 'drizzle',
    55: 'heavy drizzle',
    56: 'freezing drizzle',
    57: 'heavy freezing drizzle',
    61: 'light rain',
    63: 'rain',
    65: 'heavy rain',
    66: 'freezing rain',
    67: 'heavy freezing rain',
    71: 'light snow',
    73: 'snow',
    75: 'heavy snow',
    77: 'snow grains',
    80: 'light showers',
    81: 'showers',
    82: 'violent showers',
    85: 'snow showers',
    86: 'heavy snow showers',
    95: 'thunderstorm',
    96: 'thunderstorm with hail',
    99: 'thunderstorm with heavy hail',
}


def condition_for(code: object) -> str:
    """The condition of a weather code."""
    number = as_int(code)
    if number is None:
        return 'unknown'
    return WEATHER_CONDITIONS.get(number, 'unknown')


def parse_rfc822(value: str | None) -> float | None:
    """A publication time as epoch seconds, or None."""
    if not value:
        return None
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.timestamp()


def parse_feed(text: str) -> list[dict[str, Any]]:
    """The headlines of an RSS feed."""
    if '<!DOCTYPE' in text[:2000].upper():
        raise TransportError(
            'The feed carries a document type declaration and is not read',
            code='provider_unsupported_feed',
        )
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as exc:
        raise TransportError(
            f'The feed could not be read: {exc}',
            code='provider_invalid_feed',
        ) from None
    channel = root.find('channel')
    if channel is None:
        raise TransportError(
            'The feed is not an RSS channel',
            code='provider_unsupported_feed',
        )
    source = (channel.findtext('title') or '').strip() or 'news'
    items: list[dict[str, Any]] = []
    for entry in channel.findall('item'):
        headline = (entry.findtext('title') or '').strip()
        if not headline:
            continue
        summary = (entry.findtext('description') or '').strip()
        items.append(
            {
                'headline': headline,
                'source': source,
                'published_at': parse_rfc822(entry.findtext('pubDate')),
                'url': (entry.findtext('link') or '').strip() or None,
                'summary': summary[:280] or None,
            }
        )
    return items


class _HttpProvider:
    """The shared plumbing of the provider transports."""

    def __init__(
        self,
        *,
        service: str,
        budget: ServiceBudget | None = None,
        http: Any | None = None,
        clock: Callable[[], float] = clock_now,
        timeout: float = 15.0,
        api_key: str | None = None,
        key_header: str = 'X-API-Key',
    ):
        self.service = service
        self.budget = budget if budget is not None else ServiceBudget(service=service)
        self.clock = clock
        self.timeout = timeout
        self.api_key = api_key
        self.key_header = key_header
        self._http = http
        self._owns_http = False
        self._scrubber = SecretScrubber([api_key] if api_key else [])

    def _client(self) -> Any:
        if self._http is None:
            require_httpx()
            import httpx

            self._http = httpx.Client(timeout=self.timeout)
            self._owns_http = True
        return self._http

    def _headers(self) -> dict[str, str]:
        headers = {'Accept': 'application/json'}
        if self.api_key:
            headers[self.key_header] = self.api_key
        return headers

    def get_bytes(self, url: str, *, params: dict[str, Any] | None = None) -> bytes:
        """One read of a provider."""
        self.budget.acquire()
        client = self._client()
        try:
            response = client.get(url, params=params, headers=self._headers())
        except HTTPX_ERRORS as exc:
            raise Refused(
                f'{self.service} could not be reached: {self._scrubber.scrub(str(exc))}',
                code='provider_unreachable',
            ) from None
        if response.status_code >= 400:
            raise provider_error(response, service=self.service, scrubber=self._scrubber)
        return response.content

    def get_text(self, url: str, *, params: dict[str, Any] | None = None, limit: int = MAX_FEED_BYTES) -> str:
        """One read of a provider, as text."""
        content = self.get_bytes(url, params=params)
        if len(content) > limit:
            raise TransportError(
                f'The answer of {self.service} is larger than the allowed {limit} bytes',
                code='provider_answer_too_large',
            )
        return content.decode('utf-8', errors='replace')

    def get_json(self, url: str, *, params: dict[str, Any] | None = None) -> dict:
        """One read of a provider, as JSON."""
        text = self.get_text(url, params=params, limit=1_048_576)
        import json

        try:
            payload = json.loads(text)
        except ValueError:
            raise TransportError(
                f'The answer of {self.service} could not be read',
                code='provider_invalid_answer',
            ) from None
        return payload if isinstance(payload, dict) else {}

    def close(self) -> None:
        """Close the HTTP client, when this transport owns it."""
        if self._http is not None and self._owns_http:
            close = getattr(self._http, 'close', None)
            if callable(close):
                close()
        self._http = None
        self._owns_http = False


class WeatherHttpTransport(_HttpProvider):
    """The current weather of a place."""

    def __init__(
        self,
        *,
        geocode_url: str = OPEN_METEO_GEOCODE_URL,
        forecast_url: str = OPEN_METEO_FORECAST_URL,
        budget: ServiceBudget | None = None,
        http: Any | None = None,
        clock: Callable[[], float] = clock_now,
        timeout: float = 15.0,
        api_key: str | None = None,
    ):
        super().__init__(
            service='Weather',
            budget=budget,
            http=http,
            clock=clock,
            timeout=timeout,
            api_key=api_key,
        )
        self.geocode_url = geocode_url
        self.forecast_url = forecast_url

    def current_weather(self, *, location: str) -> dict[str, Any]:
        """The observation for a location.

        A place the provider does not know is reported as unavailable; it is never
        replaced by a guess.
        """
        place = self._geocode(location)
        if place is None:
            return {
                'location': location,
                'observed_at': self.clock(),
                'condition': 'unavailable',
                'source': 'open-meteo',
            }
        payload = self.get_json(
            self.forecast_url,
            params={
                'current': 'temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m',
                'latitude': place.get('latitude'),
                'longitude': place.get('longitude'),
                'timezone': 'UTC',
            },
        )
        current = payload.get('current') if isinstance(payload.get('current'), dict) else {}
        observed_at = parse_instant(current.get('time'))
        return {
            'location': str(place.get('name') or location),
            'observed_at': observed_at if observed_at is not None else self.clock(),
            'temperature_c': as_float(current.get('temperature_2m')),
            'condition': condition_for(current.get('weather_code')),
            'humidity_percent': as_int(current.get('relative_humidity_2m')),
            'wind_kph': as_float(current.get('wind_speed_10m')),
            'source': 'open-meteo',
        }

    def _geocode(self, location: str) -> dict[str, Any] | None:
        """The coordinates of a place name, or None when the place is unknown."""
        payload = self.get_json(self.geocode_url, params={'count': 1, 'name': location})
        results = payload.get('results')
        if not isinstance(results, list) or not results:
            return None
        first = results[0]
        return first if isinstance(first, dict) else None


class NewsHttpTransport(_HttpProvider):
    """The headlines of a configured feed."""

    def __init__(
        self,
        *,
        feed_url: str | None = None,
        budget: ServiceBudget | None = None,
        http: Any | None = None,
        clock: Callable[[], float] = clock_now,
        timeout: float = 15.0,
        api_key: str | None = None,
    ):
        super().__init__(
            service='News',
            budget=budget,
            http=http,
            clock=clock,
            timeout=timeout,
            api_key=api_key,
        )
        self.feed_url = feed_url

    def list_headlines(self, *, limit: int = 10) -> list[dict[str, Any]]:
        """The latest headlines of the feed."""
        if not self.feed_url:
            raise Refused(
                'No news feed is configured',
                code='news_feed_not_configured',
            )
        text = self.get_text(self.feed_url)
        return parse_feed(text)[: max(1, int(limit))]


__all__ = [
    'MAX_FEED_BYTES',
    'OPEN_METEO_FORECAST_URL',
    'OPEN_METEO_GEOCODE_URL',
    'WEATHER_CONDITIONS',
    'NewsHttpTransport',
    'WeatherHttpTransport',
    'condition_for',
    'parse_feed',
    'parse_rfc822',
]
