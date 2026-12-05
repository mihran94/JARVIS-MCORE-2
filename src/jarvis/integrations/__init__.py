"""External integrations for Phase 4.

Every integration is disabled until the owner authorises it, and none of them can
reach a network by itself: each delegates to a transport, and the only transports
that exist are a fixture and an unavailable stub. A call that cannot run returns an
honest status such as disabled or not authorised instead of inventing data.

The mail integration creates drafts only. No integration in this package has a
message transmission capability.
"""

from __future__ import annotations

from .base import (
    BaseIntegration,
    GoogleCredentials,
    GoogleTransport,
    IntegrationCapability,
    IntegrationResult,
    IntegrationStatus,
    ProviderIntegration,
    UnavailableGoogleTransport,
)
from .fixtures import (
    FixtureGoogleTransport,
    FixtureNewsTransport,
    FixtureWeatherTransport,
)
from .gmail import GmailClient, GmailDraft
from .google_calendar import CalendarEvent, GoogleCalendarClient
from .google_drive import DriveFile, GoogleDriveClient
from .google_tasks import GoogleTasksClient, TaskItem
from .news import NewsClient, NewsItem
from .registry import IntegrationRegistry, build_default_registry
from .weather import WeatherClient, WeatherSnapshot


def capability_report() -> dict:
    """The status of every integration in its default, disabled state."""
    return build_default_registry().capability_report()


__all__ = [
    'BaseIntegration',
    'CalendarEvent',
    'DriveFile',
    'FixtureGoogleTransport',
    'FixtureNewsTransport',
    'FixtureWeatherTransport',
    'GmailClient',
    'GmailDraft',
    'GoogleCalendarClient',
    'GoogleCredentials',
    'GoogleDriveClient',
    'GoogleTasksClient',
    'GoogleTransport',
    'IntegrationCapability',
    'IntegrationRegistry',
    'IntegrationResult',
    'IntegrationStatus',
    'NewsClient',
    'NewsItem',
    'ProviderIntegration',
    'TaskItem',
    'UnavailableGoogleTransport',
    'WeatherClient',
    'WeatherSnapshot',
    'build_default_registry',
    'capability_report',
]
