"""The parsing helpers of the Google and provider answers.

Every value that comes back from a provider is untrusted data, so it is parsed
defensively: an unreadable instant becomes None instead of an exception, and the
caller decides what to do with the gap.
"""

from __future__ import annotations

from datetime import UTC, datetime


def parse_instant(value: str | None) -> float | None:
    """An RFC 3339 instant as epoch seconds, or None."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith('Z'):
        text = f'{text[:-1]}+00:00'
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.timestamp()


def parse_when(value: dict | None) -> float | None:
    """The instant of a Calendar event boundary, or None."""
    if not isinstance(value, dict):
        return None
    return parse_instant(value.get('dateTime') or value.get('date'))


def parse_millis(value: str | None) -> float | None:
    """A millisecond epoch as epoch seconds, or None."""
    if not value or not isinstance(value, str):
        return None
    try:
        return int(value) / 1000.0
    except ValueError:
        return None


def iso_utc(instant: float) -> str:
    """An epoch as an RFC 3339 instant in UTC."""
    moment = datetime.fromtimestamp(instant, tz=UTC)
    return moment.isoformat(timespec='seconds').replace('+00:00', 'Z')


def as_int(value: object) -> int | None:
    """An integer from an untrusted value, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def as_float(value: object) -> float | None:
    """A float from an untrusted value, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


__all__ = ['as_float', 'as_int', 'iso_utc', 'parse_instant', 'parse_millis', 'parse_when']
