"""The integration registry.

One place that knows which integrations exist and what state each of them is in. The
HUD and the API read the report from here, so a panel can never show a capability as
working when it is not.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .base import BaseIntegration, IntegrationCapability, IntegrationStatus, ProviderIntegration


class IntegrationRegistry:
    """Holds the integrations and reports their honest status."""

    def __init__(self, integrations: Iterable[Any] = ()):
        self._integrations: dict[str, Any] = {}
        for integration in integrations:
            self.register(integration)

    def register(self, integration: Any) -> Any:
        """Add one integration."""
        name = getattr(integration, 'name', None)
        if not name:
            raise ValueError('an integration must have a name')
        if name in self._integrations:
            raise ValueError(f'integration already registered: {name}')
        self._integrations[name] = integration
        return integration

    def get(self, name: str) -> Any:
        """One integration by name."""
        try:
            return self._integrations[name]
        except KeyError:
            raise KeyError(f'unknown integration: {name}') from None

    def names(self) -> list[str]:
        """Every registered integration name."""
        return sorted(self._integrations)

    def integrations(self) -> dict[str, Any]:
        """Every registered integration, keyed by its name."""
        return dict(self._integrations)

    def capabilities(self) -> list[IntegrationCapability]:
        """The current status of every integration."""
        report: list[IntegrationCapability] = []
        for name in self.names():
            integration = self._integrations[name]
            capability = integration.capability()
            report.append(capability)
        return report

    def capability_report(self) -> dict:
        """An honest report for the HUD and the API."""
        capabilities = self.capabilities()
        available = [item for item in capabilities if item.status is IntegrationStatus.AVAILABLE]
        return {
            'package': 'integrations',
            'phase': 'phase4',
            'capabilities': {
                item.name: {
                    'status': item.status.value,
                    'reason': item.reason,
                    'scopes': list(item.scopes),
                }
                for item in capabilities
            },
            'counts': {
                'registered': len(capabilities),
                'available': len(available),
                'disabled': len(
                    [item for item in capabilities if item.status is IntegrationStatus.DISABLED]
                ),
                'not_authorised': len(
                    [
                        item
                        for item in capabilities
                        if item.status is IntegrationStatus.NOT_AUTHORISED
                    ]
                ),
            },
        }


def build_default_registry() -> IntegrationRegistry:
    """The registry with every integration present and every one of them disabled."""
    from .gmail import GmailClient
    from .google_calendar import GoogleCalendarClient
    from .google_drive import GoogleDriveClient
    from .google_tasks import GoogleTasksClient
    from .news import NewsClient
    from .weather import WeatherClient

    return IntegrationRegistry(
        [
            GoogleCalendarClient(),
            GoogleTasksClient(),
            GmailClient(),
            GoogleDriveClient(),
            WeatherClient(),
            NewsClient(),
        ]
    )


def capability_report() -> dict:
    """The status of every integration in its default, disabled state."""
    return build_default_registry().capability_report()


__all__ = [
    'BaseIntegration',
    'IntegrationRegistry',
    'ProviderIntegration',
    'build_default_registry',
    'capability_report',
]
