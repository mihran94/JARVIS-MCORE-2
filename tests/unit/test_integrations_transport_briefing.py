"""The briefing sources and the scheduler sync of the real integrations.

The sources are built from the real transports and the sync writes into the real
scheduler, so the wiring is exercised end to end without a network.
"""

from __future__ import annotations

import httpx

from jarvis.integrations.transports import (
    CalendarBriefingSource,
    GoogleOAuthClient,
    InMemoryCredentialStore,
    TasksBriefingSource,
    build_google_transports,
    build_integration_registry,
    sync_external_schedule,
)
from jarvis.scheduler.briefing import compose_briefing
from jarvis.scheduler.models import ScheduleKind
from jarvis.scheduler.service import RecordingNotifier, Scheduler
from jarvis.storage.db import Database

NOW = 1_700_000_000.0
ACCOUNT = 'owner@example.com'
ACCESS_TOKEN = 'ya29.ACCESS-TOKEN-VALUE'

EVENTS = {
    'items': [
        {
            'id': 'evt_1',
            'summary': 'Team standup',
            'start': {'dateTime': '2023-11-14T22:13:20Z'},
            'end': {'dateTime': '2023-11-14T22:43:20Z'},
        }
    ]
}

TASKS = {
    'items': [
        {
            'id': 'tsk_1',
            'title': 'Submit the expense report',
            'due': '2023-11-15T00:00:00.000Z',
            'status': 'needsAction',
        }
    ]
}


def fake_google(request: httpx.Request) -> httpx.Response:
    """The fake Google of the briefing test."""
    if request.url.path == '/token':
        return httpx.Response(
            200,
            json={
                'access_token': ACCESS_TOKEN,
                'refresh_token': 'refresh-token-value',
                'expires_in': 3600,
                'scope': 'https://www.googleapis.com/auth/calendar.readonly',
            },
        )
    if request.url.path.startswith('/calendar/v3/calendars/'):
        return httpx.Response(200, json=EVENTS)
    if request.url.path.startswith('/tasks/v1/lists/'):
        return httpx.Response(200, json=TASKS)
    return httpx.Response(404, json={'error': {'message': 'not found'}})


def build_registry():
    """A registry with the real transports and a live grant."""
    store = InMemoryCredentialStore()
    from jarvis.integrations.transports import StoredToken

    store.save(
        StoredToken(
            account=ACCOUNT,
            access_token=ACCESS_TOKEN,
            refresh_token='refresh-token-value',
            scopes=(
                'https://www.googleapis.com/auth/calendar.readonly',
                'https://www.googleapis.com/auth/tasks.readonly',
                'https://www.googleapis.com/auth/drive.readonly',
                'https://www.googleapis.com/auth/gmail.compose',
            ),
            expires_at=NOW + 3600,
            obtained_at=NOW,
        )
    )
    http = httpx.Client(transport=httpx.MockTransport(fake_google))
    oauth = GoogleOAuthClient(
        client_id='client-id-value',
        client_secret='client-secret-value',
        authorised=True,
        store=store,
        http=http,
        clock=lambda: NOW,
        account=ACCOUNT,
    )
    transports = build_google_transports(oauth_client=oauth, http=http, clock=lambda: NOW)
    return build_integration_registry(google=transports, enabled=True, clock=lambda: NOW)


def test_the_calendar_source_names_the_appointments():
    registry = build_registry()

    source = CalendarBriefingSource(registry.get('google_calendar'))
    items = source.items(now=NOW, timezone='UTC')

    assert source.status() == 'available'
    assert len(items) == 1
    assert 'Team standup' in items[0].text
    assert items[0].reference == 'evt_1'


def test_the_tasks_source_names_the_deadlines():
    registry = build_registry()

    source = TasksBriefingSource(registry.get('google_tasks'))
    items = source.items(now=NOW, timezone='UTC')

    assert len(items) == 1
    assert 'Submit the expense report' in items[0].text
    assert items[0].reference == 'tsk_1'


def test_a_disabled_source_says_so_instead_of_pretending():
    from jarvis.integrations.transports import build_integration_registry

    registry = build_integration_registry(clock=lambda: NOW)

    source = CalendarBriefingSource(registry.get('google_calendar'))

    assert source.status() == 'disabled'
    assert source.items(now=NOW, timezone='UTC') == []


def test_the_briefing_carries_the_real_appointments(tmp_path):
    registry = build_registry()
    database = Database(tmp_path / 'state.sqlite3')
    try:
        briefing = compose_briefing(
            [
                CalendarBriefingSource(registry.get('google_calendar')),
                TasksBriefingSource(registry.get('google_tasks')),
            ],
            now=NOW,
            timezone='UTC',
        )

        assert 'Team standup' in briefing.text
        assert 'Submit the expense report' in briefing.text
        assert briefing.section('calendar').status == 'available'
    finally:
        database.close()


def test_the_sync_writes_the_appointments_and_the_deadlines(tmp_path):
    registry = build_registry()
    database = Database(tmp_path / 'state.sqlite3')
    try:
        scheduler = Scheduler(database, notifier=RecordingNotifier(), clock=lambda: NOW)

        counts = sync_external_schedule(
            scheduler,
            calendar_client=registry.get('google_calendar'),
            tasks_client=registry.get('google_tasks'),
            now=NOW,
        )

        assert counts['appointments'] == 1
        assert counts['deadlines'] == 1
        kinds = {item.kind for item in scheduler.items()}
        assert ScheduleKind.APPOINTMENT in kinds
        assert ScheduleKind.DEADLINE in kinds
    finally:
        database.close()


def test_the_sync_never_creates_a_second_notification(tmp_path):
    registry = build_registry()
    database = Database(tmp_path / 'state.sqlite3')
    try:
        scheduler = Scheduler(database, notifier=RecordingNotifier(), clock=lambda: NOW)

        sync_external_schedule(
            scheduler,
            calendar_client=registry.get('google_calendar'),
            tasks_client=registry.get('google_tasks'),
            now=NOW,
        )
        first = len(scheduler.items())
        sync_external_schedule(
            scheduler,
            calendar_client=registry.get('google_calendar'),
            tasks_client=registry.get('google_tasks'),
            now=NOW,
        )

        assert len(scheduler.items()) == first
        report = scheduler.run_due(now=NOW + 10_000)
        assert report.delivered == 2
        assert report.suppressed == 0
    finally:
        database.close()


def test_the_delivery_key_carries_the_external_identifier(tmp_path):
    registry = build_registry()
    database = Database(tmp_path / 'state.sqlite3')
    try:
        scheduler = Scheduler(database, notifier=RecordingNotifier(), clock=lambda: NOW)
        sync_external_schedule(
            scheduler,
            calendar_client=registry.get('google_calendar'),
            tasks_client=registry.get('google_tasks'),
            now=NOW,
        )

        keys = {item.delivery_key for item in scheduler.items()}
        assert keys == {'appointment:gcal:evt_1', 'deadline:gtask:tsk_1'}
    finally:
        database.close()
