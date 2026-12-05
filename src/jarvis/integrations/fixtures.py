"""Deterministic fixtures for the integrations.

The fixtures stand in for the remote services. They return canned data so the
integration contracts, the models and the briefing can be exercised without a
network, an account or a credential.

They are fixtures, not simulators of the remote protocols: they do not model
pagination, partial failures or quota limits.
"""

from __future__ import annotations

from typing import Any

from .base import GoogleTransport


class FixtureGoogleTransport:
    """Canned Google data. Nothing leaves the machine."""

    def __init__(
        self,
        *,
        events: list[dict[str, Any]] | None = None,
        tasks: list[dict[str, Any]] | None = None,
        drafts: list[dict[str, Any]] | None = None,
        files: list[dict[str, Any]] | None = None,
    ):
        self.events = list(events) if events is not None else list(DEFAULT_EVENTS)
        self.tasks = list(tasks) if tasks is not None else list(DEFAULT_TASKS)
        self.drafts = list(drafts) if drafts is not None else []
        self.files = list(files) if files is not None else list(DEFAULT_FILES)
        self.created_drafts: list[dict[str, Any]] = []

    def list_calendar_events(
        self, *, calendar_id: str, time_min: float, time_max: float, limit: int
    ) -> list[dict[str, Any]]:
        """The events inside the window."""
        return [
            event
            for event in self.events
            if time_min <= float(event['start_at']) <= time_max
        ][:limit]

    def list_tasks(
        self, *, task_list_id: str, due_before: float | None, limit: int
    ) -> list[dict[str, Any]]:
        """The tasks, optionally filtered by deadline."""
        if due_before is None:
            return list(self.tasks)[:limit]
        return [
            task
            for task in self.tasks
            if task.get('due_at') is not None and float(task['due_at']) <= due_before
        ][:limit]

    def list_drafts(self, *, limit: int) -> list[dict[str, Any]]:
        """The drafts in the mailbox."""
        return list(self.drafts)[:limit]

    def create_draft(self, *, to: str, subject: str, body: str) -> dict[str, Any]:
        """Create a draft. The fixture records it and returns it."""
        draft = {
            'draft_id': f'draft_{len(self.created_drafts) + 1:04d}',
            'to': to,
            'subject': subject,
            'body': body,
            'created_at': 1_700_000_000.0,
        }
        self.created_drafts.append(draft)
        self.drafts.append(draft)
        return draft

    def list_drive_files(self, *, query: str, limit: int) -> list[dict[str, Any]]:
        """The files matching a query."""
        if not query:
            return list(self.files)[:limit]
        needle = query.lower()
        return [entry for entry in self.files if needle in str(entry.get('name', '')).lower()][:limit]


#: Canned calendar events. The instants are fixed so the tests never depend on now.
DEFAULT_EVENTS: list[dict[str, Any]] = [
    {
        'event_id': 'evt_fixture_1',
        'summary': 'Team standup',
        'start_at': 1_700_000_100.0,
        'end_at': 1_700_000_160.0,
        'timezone': 'UTC',
        'location': 'Meeting room 2',
    },
    {
        'event_id': 'evt_fixture_2',
        'summary': 'Dentist',
        'start_at': 1_700_003_600.0,
        'end_at': 1_700_004_200.0,
        'timezone': 'UTC',
        'location': 'City clinic',
    },
]

#: Canned tasks.
DEFAULT_TASKS: list[dict[str, Any]] = [
    {
        'task_id': 'tsk_fixture_1',
        'title': 'Submit the expense report',
        'due_at': 1_700_002_000.0,
        'completed': False,
    },
    {
        'task_id': 'tsk_fixture_2',
        'title': 'Renew the passport',
        'due_at': 1_700_010_000.0,
        'completed': False,
    },
]

#: Canned Drive files.
DEFAULT_FILES: list[dict[str, Any]] = [
    {
        'file_id': 'file_fixture_1',
        'name': 'notes.txt',
        'mime_type': 'text/plain',
        'size_bytes': 128,
        'modified_at': 1_699_000_000.0,
    },
    {
        'file_id': 'file_fixture_2',
        'name': 'invoice-2026-12.pdf',
        'mime_type': 'application/pdf',
        'size_bytes': 20480,
        'modified_at': 1_699_500_000.0,
    },
]


class FixtureWeatherTransport:
    """Canned weather observations."""

    def __init__(self, snapshots: list[dict[str, Any]] | None = None):
        self.snapshots = list(snapshots) if snapshots is not None else list(DEFAULT_WEATHER)
        self.requested_locations: list[str] = []

    def current_weather(self, *, location: str) -> dict[str, Any]:
        """The observation for a location."""
        self.requested_locations.append(location)
        for snapshot in self.snapshots:
            if snapshot['location'].lower() == location.lower():
                return dict(snapshot)
        return {
            'location': location,
            'observed_at': 1_700_000_000.0,
            'condition': 'unavailable',
            'source': 'weather_fixture',
        }


#: Canned weather observations.
DEFAULT_WEATHER: list[dict[str, Any]] = [
    {
        'location': 'Chennai',
        'observed_at': 1_700_000_000.0,
        'temperature_c': 31.5,
        'condition': 'humid',
        'humidity_percent': 78,
        'wind_kph': 11.0,
        'source': 'weather_fixture',
    }
]


class FixtureNewsTransport:
    """Canned headlines."""

    def __init__(self, headlines: list[dict[str, Any]] | None = None):
        self.headlines = list(headlines) if headlines is not None else list(DEFAULT_NEWS)

    def list_headlines(self, *, limit: int) -> list[dict[str, Any]]:
        """The headlines."""
        return list(self.headlines)[:limit]


#: Canned headlines.
DEFAULT_NEWS: list[dict[str, Any]] = [
    {
        'headline': 'Local rail line resumes full service',
        'source': 'fixture-news',
        'published_at': 1_699_999_000.0,
    },
    {
        'headline': 'City council approves a new park',
        'source': 'fixture-news',
        'published_at': 1_699_998_000.0,
    },
]


__all__ = [
    'DEFAULT_EVENTS',
    'DEFAULT_FILES',
    'DEFAULT_NEWS',
    'DEFAULT_TASKS',
    'DEFAULT_WEATHER',
    'FixtureGoogleTransport',
    'FixtureNewsTransport',
    'FixtureWeatherTransport',
    'GoogleTransport',
]
