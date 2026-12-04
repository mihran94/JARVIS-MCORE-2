"""Typed records for the durable scheduler (blueprint section 8, personal assistant).

The scheduler stores when something must happen, not how it is announced. Each item
carries the instant it is due, the timezone it was entered in, and a recurrence rule.
Each delivery carries a key, so the same reminder can never be delivered twice, even
across a restart.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ScheduleKind(StrEnum):
    """What kind of thing is scheduled."""

    ALARM = 'alarm'
    REMINDER = 'reminder'
    NOTIFICATION = 'notification'
    APPOINTMENT = 'appointment'
    DEADLINE = 'deadline'
    DEPARTURE = 'departure'


class ScheduleStatus(StrEnum):
    """Lifecycle of a scheduled item."""

    SCHEDULED = 'scheduled'
    FIRING = 'firing'
    FIRED = 'fired'
    CANCELLED = 'cancelled'
    SKIPPED = 'skipped'
    EXPIRED = 'expired'
    UNCERTAIN = 'uncertain'


class Recurrence(StrEnum):
    """How often an item repeats."""

    NONE = 'none'
    DAILY = 'daily'
    WEEKDAYS = 'weekdays'
    WEEKLY = 'weekly'


class DeliveryStatus(StrEnum):
    """Lifecycle of one delivery attempt."""

    PENDING = 'pending'
    DELIVERED = 'delivered'
    UNCERTAIN = 'uncertain'
    SUPPRESSED = 'suppressed'
    FAILED = 'failed'


@dataclass(frozen=True)
class ScheduleItem:
    """One scheduled item."""

    schedule_id: str
    kind: ScheduleKind
    title: str
    body: str
    due_at: float
    timezone: str
    recurrence: Recurrence
    status: ScheduleStatus
    created_at: float
    updated_at: float
    fired_at: float | None = None
    delivery_key: str | None = None
    source: str = 'owner'
    metadata: dict[str, Any] = field(default_factory=dict)
    version: int = 1

    @property
    def is_pending(self) -> bool:
        return self.status is ScheduleStatus.SCHEDULED


@dataclass(frozen=True)
class Delivery:
    """One delivery attempt, keyed so it can happen at most once."""

    delivery_key: str
    schedule_id: str
    scheduled_at: float
    claimed_at: float
    delivered_at: float | None = None
    status: DeliveryStatus = DeliveryStatus.PENDING
    attempts: int = 1
    detail: str | None = None


@dataclass
class RunReport:
    """What one pass over the due window did."""

    scanned: int = 0
    delivered: int = 0
    suppressed: int = 0
    uncertain: int = 0
    failed: int = 0
    skipped: int = 0
    deliveries: list[Delivery] = field(default_factory=list)

    def as_dict(self) -> dict[str, int]:
        """Counts only, for the HUD."""
        return {
            'scanned': self.scanned,
            'delivered': self.delivered,
            'suppressed': self.suppressed,
            'uncertain': self.uncertain,
            'failed': self.failed,
            'skipped': self.skipped,
        }


__all__ = [
    'Delivery',
    'DeliveryStatus',
    'Recurrence',
    'RunReport',
    'ScheduleItem',
    'ScheduleKind',
    'ScheduleStatus',
]
