"""The Google integrations: disabled until the owner authorises them."""

from __future__ import annotations

from jarvis.integrations import (
    FixtureGoogleTransport,
    GoogleCalendarClient,
    GoogleCredentials,
    GoogleDriveClient,
    GoogleTasksClient,
    IntegrationRegistry,
    IntegrationStatus,
    build_default_registry,
)

NOW = 1_700_000_000.0


def credentials(**overrides) -> GoogleCredentials:
    base = {
        'account': 'owner@example.com',
        'scopes': ('https://www.googleapis.com/auth/calendar.readonly',),
        'token': 'a-secret-token-value',
        'expires_at': NOW + 3600,
    }
    base.update(overrides)
    return GoogleCredentials.from_token(
        account=base['account'],
        scopes=base['scopes'],
        token=base['token'],
        expires_at=base['expires_at'],
    )


def test_every_integration_is_disabled_by_default():
    report = build_default_registry().capability_report()

    assert report['counts']['registered'] == 6
    assert report['counts']['available'] == 0
    assert report['counts']['disabled'] == 6
    for name in (
        'google_calendar',
        'google_tasks',
        'google_drive',
        'gmail',
        'weather',
        'news',
    ):
        assert report['capabilities'][name]['status'] == IntegrationStatus.DISABLED.value


def test_an_integration_without_credentials_is_not_authorised():
    client = GoogleCalendarClient(enabled=True)

    capability = client.capability()

    assert capability.status is IntegrationStatus.NOT_AUTHORISED
    assert capability.reason == 'no_google_credentials'


def test_a_revoked_authorisation_is_not_authorised():
    client = GoogleCalendarClient(
        credentials=credentials(),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )
    client.credentials = credentials().__class__(
        account='owner@example.com',
        scopes=('scope',),
        token_fingerprint='abc',
        revoked=True,
    )

    assert client.capability().status is IntegrationStatus.NOT_AUTHORISED
    assert client.capability().reason == 'google_credentials_revoked'


def test_an_expired_authorisation_is_not_authorised():
    client = GoogleCalendarClient(
        credentials=credentials(expires_at=NOW - 1),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )

    assert client.capability().status is IntegrationStatus.NOT_AUTHORISED
    assert client.capability().reason == 'google_credentials_expired'


def test_the_token_is_never_kept_in_the_credentials():
    stored = credentials()

    assert 'a-secret-token-value' not in stored.token_fingerprint
    assert len(stored.token_fingerprint) == 64


def test_a_disabled_calendar_refuses_to_read():
    client = GoogleCalendarClient(transport=FixtureGoogleTransport(), clock=lambda: NOW)

    result = client.list_events(time_min=NOW, time_max=NOW + 3600)

    assert result.status is IntegrationStatus.DISABLED
    assert result.ok is False
    assert result.items() == []


def test_an_authorised_calendar_reads_the_fixture():
    client = GoogleCalendarClient(
        credentials=credentials(),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )

    result = client.list_events(time_min=NOW - 10_000, time_max=NOW + 10_000)

    assert result.ok
    assert [event.summary for event in result.items()] == ['Team standup', 'Dentist']
    assert result.items()[0].source == 'google_calendar'


def test_an_authorised_calendar_reads_the_next_window():
    client = GoogleCalendarClient(
        credentials=credentials(),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )

    result = client.upcoming(now=NOW + 2000, horizon_seconds=5000)

    assert result.ok
    assert [event.summary for event in result.items()] == ['Dentist']


def test_the_tasks_integration_lists_the_fixture_tasks():
    client = GoogleTasksClient(
        credentials=credentials(scopes=('https://www.googleapis.com/auth/tasks.readonly',)),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )

    result = client.list_tasks()

    assert result.ok
    assert [task.title for task in result.items()] == [
        'Submit the expense report',
        'Renew the passport',
    ]


def test_the_drive_integration_lists_the_fixture_files():
    client = GoogleDriveClient(
        credentials=credentials(scopes=('https://www.googleapis.com/auth/drive.readonly',)),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )

    result = client.list_files(query='invoice')

    assert result.ok
    assert [entry.name for entry in result.items()] == ['invoice-2026-12.pdf']


def test_an_integration_without_a_transport_is_not_configured():
    client = GoogleCalendarClient(credentials=credentials(), enabled=True, clock=lambda: NOW)

    assert client.capability().status is IntegrationStatus.NOT_CONFIGURED
    assert client.capability().reason == 'no_transport_configured'


def test_the_registry_reports_every_integration():
    registry = IntegrationRegistry([GoogleCalendarClient(), GoogleTasksClient()])

    report = registry.capability_report()

    assert report['counts']['registered'] == 2
    assert set(report['capabilities']) == {'google_calendar', 'google_tasks'}
    assert registry.names() == ['google_calendar', 'google_tasks']
