"""The durable scheduler service.

Reminders, alarms and notifications are stored in SQLite and delivered by a due
window. The delivery is claimed with a unique key before the notification happens,
so a restart can never produce a second delivery of the same reminder.

A notification that fails, or that was interrupted between the claim and the
delivery, is reported as uncertain and is never retried automatically: the owner
decides. That is the same rule the task broker uses for uncertain effects.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from ..audit.log import AuditLog
from ..core.clock import now as clock_now
from ..core.errors import InvalidState, Refused, UnsafePath
from ..core.ids import new_id
from ..storage.db import Database
from . import schema
from .models import (
    Delivery,
    DeliveryStatus,
    Recurrence,
    RunReport,
    ScheduleItem,
    ScheduleKind,
    ScheduleStatus,
)
from .quiet_hours import QuietHoursStore
from .store import SchedulerStore
from .timezones import local_to_epoch, next_anchored_occurrence, next_occurrence


class DepartureProvider(Protocol):
    """A source of travel-time estimates.

    There is no such source in this repository, so departure reminders are reported
    as unavailable rather than guessed.
    """

    def available(self) -> bool: ...

    def eta(self, *, origin: str, destination: str, depart_at: float) -> float | None: ...


class RecordingNotifier:
    """Default notifier. It records the reminder and touches no external service."""

    def __init__(self) -> None:
        self.notifications: list[ScheduleItem] = []

    def __call__(self, item: ScheduleItem) -> None:
        self.notifications.append(item)


class Scheduler:
    """Durable scheduling of alarms, reminders and notifications."""

    def __init__(
        self,
        db: Database,
        *,
        store: SchedulerStore | None = None,
        audit: AuditLog | None = None,
        notifier: Callable[[ScheduleItem], None] | None = None,
        departure_provider: DepartureProvider | None = None,
        clock: Callable[[], float] = clock_now,
        owner_id: str = 'local-owner',
        quiet_hours: QuietHoursStore | None = None,
    ):
        schema.apply(db.conn)
        self.db = db
        self.store = store if store is not None else SchedulerStore(db, clock=clock)
        self.audit = audit
        self.notifier = notifier if notifier is not None else RecordingNotifier()
        self.departure_provider = departure_provider
        self.clock = clock
        self.owner_id = owner_id
        self.quiet_hours = quiet_hours

    # ---------------------------------------------------------------- scheduling
    def schedule(
        self,
        *,
        kind: ScheduleKind,
        title: str,
        due_at: float,
        body: str = '',
        timezone: str = 'UTC',
        recurrence: Recurrence = Recurrence.NONE,
        metadata: dict[str, Any] | None = None,
        source: str = 'owner',
        delivery_key: str | None = None,
        ts: float | None = None,
    ) -> ScheduleItem:
        """Store one scheduled item."""
        if not title or not title.strip():
            raise Refused('A scheduled item needs a title', code='empty_schedule_title')
        stamp = self.clock() if ts is None else ts
        item = ScheduleItem(
            schedule_id=new_id('sch'),
            kind=kind,
            title=title.strip(),
            body=body,
            due_at=due_at,
            timezone=timezone,
            recurrence=recurrence,
            status=ScheduleStatus.SCHEDULED,
            created_at=stamp,
            updated_at=stamp,
            delivery_key=delivery_key,
            source=source,
            metadata=dict(metadata or {}),
        )
        self.store.insert(item)
        self._audit('scheduler.scheduled', item)
        return item

    def schedule_local(
        self,
        *,
        kind: ScheduleKind,
        title: str,
        year: int,
        month: int,
        day: int,
        hour: int,
        minute: int,
        timezone: str,
        body: str = '',
        recurrence: Recurrence = Recurrence.NONE,
        metadata: dict[str, Any] | None = None,
        ts: float | None = None,
    ) -> ScheduleItem:
        """Store an item entered as a local wall-clock time."""
        due_at = local_to_epoch(year, month, day, hour, minute, timezone)
        return self.schedule(
            kind=kind,
            title=title,
            due_at=due_at,
            body=body,
            timezone=timezone,
            recurrence=recurrence,
            metadata=metadata,
            ts=ts,
        )

    def schedule_appointment(
        self,
        *,
        external_id: str,
        title: str,
        start_at: float,
        timezone: str = 'UTC',
        body: str = '',
        metadata: dict[str, Any] | None = None,
        ts: float | None = None,
    ) -> ScheduleItem:
        """Schedule a notification for an appointment from an external source.

        The delivery key is derived from the external identifier, so the same
        appointment cannot be notified twice, even after a restart.
        """
        key = f'appointment:{external_id}'
        existing = self.store.find_by_delivery_key(key)
        if existing is not None:
            return existing
        return self.schedule(
            kind=ScheduleKind.APPOINTMENT,
            title=title,
            due_at=start_at,
            body=body,
            timezone=timezone,
            delivery_key=key,
            source='external',
            metadata=metadata,
            ts=ts,
        )

    def schedule_deadline(
        self,
        *,
        external_id: str,
        title: str,
        due_at: float,
        timezone: str = 'UTC',
        body: str = '',
        metadata: dict[str, Any] | None = None,
        ts: float | None = None,
    ) -> ScheduleItem:
        """Schedule a notification for a task deadline from an external source."""
        key = f'deadline:{external_id}'
        existing = self.store.find_by_delivery_key(key)
        if existing is not None:
            return existing
        return self.schedule(
            kind=ScheduleKind.DEADLINE,
            title=title,
            due_at=due_at,
            body=body,
            timezone=timezone,
            delivery_key=key,
            source='external',
            metadata=metadata,
            ts=ts,
        )

    def schedule_departure(
        self,
        *,
        origin: str,
        destination: str,
        depart_at: float,
        title: str,
        timezone: str = 'UTC',
        body: str = '',
        ts: float | None = None,
    ) -> ScheduleItem:
        """Schedule a departure reminder.

        Needs a travel-time provider. Without one the request is refused instead of
        being answered with a guessed arrival time.
        """
        provider = self.departure_provider
        if provider is None or not provider.available():
            raise Refused(
                'No departure data provider is configured', code='departure_provider_unavailable'
            )
        eta = provider.eta(origin=origin, destination=destination, depart_at=depart_at)
        if eta is None:
            raise Refused(
                'The departure provider could not compute a travel time',
                code='departure_eta_unavailable',
            )
        return self.schedule(
            kind=ScheduleKind.DEPARTURE,
            title=title,
            due_at=eta,
            body=body,
            timezone=timezone,
            metadata={'origin': origin, 'destination': destination, 'depart_at': depart_at},
            ts=ts,
        )

    def cancel(self, schedule_id: str, *, ts: float | None = None) -> ScheduleItem:
        """Cancel a scheduled item. A cancelled item is never delivered."""
        stamp = self.clock() if ts is None else ts
        item = self.store.update(schedule_id, ts=stamp, status=ScheduleStatus.CANCELLED.value)
        self._audit('scheduler.cancelled', item)
        return item

    def mark_local_occurrence_seen(self, item: ScheduleItem, *, expected_due: float, ts: float) -> ScheduleItem:
        """Acknowledge one reviewed HUD occurrence without delivering or cancelling the series."""
        if (item.source != 'owner' or item.kind is not ScheduleKind.REMINDER
                or item.metadata.get('hud_only') is not True):
            raise Refused('Only a repeating local reminder can be marked seen.')
        if item.status is not ScheduleStatus.SCHEDULED or item.due_at != expected_due or item.due_at > ts:
            raise InvalidState('This reminder occurrence is no longer due.')
        anchor_at = item.metadata.get('anchor_at')
        if type(anchor_at) not in (float, int):
            raise InvalidState('This reminder has no wall-clock anchor.')
        due = next_anchored_occurrence(anchor_at, item.recurrence, item.timezone, after=ts)
        moved = self.store.update(item.schedule_id, ts=ts, due_at=due)
        self._audit('scheduler.local_occurrence_seen', moved, {'seen_due_at': item.due_at})
        return moved

    # ------------------------------------------------------------------ delivery
    def due(self, *, now: float | None = None) -> list[ScheduleItem]:
        """The items that are due at the given instant."""
        stamp = self.clock() if now is None else now
        return self.store.due(now=stamp)

    def run_due(self, *, now: float | None = None) -> RunReport:
        """Deliver everything that is due.

        Each delivery is claimed with a unique key first, so running this twice, or
        running it again after a restart, never delivers the same reminder twice.
        """
        stamp = self.clock() if now is None else now
        report = RunReport()
        recovered = self.recover_pending(ts=stamp)
        report.uncertain += recovered
        for item in self.store.due(now=stamp):
            if item.kind is ScheduleKind.REMINDER and item.metadata.get('hud_only') is True:
                continue  # These occurrences are advanced only by explicit HUD acknowledgement.
            report.scanned += 1
            key = item.delivery_key or f'{item.schedule_id}:{int(item.due_at)}'
            claimed = self.store.claim_delivery(
                key, schedule_id=item.schedule_id, scheduled_at=item.due_at, ts=stamp
            )
            if not claimed:
                self.store.update(
                    item.schedule_id, ts=stamp, status=ScheduleStatus.FIRED.value, fired_at=item.due_at
                )
                self.store.mark_suppressed(key, ts=stamp, detail='already delivered')
                report.suppressed += 1
                continue
            if self._quiet_suppresses(item, stamp):
                # This is not a delayed notification. Retire this occurrence so
                # a proactive cue due overnight cannot replay after quiet ends.
                if item.recurrence is Recurrence.NONE:
                    self.store.update(item.schedule_id, ts=stamp, status=ScheduleStatus.SKIPPED.value)
                else:
                    self._advance(item, ts=stamp)
                self.store.mark_suppressed(key, ts=stamp, detail='quiet hours')
                self._audit('scheduler.quiet_suppressed', item, {'delivery_key': key})
                report.suppressed += 1
                report.deliveries.append(self.store.get_delivery(key))
                continue
            try:
                self.notifier(item)
            except Exception as exc:  # noqa: BLE001 - a failed notification may have happened
                detail = f'{type(exc).__name__}: {exc}'
                self.store.mark_uncertain(key, ts=stamp, detail=detail)
                self.store.update(item.schedule_id, ts=stamp, status=ScheduleStatus.UNCERTAIN.value)
                self._audit('scheduler.uncertain', item, {'detail': detail})
                report.uncertain += 1
                report.deliveries.append(self.store.get_delivery(key))
                continue
            self.store.mark_delivered(key, ts=stamp)
            report.delivered += 1
            report.deliveries.append(self.store.get_delivery(key))
            self._advance(item, ts=stamp)
        return report

    def _quiet_suppresses(self, item: ScheduleItem, stamp: float) -> bool:
        # Exact owner-scheduled reminders, alarms and appointments must retain
        # their normal handling, even if coincident with the quiet window.
        if (self.quiet_hours is None or item.kind is not ScheduleKind.NOTIFICATION
                or item.source != 'proactive' or item.metadata.get('respect_quiet_hours') is not True):
            return False
        try:
            return self.quiet_hours.covers(item.due_at, stamp)
        except (OSError, UnsafePath):
            # If settings cannot be read safely, don't surprise the owner with
            # an unsolicited cue. This never changes explicit reminders.
            return True

    def _advance(self, item: ScheduleItem, *, ts: float) -> None:
        """Move a delivered item to its next occurrence, or close it."""
        if item.recurrence is Recurrence.NONE:
            self.store.update(
                item.schedule_id, ts=ts, status=ScheduleStatus.FIRED.value, fired_at=item.due_at
            )
            return
        following = next_occurrence(item.due_at, item.recurrence, item.timezone)
        if following is None:
            self.store.update(
                item.schedule_id, ts=ts, status=ScheduleStatus.FIRED.value, fired_at=item.due_at
            )
            return
        self.store.update(
            item.schedule_id,
            ts=ts,
            due_at=following,
            status=ScheduleStatus.SCHEDULED.value,
            fired_at=None,
            delivery_key=None,
        )

    def recover_pending(self, *, ts: float | None = None) -> int:
        """Turn deliveries that were claimed but never confirmed into uncertain ones.

        This is the restart path: a process that died between the claim and the
        delivery must not cause a second delivery. Returns how many were recovered.
        """
        stamp = self.clock() if ts is None else ts
        pending = self.store.pending_deliveries()
        for delivery in pending:
            self.store.mark_uncertain(
                delivery.delivery_key,
                ts=stamp,
                detail='interrupted before the delivery was confirmed',
            )
            item = self.store.find(delivery.schedule_id)
            if item is not None and item.status is ScheduleStatus.SCHEDULED:
                self.store.update(item.schedule_id, ts=stamp, status=ScheduleStatus.UNCERTAIN.value)
            self._audit(
                'scheduler.recovered', item, {'delivery_key': delivery.delivery_key}
            )
        return len(pending)

    def uncertain_deliveries(self) -> list[Delivery]:
        """Deliveries the owner still has to reconcile."""
        return self.store.deliveries(status=DeliveryStatus.UNCERTAIN)

    def acknowledge(self, delivery_key: str, *, owner_id: str | None = None, ts: float | None = None) -> None:
        """The owner confirms an uncertain delivery. It is never re-delivered."""
        if not owner_id:
            raise Refused(
                'Acknowledging a delivery needs an owner identity', code='delivery_ack_requires_owner'
            )
        delivery = self.store.get_delivery(delivery_key)
        if delivery is None:
            raise Refused(f'Unknown delivery: {delivery_key!r}', code='unknown_delivery')
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE scheduler_deliveries SET status = ?, detail = ? WHERE delivery_key = ?',
                (DeliveryStatus.SUPPRESSED.value, f'acknowledged by {owner_id}', delivery_key),
            )
        item = self.store.find(delivery.schedule_id)
        if item is not None:
            self.store.update(item.schedule_id, ts=stamp, status=ScheduleStatus.SKIPPED.value)
        self._audit('scheduler.acknowledged', item, {'delivery_key': delivery_key, 'owner_id': owner_id})

    # -------------------------------------------------------------------- report
    def items(self, **kwargs: Any) -> list[ScheduleItem]:
        """Scheduled items. See SchedulerStore.list_items."""
        return self.store.list_items(**kwargs)

    def capability_report(self) -> dict:
        """Honest status of the scheduler."""
        counts = self.store.counts()
        departure_status = 'unavailable'
        departure_detail = 'No travel-time provider is configured, so no departure time can be computed.'
        if self.departure_provider is not None and self.departure_provider.available():
            departure_status = 'partial'
            departure_detail = 'Departure reminders use the configured travel-time provider.'
        return {
            'package': 'scheduler',
            'phase': 'phase4',
            'capabilities': {
                'alarms': {'status': 'available', 'detail': 'One-shot or recurring alarms in UTC.'},
                'reminders': {
                    'status': 'available',
                    'detail': 'Durable reminders delivered at most once, even across a restart.',
                },
                'notifications': {'status': 'available', 'detail': 'General notifications.'},
                'appointment_notifications': {
                    'status': 'available',
                    'detail': 'Deduplicated by the external appointment identifier.',
                },
                'deadline_notifications': {
                    'status': 'available',
                    'detail': 'Deduplicated by the external task identifier.',
                },
                'departure_reminders': {'status': departure_status, 'detail': departure_detail},
                'durable_restart': {
                    'status': 'available',
                    'detail': 'State lives in SQLite, so a restart resumes the same schedule.',
                },
                'delivery_deduplication': {
                    'status': 'available',
                    'detail': 'A unique delivery key is claimed before the notification happens.',
                },
                'timezone_and_dst': {
                    'status': 'available',
                    'detail': 'Local wall-clock times are converted once and re-anchored per recurrence.',
                },
                'morning_briefing': {
                    'status': 'available',
                    'detail': 'Composed from the sources that are available; missing ones are named.',
                },
            },
            'counts': counts,
        }

    def _audit(self, event: str, item: ScheduleItem | None, metadata: dict[str, Any] | None = None) -> None:
        if self.audit is None:
            return
        self.audit.append(
            event=event,
            actor=self.owner_id,
            metadata={
                'schedule_id': item.schedule_id if item else None,
                'kind': item.kind.value if item else None,
                **(metadata or {}),
            },
        )


def build_scheduler(
    db: Database,
    *,
    audit: AuditLog | None = None,
    notifier: Callable[[ScheduleItem], None] | None = None,
    departure_provider: DepartureProvider | None = None,
    clock: Callable[[], float] = clock_now,
    owner_id: str = 'local-owner',
    quiet_hours: QuietHoursStore | None = None,
) -> Scheduler:
    """Build the scheduler and apply its schema. The only wiring entry point."""
    return Scheduler(
        db,
        audit=audit,
        notifier=notifier,
        departure_provider=departure_provider,
        clock=clock,
        owner_id=owner_id,
        quiet_hours=quiet_hours,
    )


__all__ = [
    'DepartureProvider',
    'RecordingNotifier',
    'Scheduler',
    'build_scheduler',
]
