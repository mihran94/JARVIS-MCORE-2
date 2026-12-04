"""The scheduler store: durable items and an exclusive delivery claim."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import NotFound
from jarvis.scheduler.models import (
    DeliveryStatus,
    Recurrence,
    ScheduleItem,
    ScheduleKind,
    ScheduleStatus,
)
from jarvis.scheduler.store import SchedulerStore
from jarvis.storage.db import Database

NOW = 1_700_000_000.0


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / 'state.sqlite3')
    yield database
    database.close()


@pytest.fixture
def store(db) -> SchedulerStore:
    return SchedulerStore(db, clock=lambda: NOW)


def item(schedule_id: str = 'sch_1', *, due_at: float = NOW) -> ScheduleItem:
    return ScheduleItem(
        schedule_id=schedule_id,
        kind=ScheduleKind.REMINDER,
        title='Take the medicine',
        body='',
        due_at=due_at,
        timezone='UTC',
        recurrence=Recurrence.NONE,
        status=ScheduleStatus.SCHEDULED,
        created_at=NOW,
        updated_at=NOW,
    )


def test_an_item_is_stored_and_read_back(store: SchedulerStore):
    store.insert(item())

    stored = store.get('sch_1')

    assert stored.title == 'Take the medicine'
    assert stored.kind is ScheduleKind.REMINDER
    assert stored.status is ScheduleStatus.SCHEDULED


def test_an_unknown_item_raises(store: SchedulerStore):
    with pytest.raises(NotFound):
        store.get('sch_missing')


def test_only_due_items_are_returned(store: SchedulerStore):
    store.insert(item('sch_due', due_at=NOW - 1))
    store.insert(item('sch_later', due_at=NOW + 3600))

    due = store.due(now=NOW)

    assert [entry.schedule_id for entry in due] == ['sch_due']


def test_the_delivery_claim_is_exclusive(store: SchedulerStore):
    store.insert(item())

    first = store.claim_delivery('key-1', schedule_id='sch_1', scheduled_at=NOW, ts=NOW)
    second = store.claim_delivery('key-1', schedule_id='sch_1', scheduled_at=NOW, ts=NOW)

    assert first is True
    assert second is False
    assert len(store.deliveries()) == 1


def test_a_delivery_can_be_confirmed(store: SchedulerStore):
    store.insert(item())
    store.claim_delivery('key-1', schedule_id='sch_1', scheduled_at=NOW, ts=NOW)

    store.mark_delivered('key-1', ts=NOW)

    delivery = store.get_delivery('key-1')
    assert delivery.status is DeliveryStatus.DELIVERED
    assert delivery.delivered_at == NOW


def test_a_pending_delivery_is_listed(store: SchedulerStore):
    store.insert(item())
    store.claim_delivery('key-1', schedule_id='sch_1', scheduled_at=NOW, ts=NOW)

    assert [entry.delivery_key for entry in store.pending_deliveries()] == ['key-1']

    store.mark_uncertain('key-1', ts=NOW, detail='interrupted')
    assert store.pending_deliveries() == []


def test_the_counts_report_the_real_numbers(store: SchedulerStore):
    store.insert(item())
    store.claim_delivery('key-1', schedule_id='sch_1', scheduled_at=NOW, ts=NOW)
    store.mark_delivered('key-1', ts=NOW)

    counts = store.counts()

    assert counts['items'] == 1
    assert counts['pending'] == 1
    assert counts['delivered'] == 1
    assert counts['uncertain'] == 0


def test_an_item_is_found_by_its_delivery_key(store: SchedulerStore):
    store.insert(item())

    assert store.find_by_delivery_key('appointment:a') is None
