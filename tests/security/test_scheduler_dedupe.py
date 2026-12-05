"""Scheduler deduplication: a reminder is delivered once, even across a restart."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.scheduler.models import DeliveryStatus, ScheduleKind, ScheduleStatus
from jarvis.scheduler.service import RecordingNotifier, Scheduler
from jarvis.storage.db import Database

NOW = 1_700_000_000.0


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / 'state.sqlite3'


def open_scheduler(db_path: Path, notifier=None) -> tuple[Scheduler, Database]:
    database = Database(db_path)
    scheduler = Scheduler(
        database,
        notifier=notifier if notifier is not None else RecordingNotifier(),
        clock=lambda: NOW,
        owner_id='owner-a',
    )
    return scheduler, database


def test_a_reminder_is_not_delivered_again_after_a_restart(db_path: Path):
    scheduler, database = open_scheduler(db_path)
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)
    first = scheduler.run_due(now=NOW)
    database.close()

    restarted, restarted_db = open_scheduler(db_path)
    second = restarted.run_due(now=NOW)

    assert first.delivered == 1
    assert second.delivered == 0
    assert len(restarted.notifier.notifications) == 0
    restarted_db.close()


def test_the_delivery_key_is_unique_in_the_database(db_path: Path):
    scheduler, database = open_scheduler(db_path)
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)
    scheduler.run_due(now=NOW)

    rows = database.query('SELECT delivery_key, COUNT(*) AS total FROM scheduler_deliveries GROUP BY delivery_key')

    assert len(rows) == 1
    assert rows[0]['total'] == 1
    database.close()


def test_a_delivery_that_was_claimed_but_not_confirmed_is_never_repeated(db_path: Path):
    scheduler, database = open_scheduler(db_path)
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)
    item = scheduler.items()[0]

    # Simulate a process that claimed the delivery and died before confirming it.
    claimed = scheduler.store.claim_delivery(
        f'{item.schedule_id}:{int(item.due_at)}',
        schedule_id=item.schedule_id,
        scheduled_at=item.due_at,
        ts=NOW,
    )
    assert claimed is True
    database.close()

    restarted, restarted_db = open_scheduler(db_path)
    report = restarted.run_due(now=NOW)

    assert report.delivered == 0
    assert len(restarted.notifier.notifications) == 0
    assert len(restarted.uncertain_deliveries()) == 1
    assert restarted.items()[0].status is ScheduleStatus.UNCERTAIN
    restarted_db.close()


def test_an_uncertain_delivery_is_left_to_the_owner(db_path: Path):
    scheduler, database = open_scheduler(db_path)
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)
    item = scheduler.items()[0]
    scheduler.store.claim_delivery(
        f'{item.schedule_id}:{int(item.due_at)}',
        schedule_id=item.schedule_id,
        scheduled_at=item.due_at,
        ts=NOW,
    )
    database.close()

    restarted, restarted_db = open_scheduler(db_path)
    restarted.run_due(now=NOW)
    delivery = restarted.uncertain_deliveries()[0]

    restarted.acknowledge(delivery.delivery_key, owner_id='owner-a')

    assert restarted.uncertain_deliveries() == []
    assert restarted.items()[0].status is ScheduleStatus.SKIPPED
    restarted_db.close()


def test_an_appointment_notification_is_not_duplicated_after_a_restart(db_path: Path):
    scheduler, database = open_scheduler(db_path)
    scheduler.schedule_appointment(external_id='evt-1', title='Dentist', start_at=NOW)
    scheduler.run_due(now=NOW)
    database.close()

    restarted, restarted_db = open_scheduler(db_path)
    report = restarted.run_due(now=NOW)

    assert report.delivered == 0
    assert len(restarted.notifier.notifications) == 0
    restarted_db.close()


def test_the_same_appointment_scheduled_again_does_not_notify_twice(db_path: Path):
    scheduler, database = open_scheduler(db_path)
    scheduler.schedule_appointment(external_id='evt-1', title='Dentist', start_at=NOW)

    scheduler.run_due(now=NOW)
    scheduler.schedule_appointment(external_id='evt-1', title='Dentist', start_at=NOW)
    report = scheduler.run_due(now=NOW)

    assert report.delivered == 0
    assert len(scheduler.notifier.notifications) == 1
    database.close()


def test_the_delivery_history_survives_the_restart(db_path: Path):
    scheduler, database = open_scheduler(db_path)
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Take the medicine', due_at=NOW)
    scheduler.run_due(now=NOW)
    database.close()

    restarted, restarted_db = open_scheduler(db_path)
    deliveries = restarted.store.deliveries()

    assert len(deliveries) == 1
    assert deliveries[0].status is DeliveryStatus.DELIVERED
    restarted_db.close()
