"""The scheduler service: delivery, deduplication, restart and timezones."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.scheduler.models import Recurrence, ScheduleKind, ScheduleStatus
from jarvis.scheduler.service import RecordingNotifier, Scheduler
from jarvis.scheduler.timezones import local_to_epoch, next_occurrence, to_local
from jarvis.storage.db import Database

NOW = 1_700_000_000.0


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / 'state.sqlite3'


@pytest.fixture
def db(db_path: Path):
    database = Database(db_path)
    yield database
    database.close()


@pytest.fixture
def scheduler(db) -> Scheduler:
    return Scheduler(db, notifier=RecordingNotifier(), clock=lambda: NOW, owner_id='owner-a')


def test_a_reminder_is_delivered_once(scheduler: Scheduler):
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)

    report = scheduler.run_due(now=NOW)

    assert report.delivered == 1
    assert report.suppressed == 0
    assert len(scheduler.notifier.notifications) == 1
    assert scheduler.items()[0].status is ScheduleStatus.FIRED


def test_running_the_due_window_twice_does_not_deliver_twice(scheduler: Scheduler):
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)

    first = scheduler.run_due(now=NOW)
    second = scheduler.run_due(now=NOW)

    assert first.delivered == 1
    assert second.delivered == 0
    assert len(scheduler.notifier.notifications) == 1


def test_a_cancelled_item_is_never_delivered(scheduler: Scheduler):
    item = scheduler.schedule(kind=ScheduleKind.ALARM, title='Wake up', due_at=NOW)

    scheduler.cancel(item.schedule_id)
    report = scheduler.run_due(now=NOW)

    assert report.delivered == 0
    assert scheduler.notifier.notifications == []
    assert scheduler.items()[0].status is ScheduleStatus.CANCELLED


def test_a_recurring_item_moves_to_its_next_occurrence(scheduler: Scheduler):
    scheduler.schedule(
        kind=ScheduleKind.REMINDER,
        title='Stand up',
        due_at=NOW,
        timezone='UTC',
        recurrence=Recurrence.DAILY,
    )

    scheduler.run_due(now=NOW)

    item = scheduler.items()[0]
    assert item.status is ScheduleStatus.SCHEDULED
    assert item.due_at == NOW + 86_400
    assert len(scheduler.notifier.notifications) == 1


def test_an_appointment_is_not_scheduled_twice(scheduler: Scheduler):
    first = scheduler.schedule_appointment(
        external_id='evt-1', title='Dentist', start_at=NOW + 60
    )
    second = scheduler.schedule_appointment(
        external_id='evt-1', title='Dentist', start_at=NOW + 60
    )

    assert first.schedule_id == second.schedule_id
    assert len(scheduler.items()) == 1


def test_a_deadline_is_not_scheduled_twice(scheduler: Scheduler):
    first = scheduler.schedule_deadline(external_id='task-1', title='Report', due_at=NOW + 60)
    second = scheduler.schedule_deadline(external_id='task-1', title='Report', due_at=NOW + 60)

    assert first.schedule_id == second.schedule_id
    assert len(scheduler.items()) == 1


def test_a_departure_reminder_needs_a_travel_time_provider(scheduler: Scheduler):
    with pytest.raises(Refused) as caught:
        scheduler.schedule_departure(
            origin='home', destination='office', depart_at=NOW, title='Leave'
        )
    assert caught.value.code == 'departure_provider_unavailable'


def test_a_departure_reminder_is_scheduled_when_a_provider_exists(db):
    class Provider:
        def available(self) -> bool:
            return True

        def eta(self, *, origin: str, destination: str, depart_at: float) -> float:
            return depart_at - 1800

    scheduler = Scheduler(db, notifier=RecordingNotifier(), departure_provider=Provider(), clock=lambda: NOW)

    item = scheduler.schedule_departure(
        origin='home', destination='office', depart_at=NOW, title='Leave now'
    )

    assert item.kind is ScheduleKind.DEPARTURE
    assert item.due_at == NOW - 1800


def test_a_failing_notification_is_reported_as_uncertain(db):
    def failing(item) -> None:
        raise RuntimeError('the speaker was busy')

    scheduler = Scheduler(db, notifier=failing, clock=lambda: NOW)
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)

    report = scheduler.run_due(now=NOW)

    assert report.uncertain == 1
    assert report.delivered == 0
    assert scheduler.items()[0].status is ScheduleStatus.UNCERTAIN
    assert len(scheduler.uncertain_deliveries()) == 1


def test_an_uncertain_delivery_can_be_acknowledged_by_the_owner(scheduler: Scheduler):
    def failing(item) -> None:
        raise RuntimeError('the speaker was busy')

    scheduler.notifier = failing
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)
    scheduler.run_due(now=NOW)
    delivery = scheduler.uncertain_deliveries()[0]

    scheduler.acknowledge(delivery.delivery_key, owner_id='owner-a')

    assert scheduler.uncertain_deliveries() == []


def test_acknowledging_needs_an_owner(scheduler: Scheduler):
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)
    scheduler.run_due(now=NOW)
    delivery = scheduler.store.deliveries()[0]

    with pytest.raises(Refused) as caught:
        scheduler.acknowledge(delivery.delivery_key)
    assert caught.value.code == 'delivery_ack_requires_owner'


def test_a_local_time_is_converted_to_utc():
    due_at = local_to_epoch(2026, 12, 4, 9, 0, 'Asia/Kolkata')

    # 09:00 in Asia/Kolkata is 03:30 UTC.
    assert due_at == 1_796_355_000.0


def test_a_local_time_in_the_spring_forward_gap_is_moved_to_a_valid_instant():
    # 02:30 on 8 March 2026 does not exist in New York: the clocks jump to 03:00.
    due_at = local_to_epoch(2026, 3, 8, 2, 30, 'America/New_York')

    local = to_local(due_at, 'America/New_York')
    assert (local.hour, local.minute) == (3, 30)


def test_a_recurrence_keeps_the_local_wall_clock_time_across_a_dst_change():
    first = local_to_epoch(2026, 3, 7, 9, 0, 'America/New_York')

    following = next_occurrence(first, Recurrence.DAILY, 'America/New_York')

    assert following is not None
    assert to_local(following, 'America/New_York').hour == 9


def test_an_unknown_timezone_is_refused():
    with pytest.raises(Refused) as caught:
        local_to_epoch(2026, 12, 4, 9, 0, 'Mars/Olympus')
    assert caught.value.code == 'unknown_timezone'


def test_the_capability_report_is_honest(scheduler: Scheduler):
    report = scheduler.capability_report()

    assert report['package'] == 'scheduler'
    assert report['capabilities']['departure_reminders']['status'] == 'unavailable'
    assert report['capabilities']['delivery_deduplication']['status'] == 'available'
