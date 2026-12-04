"""The read-only calendar transport.

The transport reads the owner's calendar and changes nothing. It answers in the
shape the calendar integration expects, so it is a drop-in for the fixture.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from ...core.clock import now as clock_now
from ._parsing import iso_utc, parse_when
from .api import GoogleApiClient

#: The largest window the API is asked for in one call.
MAX_EVENTS = 250


class CalendarTransport:
    """Reads the events of a calendar."""

    def __init__(self, *, api: GoogleApiClient, clock: Callable[[], float] = clock_now):
        self.api = api
        self.clock = clock

    def list_calendar_events(
        self,
        *,
        calendar_id: str = 'primary',
        time_min: float,
        time_max: float,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """The events inside the window."""
        count = max(1, min(int(limit), MAX_EVENTS))
        params = {
            'maxResults': count,
            'orderBy': 'startTime',
            'singleEvents': 'true',
            'timeMax': iso_utc(time_max),
            'timeMin': iso_utc(time_min),
        }
        payload = self.api.get_json(
            f'/calendar/v3/calendars/{quote(str(calendar_id), safe="")}/events',
            params=params,
        )
        items = payload.get('items')
        if not isinstance(items, list):
            return []
        events: list[dict[str, Any]] = []
        for item in items[:count]:
            if not isinstance(item, dict):
                continue
            start = item.get('start') if isinstance(item.get('start'), dict) else {}
            end = item.get('end') if isinstance(item.get('end'), dict) else {}
            events.append(
                {
                    'event_id': str(item.get('id') or ''),
                    'summary': str(item.get('summary') or ''),
                    'start_at': parse_when(start),
                    'end_at': parse_when(end),
                    'timezone': str(start.get('timeZone') or 'UTC'),
                    'location': item.get('location'),
                    'description': item.get('description'),
                    'source': 'google_calendar',
                }
            )
        return events


__all__ = ['MAX_EVENTS', 'CalendarTransport']
