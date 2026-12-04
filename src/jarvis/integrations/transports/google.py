"""The transport behind the four Google integrations.

It satisfies the same contract as the fixture: the calendar integration calls
list_calendar_events, the task integration calls list_tasks, the mail integration
calls list_drafts and create_draft, and the Drive integration calls
list_drive_files.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .calendar import CalendarTransport
from .drive import DriveTransport
from .gmail import GmailDraftsTransport
from .tasks import TasksTransport


@dataclass(frozen=True)
class GoogleApiTransport:
    """The Google transport of the integrations."""

    calendar: CalendarTransport
    tasks: TasksTransport
    drive: DriveTransport
    gmail: GmailDraftsTransport

    def list_calendar_events(
        self, *, calendar_id: str = 'primary', time_min: float, time_max: float, limit: int = 50
    ) -> list[dict[str, Any]]:
        """The events inside the window."""
        return self.calendar.list_calendar_events(
            calendar_id=calendar_id,
            time_min=time_min,
            time_max=time_max,
            limit=limit,
        )

    def list_tasks(
        self, *, task_list_id: str = 'primary', due_before: float | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        """The tasks of a list."""
        return self.tasks.list_tasks(
            task_list_id=task_list_id,
            due_before=due_before,
            limit=limit,
        )

    def list_drafts(self, *, limit: int = 25) -> list[dict[str, Any]]:
        """The drafts in the mailbox."""
        return self.gmail.list_drafts(limit=limit)

    def create_draft(self, *, to: str, subject: str, body: str) -> dict[str, Any]:
        """Create a draft. The message stays in the mailbox."""
        return self.gmail.create_draft(to=to, subject=subject, body=body)

    def list_drive_files(self, *, query: str = '', limit: int = 50) -> list[dict[str, Any]]:
        """The files matching a query."""
        return self.drive.list_drive_files(query=query, limit=limit)


__all__ = ['GoogleApiTransport']
