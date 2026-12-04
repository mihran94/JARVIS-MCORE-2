"""Weather integration.

Disabled by default. The integration needs a configured transport and the owner's
consent for the location before it may ask anything: no location is collected
implicitly, and an unsupported location is reported rather than guessed.

The snapshot carries the observation time, so the HUD can show how fresh the reading
is instead of presenting stale weather as current.
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, ValidationError

from ..core.clock import now as clock_now
from .base import IntegrationCapability, IntegrationResult, IntegrationStatus, ProviderIntegration


class WeatherSnapshot(BaseModel):
    """One weather observation."""

    model_config = ConfigDict(extra='forbid')

    location: str
    observed_at: float
    temperature_c: float | None = None
    condition: str | None = None
    humidity_percent: int | None = None
    wind_kph: float | None = None
    source: str = 'weather'


class WeatherClient(ProviderIntegration):
    """Current weather for an approved location."""

    name = 'weather'
    scopes = ()

    def __init__(
        self,
        *,
        transport=None,
        enabled: bool = False,
        location_consent: bool = False,
        clock: Callable[[], float] = clock_now,
    ):
        super().__init__(transport=transport, enabled=enabled, clock=clock)
        self.location_consent = location_consent

    def capability(self) -> IntegrationCapability:
        """The honest status, including the location consent."""
        capability = super().capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return capability
        if not self.location_consent:
            return IntegrationCapability(
                name=self.name,
                status=IntegrationStatus.NOT_AUTHORISED,
                reason='location_consent_required',
                scopes=self.scopes,
            )
        return capability

    def current(self, *, location: str) -> IntegrationResult:
        """The current weather for a location."""
        capability = self.capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return self.refusal()
        if not location or not location.strip():
            return IntegrationResult(
                status=IntegrationStatus.NOT_CONFIGURED,
                message='A location is required',
                reason='location_required',
            )
        raw = self.transport.current_weather(location=location)
        try:
            snapshot = WeatherSnapshot.model_validate(raw)
        except ValidationError:
            return IntegrationResult(
                status=IntegrationStatus.UNAVAILABLE,
                message='The weather response could not be read',
                reason='invalid_weather_response',
            )
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=snapshot)


__all__ = ['WeatherClient', 'WeatherSnapshot']
