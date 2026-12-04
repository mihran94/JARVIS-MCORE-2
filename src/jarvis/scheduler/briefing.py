"""The daily morning briefing.

A briefing is composed from whatever sources are actually available. A source that
is not configured is named in the briefing instead of being replaced by invented
content, so the owner can tell the difference between "nothing happened" and "I do
not know".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .models import ScheduleKind, ScheduleStatus
from .timezones import format_local

#: Status values a section may carry.
SECTION_AVAILABLE = 'available'
SECTION_EMPTY = 'empty'
SECTION_NOT_CONFIGURED = 'not_configured'
SECTION_UNAVAILABLE = 'unavailable'


@dataclass(frozen=True)
class BriefingItem:
    """One line of a briefing section."""

    text: str
    reference: str | None = None
    source: str = ''
    at: float | None = None


@dataclass(frozen=True)
class BriefingSection:
    """One named part of the briefing."""

    name: str
    status: str
    items: tuple[BriefingItem, ...] = ()
    detail: str = ''


@dataclass(frozen=True)
class Briefing:
    """The assembled briefing."""

    generated_at: float
    timezone: str
    title: str
    sections: tuple[BriefingSection, ...] = ()
    text: str = ''

    def section(self, name: str) -> BriefingSection | None:
        """One section by name."""
        for section in self.sections:
            if section.name == name:
                return section
        return None

    def as_dict(self) -> dict[str, Any]:
        """A serialisable view for the API."""
        return {
            'generated_at': self.generated_at,
            'timezone': self.timezone,
            'title': self.title,
            'text': self.text,
            'sections': [
                {
                    'name': section.name,
                    'status': section.status,
                    'detail': section.detail,
                    'items': [
                        {
                            'text': item.text,
                            'reference': item.reference,
                            'source': item.source,
                            'at': item.at,
                        }
                        for item in section.items
                    ],
                }
                for section in self.sections
            ],
        }


class BriefingSource(Protocol):
    """Something the briefing can be built from.

    The protocol is structural, so an integration in another package can satisfy it
    without importing the scheduler.
    """

    name: str
    section: str

    def status(self) -> str: ...

    def items(self, *, now: float, timezone: str) -> list[BriefingItem]: ...


@dataclass
class CallableBriefingSource:
    """A source built from two callables. Used to plug in an integration."""

    name: str
    section: str
    fetch: Any
    status_fn: Any = None

    def status(self) -> str:
        """The status of the underlying source."""
        if self.status_fn is None:
            return SECTION_AVAILABLE
        return str(self.status_fn())

    def items(self, *, now: float, timezone: str) -> list[BriefingItem]:
        """The items of the underlying source."""
        result = self.fetch(now=now, timezone=timezone)
        return list(result or [])


class SchedulerBriefingSource:
    """Appointments and reminders from the durable scheduler."""

    def __init__(self, scheduler, *, section: str = 'schedule', kinds: tuple[ScheduleKind, ...] = ()):
        self.scheduler = scheduler
        self.name = 'scheduler'
        self.section = section
        self.kinds = kinds

    def status(self) -> str:
        """The scheduler is always available once it has been opened."""
        return SECTION_AVAILABLE

    def items(self, *, now: float, timezone: str) -> list[BriefingItem]:
        """Every scheduled item that is still pending."""
        result: list[BriefingItem] = []
        for item in self.scheduler.items(limit=200):
            if self.kinds and item.kind not in self.kinds:
                continue
            if item.status not in (ScheduleStatus.SCHEDULED, ScheduleStatus.FIRED):
                continue
            result.append(
                BriefingItem(
                    text=f'{format_local(item.due_at, timezone)} - {item.title}',
                    reference=item.schedule_id,
                    source=self.name,
                    at=item.due_at,
                )
            )
        return result


def compose_briefing(
    sources: list[BriefingSource],
    *,
    now: float,
    timezone: str = 'UTC',
    title: str = 'Morning briefing',
) -> Briefing:
    """Compose the briefing from the available sources."""
    sections: list[BriefingSection] = []
    for source in sources:
        status = source.status()
        try:
            items = tuple(source.items(now=now, timezone=timezone))
        except Exception as exc:  # noqa: BLE001 - a broken source must not break the briefing
            sections.append(
                BriefingSection(
                    name=source.section,
                    status=SECTION_UNAVAILABLE,
                    detail=f'{type(exc).__name__}: {exc}',
                )
            )
            continue
        section_status = SECTION_AVAILABLE if items else (status if status != SECTION_AVAILABLE else SECTION_EMPTY)
        sections.append(
            BriefingSection(name=source.section, status=section_status, items=items)
        )

    lines: list[str] = [f'{title} - {format_local(now, timezone, fmt="%A %d %B %Y")} ({timezone})', '']
    for section in sections:
        lines.append(f'## {section.name}')
        if section.items:
            for item in section.items:
                lines.append(f'- {item.text}')
        elif section.status == SECTION_EMPTY:
            lines.append('- nothing scheduled')
        else:
            lines.append(f'- {section.status}' + (f' ({section.detail})' if section.detail else ''))
        lines.append('')

    return Briefing(
        generated_at=now,
        timezone=timezone,
        title=title,
        sections=tuple(sections),
        text='\n'.join(lines).strip(),
    )


__all__ = [
    'Briefing',
    'BriefingItem',
    'BriefingSection',
    'BriefingSource',
    'CallableBriefingSource',
    'SECTION_AVAILABLE',
    'SECTION_EMPTY',
    'SECTION_NOT_CONFIGURED',
    'SECTION_UNAVAILABLE',
    'SchedulerBriefingSource',
    'compose_briefing',
]
