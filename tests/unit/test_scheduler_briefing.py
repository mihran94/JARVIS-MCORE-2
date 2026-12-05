"""The morning briefing: composed from the sources that are really available."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.scheduler.briefing import (
    SECTION_AVAILABLE,
    SECTION_EMPTY,
    SECTION_NOT_CONFIGURED,
    SECTION_UNAVAILABLE,
    BriefingItem,
    CallableBriefingSource,
    SchedulerBriefingSource,
    compose_briefing,
)
from jarvis.scheduler.models import ScheduleKind
from jarvis.scheduler.service import RecordingNotifier, Scheduler
from jarvis.storage.db import Database

NOW = 1_700_000_000.0


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / 'state.sqlite3')
    yield database
    database.close()


@pytest.fixture
def scheduler(db) -> Scheduler:
    return Scheduler(db, notifier=RecordingNotifier(), clock=lambda: NOW)


def test_a_briefing_names_the_sections_it_has(scheduler: Scheduler):
    scheduler.schedule_appointment(external_id='evt-1', title='Dentist', start_at=NOW + 3600)

    briefing = compose_briefing(
        [SchedulerBriefingSource(scheduler)], now=NOW, timezone='UTC'
    )

    assert 'Morning briefing' in briefing.text
    assert 'Dentist' in briefing.text
    assert briefing.section('schedule').status == SECTION_AVAILABLE


def test_a_source_that_is_not_configured_is_named_not_faked():
    def fetch(now: float, timezone: str) -> list[BriefingItem]:
        return []

    source = CallableBriefingSource(
        name='weather',
        section='weather',
        fetch=fetch,
        status_fn=lambda: SECTION_NOT_CONFIGURED,
    )

    briefing = compose_briefing([source], now=NOW, timezone='UTC')

    assert briefing.section('weather').status == SECTION_NOT_CONFIGURED
    assert 'not_configured' in briefing.text
    assert briefing.section('weather').items == ()


def test_a_source_without_items_is_reported_as_empty():
    def fetch(now: float, timezone: str) -> list[BriefingItem]:
        return []

    source = CallableBriefingSource(name='news', section='news', fetch=fetch)

    briefing = compose_briefing([source], now=NOW, timezone='UTC')

    assert briefing.section('news').status == SECTION_EMPTY
    assert 'nothing scheduled' in briefing.text


def test_a_broken_source_does_not_break_the_briefing():
    def fetch(now: float, timezone: str) -> list[BriefingItem]:
        raise RuntimeError('the feed is unreachable')

    source = CallableBriefingSource(name='news', section='news', fetch=fetch)

    briefing = compose_briefing([source], now=NOW, timezone='UTC')

    assert briefing.section('news').status == SECTION_UNAVAILABLE
    assert 'unreachable' in briefing.section('news').detail
    assert briefing.text


def test_the_briefing_carries_the_items_of_every_source():
    def fetch(now: float, timezone: str) -> list[BriefingItem]:
        return [BriefingItem(text='It is 31 degrees', source='weather', at=now)]

    source = CallableBriefingSource(name='weather', section='weather', fetch=fetch)

    briefing = compose_briefing([source], now=NOW, timezone='UTC')

    assert 'It is 31 degrees' in briefing.text
    assert briefing.as_dict()['sections'][0]['name'] == 'weather'


def test_the_briefing_is_deterministic():
    def fetch(now: float, timezone: str) -> list[BriefingItem]:
        return [BriefingItem(text='A headline', source='news', at=now)]

    source = CallableBriefingSource(name='news', section='news', fetch=fetch)

    first = compose_briefing([source], now=NOW, timezone='UTC')
    second = compose_briefing([source], now=NOW, timezone='UTC')

    assert first.text == second.text


def test_a_reminder_is_part_of_the_briefing(scheduler: Scheduler):
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Pay the electricity bill', due_at=NOW + 7200)

    briefing = compose_briefing([SchedulerBriefingSource(scheduler)], now=NOW, timezone='UTC')

    assert 'Pay the electricity bill' in briefing.text


def test_the_briefing_can_be_serialised(scheduler: Scheduler):
    scheduler.schedule(kind=ScheduleKind.REMINDER, title='Pay the electricity bill', due_at=NOW + 7200)

    payload = compose_briefing([SchedulerBriefingSource(scheduler)], now=NOW, timezone='UTC').as_dict()

    assert payload['timezone'] == 'UTC'
    assert payload['sections'][0]['items'][0]['text'].endswith('Pay the electricity bill')
