"""The wiring of the real transports.

The integrator builds the transports here and hands them to the integrations. The
default state is the default state of the whole package: every integration is
disabled, and nothing here reaches a network before an explicit authorisation.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ...core.clock import now as clock_now
from ..base import GoogleCredentials
from ..gmail import GmailClient
from ..google_calendar import GoogleCalendarClient
from ..google_drive import GoogleDriveClient
from ..google_tasks import GoogleTasksClient
from ..news import NewsClient
from ..registry import IntegrationRegistry
from ..weather import WeatherClient
from ._http import ServiceBudget
from .api import GoogleApiClient, GoogleTokenProvider
from .calendar import CalendarTransport
from .drive import DriveTransport
from .gmail import GmailDraftsTransport
from .google import GoogleApiTransport
from .oauth import GoogleOAuthClient
from .tasks import TasksTransport


@dataclass(frozen=True)
class GoogleTransports:
    """The Google transports and the client they share."""

    oauth: GoogleOAuthClient
    api: GoogleApiClient
    transport: GoogleApiTransport
    calendar: CalendarTransport
    tasks: TasksTransport
    drive: DriveTransport
    gmail: GmailDraftsTransport
    budget: ServiceBudget


def build_google_transports(
    *,
    oauth_client: GoogleOAuthClient,
    account: str | None = None,
    http: Any | None = None,
    clock: Callable[[], float] = clock_now,
    budget: ServiceBudget | None = None,
    daily_ceiling: int = 2000,
    min_interval: float = 0.1,
) -> GoogleTransports:
    """The four Google transports, built on one authorised client.

    Nothing is called here. The transports only reach the network when an
    integration that owns them is enabled and authorised.
    """
    provider = GoogleTokenProvider(oauth=oauth_client, account=account, clock=clock)
    service_budget = budget if budget is not None else ServiceBudget(
        service='google',
        min_interval=min_interval,
        daily_ceiling=daily_ceiling,
        clock=clock,
    )
    api = GoogleApiClient(token_provider=provider, budget=service_budget, http=http, clock=clock)
    calendar = CalendarTransport(api=api, clock=clock)
    tasks = TasksTransport(api=api, clock=clock)
    drive = DriveTransport(api=api, clock=clock)
    gmail = GmailDraftsTransport(api=api, clock=clock)
    return GoogleTransports(
        oauth=oauth_client,
        api=api,
        transport=GoogleApiTransport(calendar=calendar, tasks=tasks, drive=drive, gmail=gmail),
        calendar=calendar,
        tasks=tasks,
        drive=drive,
        gmail=gmail,
        budget=service_budget,
    )


def credential_for(google: GoogleTransports, scopes: tuple[str, ...]) -> GoogleCredentials | None:
    """The credential view of a grant, but only when the grant covers the scopes.

    An integration whose scope was never granted stays unauthorised. It is better to
    report it as unauthorised than to report it as available and let the provider
    refuse the call.
    """
    credentials = google.oauth.credentials()
    if credentials is None:
        return None
    granted = set(credentials.scopes)
    if granted and not set(scopes).issubset(granted):
        return None
    return credentials


def build_integration_registry(
    *,
    google: GoogleTransports | None = None,
    weather: Any | None = None,
    news: Any | None = None,
    enabled: bool = False,
    location_consent: bool = False,
    clock: Callable[[], float] = clock_now,
) -> IntegrationRegistry:
    """The six integrations with the real transports attached.

    Every integration stays disabled until the owner enables it, and the Google
    integrations stay unauthorised until the credential store holds a grant that
    covers their scope. The credential that is attached carries a fingerprint, never
    a token.
    """
    calendar_credentials = credential_for(google, GoogleCalendarClient.scopes) if google else None
    tasks_credentials = credential_for(google, GoogleTasksClient.scopes) if google else None
    gmail_credentials = credential_for(google, GmailClient.scopes) if google else None
    drive_credentials = credential_for(google, GoogleDriveClient.scopes) if google else None
    return IntegrationRegistry(
        [
            GoogleCalendarClient(
                credentials=calendar_credentials,
                transport=google.transport if google is not None else None,
                enabled=enabled,
                clock=clock,
            ),
            GoogleTasksClient(
                credentials=tasks_credentials,
                transport=google.transport if google is not None else None,
                enabled=enabled,
                clock=clock,
            ),
            GmailClient(
                credentials=gmail_credentials,
                transport=google.transport if google is not None else None,
                enabled=enabled,
                clock=clock,
            ),
            GoogleDriveClient(
                credentials=drive_credentials,
                transport=google.transport if google is not None else None,
                enabled=enabled,
                clock=clock,
            ),
            WeatherClient(
                transport=weather,
                enabled=enabled,
                location_consent=location_consent,
                clock=clock,
            ),
            NewsClient(transport=news, enabled=enabled, clock=clock),
        ]
    )


__all__ = [
    'GoogleTransports',
    'build_google_transports',
    'build_integration_registry',
    'credential_for',
]
