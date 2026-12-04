"""Shared contracts for the external integrations.

Every integration in this package is disabled until the owner authorises it, and it
never reaches a network by itself: it delegates to a transport, and the only
transports that exist here are a fixture and an unavailable stub. When an
integration is not authorised the call returns an honest status instead of pretending
to have data.

No integration can transmit a message. The mail integration creates drafts only, and
the whole package is free of any transmission capability.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from ..core.clock import now as clock_now
from ..core.errors import Refused
from ..core.ids import token_fingerprint


class IntegrationStatus(StrEnum):
    """Honest status of an integration."""

    AVAILABLE = 'available'
    PARTIAL = 'partial'
    DISABLED = 'disabled'
    NOT_AUTHORISED = 'not_authorised'
    NOT_CONFIGURED = 'not_configured'
    NOT_TESTED = 'not_tested'
    UNAVAILABLE = 'unavailable'


@dataclass(frozen=True)
class IntegrationCapability:
    """What one integration can currently do."""

    name: str
    status: IntegrationStatus
    reason: str
    scopes: tuple[str, ...] = ()
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class IntegrationResult:
    """The result of one integration call."""

    status: IntegrationStatus
    data: Any = None
    message: str = ''
    reason: str = ''

    @property
    def ok(self) -> bool:
        """True only when the integration was actually usable."""
        return self.status is IntegrationStatus.AVAILABLE

    def items(self) -> list[Any]:
        """The data as a list, or an empty list when there is none."""
        return list(self.data) if isinstance(self.data, list) else []


@dataclass(frozen=True)
class GoogleCredentials:
    """An authorised Google account.

    Only the fingerprint of the token is kept. The token itself never enters this
    object, the database, a log or an API response.
    """

    account: str
    scopes: tuple[str, ...] = ()
    token_fingerprint: str = ''
    expires_at: float | None = None
    revoked: bool = False

    @classmethod
    def from_token(
        cls,
        *,
        account: str,
        scopes: tuple[str, ...],
        token: str,
        expires_at: float | None = None,
    ) -> GoogleCredentials:
        """Build credentials from a token, keeping only its fingerprint."""
        return cls(
            account=account,
            scopes=tuple(scopes),
            token_fingerprint=token_fingerprint(token),
            expires_at=expires_at,
        )

    def usable(self, now: float) -> bool:
        """True when the authorisation is still valid."""
        if self.revoked:
            return False
        if not self.token_fingerprint:
            return False
        return not (self.expires_at is not None and self.expires_at <= now)

    def refusal_reason(self, now: float) -> str:
        """Why the authorisation cannot be used."""
        if self.revoked:
            return 'google_credentials_revoked'
        if not self.token_fingerprint:
            return 'no_google_credentials'
        if self.expires_at is not None and self.expires_at <= now:
            return 'google_credentials_expired'
        return ''


class GoogleTransport(Protocol):
    """The remote calls an integration needs.

    There is deliberately no method that transmits a message. The mail integration can
    create a draft and nothing else.
    """

    def list_calendar_events(
        self, *, calendar_id: str, time_min: float, time_max: float, limit: int
    ) -> list[dict[str, Any]]: ...

    def list_tasks(self, *, task_list_id: str, due_before: float | None, limit: int) -> list[dict[str, Any]]: ...

    def list_drafts(self, *, limit: int) -> list[dict[str, Any]]: ...

    def create_draft(self, *, to: str, subject: str, body: str) -> dict[str, Any]: ...

    def list_drive_files(self, *, query: str, limit: int) -> list[dict[str, Any]]: ...


class UnavailableGoogleTransport:
    """The default transport. It refuses every call.

    It exists so that an integration can be constructed without a live service and
    still report an honest status instead of failing with an attribute error.
    """

    def _refuse(self, what: str) -> None:
        raise Refused(
            f'Google {what} is not available: no authorised transport is configured',
            code='google_transport_unavailable',
        )

    def list_calendar_events(
        self, *, calendar_id: str, time_min: float, time_max: float, limit: int
    ) -> list[dict[str, Any]]:
        """Refuse: there is no authorised transport."""
        self._refuse('Calendar')

    def list_tasks(self, *, task_list_id: str, due_before: float | None, limit: int) -> list[dict[str, Any]]:
        """Refuse: there is no authorised transport."""
        self._refuse('Tasks')

    def list_drafts(self, *, limit: int) -> list[dict[str, Any]]:
        """Refuse: there is no authorised transport."""
        self._refuse('Drafts')

    def create_draft(self, *, to: str, subject: str, body: str) -> dict[str, Any]:
        """Refuse: there is no authorised transport."""
        self._refuse('Drafts')

    def list_drive_files(self, *, query: str, limit: int) -> list[dict[str, Any]]:
        """Refuse: there is no authorised transport."""
        self._refuse('Drive')


class BaseIntegration:
    """Shared enablement and authorisation logic for every integration."""

    name = 'integration'
    scopes: tuple[str, ...] = ()

    def __init__(
        self,
        *,
        credentials: GoogleCredentials | None = None,
        transport: Any | None = None,
        enabled: bool = False,
        clock: Callable[[], float] = clock_now,
    ):
        self.credentials = credentials
        self.transport = transport
        self.enabled = enabled
        self.clock = clock

    def capability(self) -> IntegrationCapability:
        """The honest status of this integration right now."""
        now = self.clock()
        if not self.enabled:
            return IntegrationCapability(
                name=self.name,
                status=IntegrationStatus.DISABLED,
                reason='integration_disabled_by_default',
                scopes=self.scopes,
            )
        if self.credentials is None:
            return IntegrationCapability(
                name=self.name,
                status=IntegrationStatus.NOT_AUTHORISED,
                reason='no_google_credentials',
                scopes=self.scopes,
            )
        reason = self.credentials.refusal_reason(now)
        if reason:
            return IntegrationCapability(
                name=self.name,
                status=IntegrationStatus.NOT_AUTHORISED,
                reason=reason,
                scopes=self.credentials.scopes,
            )
        if self.transport is None:
            return IntegrationCapability(
                name=self.name,
                status=IntegrationStatus.NOT_CONFIGURED,
                reason='no_transport_configured',
                scopes=self.credentials.scopes,
            )
        return IntegrationCapability(
            name=self.name,
            status=IntegrationStatus.AVAILABLE,
            reason='authorised',
            scopes=self.credentials.scopes,
        )

    def refusal(self) -> IntegrationResult:
        """The result returned when the integration cannot be used."""
        capability = self.capability()
        return IntegrationResult(
            status=capability.status,
            message=capability.reason,
            reason=capability.reason,
        )


class ProviderIntegration:
    """Base for an integration that needs a transport but no Google authorisation.

    Weather and news use this base. They are disabled by default and need a
    configured transport before they can run.
    """

    name = 'integration'
    scopes: tuple[str, ...] = ()

    def __init__(
        self,
        *,
        transport: Any | None = None,
        enabled: bool = False,
        clock: Callable[[], float] = clock_now,
    ):
        self.transport = transport
        self.enabled = enabled
        self.clock = clock

    def capability(self) -> IntegrationCapability:
        """The honest status of this integration right now."""
        if not self.enabled:
            return IntegrationCapability(
                name=self.name,
                status=IntegrationStatus.DISABLED,
                reason='integration_disabled_by_default',
                scopes=self.scopes,
            )
        if self.transport is None:
            return IntegrationCapability(
                name=self.name,
                status=IntegrationStatus.NOT_CONFIGURED,
                reason='no_transport_configured',
                scopes=self.scopes,
            )
        return IntegrationCapability(
            name=self.name,
            status=IntegrationStatus.AVAILABLE,
            reason='configured',
            scopes=self.scopes,
        )

    def refusal(self) -> IntegrationResult:
        """The result returned when the integration cannot be used."""
        capability = self.capability()
        return IntegrationResult(
            status=capability.status,
            message=capability.reason,
            reason=capability.reason,
        )


__all__ = [
    'BaseIntegration',
    'GoogleCredentials',
    'GoogleTransport',
    'IntegrationCapability',
    'IntegrationResult',
    'IntegrationStatus',
    'ProviderIntegration',
    'UnavailableGoogleTransport',
]
