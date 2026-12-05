"""Google Calendar integration (read first).

The integration is disabled by default and refuses to run until the owner has
authorised the account and a transport has been configured. It only reads: changing
a calendar is a separate, owner-confirmed action and is not implemented here.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, ValidationError

from .base import BaseIntegration, IntegrationResult, IntegrationStatus


class CalendarEvent(BaseModel):
    """One calendar event."""

    model_config = ConfigDict(extra='forbid')

    event_id: str
    summary: str
    start_at: float
    end_at: float | None = None
    timezone: str = 'UTC'
    location: str | None = None
    description: str | None = None
    source: str = 'google_calendar'


class GoogleCalendarClient(BaseIntegration):
    """Read-only access to the owner's calendar."""

    name = 'google_calendar'
    scopes = ('https://www.googleapis.com/auth/calendar.readonly',)

    def list_events(
        self,
        *,
        time_min: float,
        time_max: float,
        calendar_id: str = 'primary',
        limit: int = 50,
    ) -> IntegrationResult:
        """The events in a window. Returns an honest status when it cannot run."""
        capability = self.capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return self.refusal()
        raw = self.transport.list_calendar_events(
            calendar_id=calendar_id,
            time_min=time_min,
            time_max=time_max,
            limit=limit,
        )
        events: list[CalendarEvent] = []
        for item in raw:
            try:
                events.append(CalendarEvent.model_validate(item))
            except ValidationError:
                continue
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=events)

    def upcoming(self, *, now: float, horizon_seconds: float = 86_400, limit: int = 20) -> IntegrationResult:
        """The events in the next horizon."""
        return self.list_events(
            time_min=now, time_max=now + horizon_seconds, limit=limit
        )


__all__ = ['CalendarEvent', 'GoogleCalendarClient']
