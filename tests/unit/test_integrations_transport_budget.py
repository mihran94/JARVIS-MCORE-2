"""The rate limiter, the daily ceiling and the redaction.

The clock and the sleep function are injected, so the limiter is exercised without
waiting for a wall clock.
"""

from __future__ import annotations

import httpx
import pytest

from jarvis.core.errors import Refused
from jarvis.integrations.transports import (
    SecretScrubber,
    ServiceBudget,
    redact_url,
)
from jarvis.integrations.transports._http import provider_error


class FakeClock:
    """A clock that only moves when the code under test moves it."""

    def __init__(self, start: float = 1_000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def budget(**kwargs) -> ServiceBudget:
    """A budget on a fake clock."""
    fake = FakeClock()
    service = ServiceBudget(
        service='google',
        clock=fake,
        monotonic=fake,
        sleep=fake.sleep,
        **kwargs,
    )
    return service


def test_the_rate_limiter_waits_the_minimum_interval():
    fake = FakeClock()
    limiter = ServiceBudget(
        service='google', min_interval=1.5, clock=fake, monotonic=fake, sleep=fake.sleep
    )

    limiter.acquire()
    assert fake.now == 1_000.0
    limiter.acquire()
    assert fake.now == 1_001.5
    limiter.acquire()
    assert fake.now == 1_003.0


def test_a_budget_without_an_interval_does_not_wait():
    fake = FakeClock()
    limiter = ServiceBudget(service='google', clock=fake, monotonic=fake, sleep=fake.sleep)

    limiter.acquire()
    limiter.acquire()

    assert fake.now == 1_000.0
    assert limiter.total_calls() == 2


def test_the_daily_ceiling_refuses_the_call():
    limiter = budget(daily_ceiling=2)

    limiter.acquire()
    limiter.acquire()
    with pytest.raises(Refused) as failure:
        limiter.acquire()

    assert failure.value.code == 'daily_call_ceiling_reached'
    assert limiter.calls_today() == 2
    assert limiter.total_calls() == 2


def test_the_daily_allowance_starts_again_the_next_day():
    fake = FakeClock()
    limiter = ServiceBudget(
        service='google', daily_ceiling=1, clock=fake, monotonic=fake, sleep=fake.sleep
    )
    limiter.acquire()
    with pytest.raises(Refused):
        limiter.acquire()

    fake.now += 86_400
    limiter.acquire()

    assert limiter.calls_today() == 1


def test_a_url_loses_its_sensitive_parameters():
    masked = redact_url('https://oauth2.googleapis.com/token?code=abc123&client_secret=xyz789')

    assert 'abc123' not in masked
    assert 'xyz789' not in masked
    assert 'client_secret=' in masked
    assert masked.startswith('https://oauth2.googleapis.com/token?')


def test_a_url_keeps_its_harmless_parameters():
    masked = redact_url('https://www.googleapis.com/calendar/v3/calendars/primary/events?maxResults=10')

    assert 'maxResults=10' in masked


def test_a_url_loses_its_credentials():
    masked = redact_url('https://user:password@example.com/feed')

    assert 'password' not in masked
    assert 'example.com' in masked


def test_a_secret_is_masked_wherever_it_appears():
    scrubber = SecretScrubber(['ya29.SECRET-TOKEN-VALUE'])

    text = scrubber.scrub('the call failed with ya29.SECRET-TOKEN-VALUE in it')

    assert 'ya29.SECRET-TOKEN-VALUE' not in text
    assert '[redacted]' in text


def test_a_short_secret_is_not_used_as_a_mask():
    scrubber = SecretScrubber(['ab'])

    assert scrubber.scrub('about') == 'about'


def test_a_secret_shape_is_masked_even_when_it_is_unknown():
    scrubber = SecretScrubber()

    text = scrubber.scrub('the answer was Bearer abcdefghijklmnopqrstuvwxyz')

    assert 'abcdefghijklmnopqrstuvwxyz' not in text


def test_a_rejected_authorisation_is_classified():
    response = httpx.Response(401, json={'error': {'message': 'Invalid Credentials'}})

    error = provider_error(response, service='Google')

    assert error.code == 'provider_auth_failed'
    assert error.status == 401
    assert 'authorise the account again' in error.message


def test_an_exhausted_quota_is_classified():
    response = httpx.Response(
        403, json={'error': {'message': 'Quota exceeded', 'status': 'RESOURCE_EXHAUSTED'}}
    )

    error = provider_error(response, service='Google')

    assert error.code == 'provider_quota_exceeded'


def test_a_rate_limit_is_classified():
    response = httpx.Response(429, json={'error': {'message': 'slow down'}})

    error = provider_error(response, service='Google')

    assert error.code == 'provider_rate_limited'


def test_an_unavailable_provider_is_classified():
    response = httpx.Response(503, content=b'unavailable')

    error = provider_error(response, service='Google')

    assert error.code == 'provider_unavailable'


def test_a_missing_resource_is_classified():
    response = httpx.Response(404, json={'error': {'message': 'not found'}})

    error = provider_error(response, service='Google')

    assert error.code == 'provider_not_found'


def test_a_forbidden_call_is_classified():
    response = httpx.Response(403, json={'error': {'message': 'insufficient scope'}})

    error = provider_error(response, service='Google')

    assert error.code == 'provider_forbidden'


def test_a_token_in_the_answer_of_the_provider_is_masked():
    response = httpx.Response(
        400, json={'error': {'message': 'the token ya29.SECRET-TOKEN-VALUE is not valid'}}
    )
    scrubber = SecretScrubber(['ya29.SECRET-TOKEN-VALUE'])

    error = provider_error(response, service='Google', scrubber=scrubber)

    assert 'ya29.SECRET-TOKEN-VALUE' not in error.message
