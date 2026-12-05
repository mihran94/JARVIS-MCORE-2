"""The briefing sources of the real calendar and task integrations.

The morning briefing is composed from sources. These two sources read the owner's
calendar and task list through the integrations, so the briefing shows the real
appointments and deadlines instead of an empty section.

The item shape is the one the scheduler's briefing expects. The scheduler is not
imported here: the protocol of a briefing source is structural, so an integration
can satisfy it without a dependency on the scheduler.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class IntegrationBriefingItem:
    """One line of a briefing section."""

    text: str
    reference: str | None = None
    source: str = ''
    at: float | None = None


class ScheduleSink(Protocol):
    """The part of the scheduler a sync writes to.

    The scheduler is not imported: the shape is all that is needed.
    """

    def schedule_appointment(self, **kwargs: Any) -> Any: ...

    def schedule_deadline(self, **kwargs: Any) -> Any: ...


def _section_status(capability: Any) -> str:
    """The briefing label of an integration status."""
    return str(getattr(capability, 'status', 'unavailable'))


class _IntegrationBriefingSource:
    """The shared shape of the integration briefing sources."""

    name = 'integration'
    section = 'integration'

    def __init__(self, client: Any, *, limit: int = 20):
        self.client = client
        self.limit = limit

    def status(self) -> str:
        """The honest status of the integration behind this source."""
        return _section_status(self.client.capability())

    def items(self, *, now: float, timezone: str) -> list[IntegrationBriefingItem]:
        """The items of this source. A source that cannot read stays empty."""
        return []


class CalendarBriefingSource(_IntegrationBriefingSource):
    """The appointments of the owner, taken from the calendar integration."""

    name = 'google_calendar'
    section = 'calendar'

    def __init__(self, client: Any, *, horizon_seconds: float = 86_400, limit: int = 20):
        super().__init__(client, limit=limit)
        self.horizon_seconds = horizon_seconds

    def items(self, *, now: float, timezone: str) -> list[IntegrationBriefingItem]:
        """The appointments inside the horizon."""
        result = self.client.upcoming(now=now, horizon_seconds=self.horizon_seconds, limit=self.limit)
        if not result.ok:
            return []
        return [
            IntegrationBriefingItem(
                text=f'{event.start_at:.0f} {event.summary}'.strip(),
                reference=event.event_id,
                source=self.name,
                at=event.start_at,
            )
            for event in result.items()
        ]


class TasksBriefingSource(_IntegrationBriefingSource):
    """The deadlines of the owner, taken from the task integration."""

    name = 'google_tasks'
    section = 'tasks'

    def __init__(self, client: Any, *, horizon_seconds: float = 86_400, limit: int = 20):
        super().__init__(client, limit=limit)
        self.horizon_seconds = horizon_seconds

    def items(self, *, now: float, timezone: str) -> list[IntegrationBriefingItem]:
        """The deadlines inside the horizon."""
        result = self.client.due_soon(now=now, horizon_seconds=self.horizon_seconds, limit=self.limit)
        if not result.ok:
            return []
        return [
            IntegrationBriefingItem(
                text=f'{task.due_at:.0f} {task.title}'.strip(),
                reference=task.task_id,
                source=self.name,
                at=task.due_at,
            )
            for task in result.items()
            if task.due_at is not None
        ]


def sync_external_schedule(
    scheduler: ScheduleSink,
    *,
    calendar_client: Any | None = None,
    tasks_client: Any | None = None,
    now: float,
    horizon_seconds: float = 86_400,
) -> dict[str, int]:
    """Write the real calendar and task sources into the scheduler.

    A calendar event becomes an appointment and a task deadline becomes a deadline.
    The external identifier is part of the delivery key of the scheduler, so a
    repeated sync never produces a second notification.
    """
    counts = {'appointments': 0, 'deadlines': 0, 'skipped': 0}
    if calendar_client is not None:
        result = calendar_client.upcoming(now=now, horizon_seconds=horizon_seconds, limit=100)
        if result.ok:
            for event in result.items():
                if event.start_at is None:
                    counts['skipped'] += 1
                    continue
                scheduler.schedule_appointment(
                    external_id=f'gcal:{event.event_id}',
                    title=event.summary or 'Appointment',
                    start_at=event.start_at,
                    timezone=event.timezone or 'UTC',
                    body=event.location or '',
                )
                counts['appointments'] += 1
    if tasks_client is not None:
        result = tasks_client.due_soon(now=now, horizon_seconds=horizon_seconds, limit=100)
        if result.ok:
            for task in result.items():
                if task.due_at is None:
                    counts['skipped'] += 1
                    continue
                scheduler.schedule_deadline(
                    external_id=f'gtask:{task.task_id}',
                    title=task.title or 'Task',
                    due_at=task.due_at,
                    timezone='UTC',
                    body=task.notes or '',
                )
                counts['deadlines'] += 1
    return counts


__all__ = [
    'CalendarBriefingSource',
    'IntegrationBriefingItem',
    'ScheduleSink',
    'TasksBriefingSource',
    'sync_external_schedule',
]
