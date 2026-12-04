"""The real transports of the integrations.

This package holds the code that would talk to a provider: the Google
authorisation-code flow with PKCE, the authenticated Google client and the read
transports of the calendar, the task lists and Drive, the draft-only mail transport
and the transports of the weather and the news provider.

Nothing in here is reachable by default. A transport needs an explicit
authorisation, a credential and an enabled integration before it opens a socket,
and the only socket it opens is the loopback listener of the authorisation flow.

The mail transport creates drafts. There is no transmission capability in this
package, and a test proves it by reading the source.
"""

from __future__ import annotations

from ._http import (
    HTTPX_AVAILABLE,
    SecretScrubber,
    ServiceBudget,
    TransportError,
    redact_url,
)
from .api import GoogleApiClient, GoogleTokenProvider
from .briefing import (
    CalendarBriefingSource,
    IntegrationBriefingItem,
    TasksBriefingSource,
    sync_external_schedule,
)
from .calendar import CalendarTransport
from .credentials import (
    REFRESH_MARGIN_SECONDS,
    CredentialStore,
    InMemoryCredentialStore,
    JsonCredentialStore,
    StoredToken,
)
from .drive import DriveTransport
from .gmail import GmailDraftsTransport
from .google import GoogleApiTransport
from .oauth import (
    GOOGLE_AUTHORISATION_ENDPOINT,
    GOOGLE_TOKEN_ENDPOINT,
    LOOPBACK_HOST,
    LOOPBACK_REDIRECT_PATH,
    AuthorizationOutcome,
    AuthorizationRequest,
    GoogleOAuthClient,
    LoopbackRedirectListener,
    RedirectCallback,
    code_challenge_for,
    new_code_verifier,
    parse_redirect_request,
)
from .providers import NewsHttpTransport, WeatherHttpTransport, condition_for, parse_feed, parse_rfc822
from .scopes import (
    CALENDAR_READONLY,
    DENIED_SCOPES,
    DRIVE_READONLY,
    GMAIL_COMPOSE,
    SERVICE_SCOPES,
    TASKS_READONLY,
    is_transmission_scope,
    resolve_scopes,
    validate_scopes,
)
from .tasks import TasksTransport
from .wiring import GoogleTransports, build_google_transports, build_integration_registry


def capability_report() -> dict:
    """The honest status of the transports.

    The transports exist and are exercised against a fake provider, but no live
    provider was ever contacted from this repository, so they are reported as not
    configured rather than as working.
    """
    return {
        'package': 'integrations.transports',
        'phase': 'phase4',
        'capabilities': {
            'google_oauth': {
                'status': 'not_configured',
                'detail': (
                    'The authorisation-code flow with PKCE exists. It needs a client id, a '
                    'credential store and the explicit authorisation flag. A client secret is '
                    'optional: a public client, which is the desktop client type of a Google '
                    'Cloud project, has none.'
                ),
            },
            'google_transport': {
                'status': 'not_configured',
                'detail': (
                    'The calendar, task, Drive and draft transports exist. They need an authorised '
                    'credential store and an enabled integration.'
                ),
            },
            'weather_transport': {
                'status': 'not_configured',
                'detail': 'The weather transport needs an enabled integration and the consent of the owner.',
            },
            'news_transport': {
                'status': 'not_configured',
                'detail': 'The news transport needs an enabled integration and a configured feed.',
            },
            'mail_drafts': {
                'status': 'not_tested',
                'detail': (
                    'The mail transport creates drafts. It was exercised against a fake provider '
                    'only; it was never run against the live Gmail API.'
                ),
            },
            'no_transmission_capability': {
                'status': 'available',
                'detail': (
                    'The mail transport has no transmission operation and no transmission scope. '
                    'A test proves it by reading the source of the package.'
                ),
            },
        },
        'counts': {
            'available': 1,
            'not_configured': 4,
            'not_tested': 1,
        },
        'http_client_available': HTTPX_AVAILABLE,
    }


__all__ = [
    'CALENDAR_READONLY',
    'DENIED_SCOPES',
    'DRIVE_READONLY',
    'GMAIL_COMPOSE',
    'GOOGLE_AUTHORISATION_ENDPOINT',
    'GOOGLE_TOKEN_ENDPOINT',
    'HTTPX_AVAILABLE',
    'LOOPBACK_HOST',
    'LOOPBACK_REDIRECT_PATH',
    'REFRESH_MARGIN_SECONDS',
    'SERVICE_SCOPES',
    'TASKS_READONLY',
    'AuthorizationOutcome',
    'AuthorizationRequest',
    'CalendarBriefingSource',
    'CalendarTransport',
    'CredentialStore',
    'DriveTransport',
    'GmailDraftsTransport',
    'GoogleApiClient',
    'GoogleApiTransport',
    'GoogleOAuthClient',
    'GoogleTokenProvider',
    'GoogleTransports',
    'InMemoryCredentialStore',
    'IntegrationBriefingItem',
    'JsonCredentialStore',
    'LoopbackRedirectListener',
    'NewsHttpTransport',
    'RedirectCallback',
    'SecretScrubber',
    'ServiceBudget',
    'StoredToken',
    'TasksBriefingSource',
    'TasksTransport',
    'TransportError',
    'WeatherHttpTransport',
    'build_google_transports',
    'build_integration_registry',
    'capability_report',
    'code_challenge_for',
    'condition_for',
    'is_transmission_scope',
    'new_code_verifier',
    'parse_feed',
    'parse_rfc822',
    'parse_redirect_request',
    'redact_url',
    'resolve_scopes',
    'sync_external_schedule',
    'validate_scopes',
]
