"""Financial research over the offline fixture dataset."""

from __future__ import annotations

import pytest

from jarvis.core.errors import NotFound
from jarvis.markets import (
    DATA_SOURCE,
    FIXTURE_INSTRUMENTS,
    ResearchQuery,
    capability_report,
    find_instrument,
    research,
    research_many,
    research_report,
)


def test_research_answers_from_the_fixture_dataset() -> None:
    note = research(ResearchQuery(symbol='ACME'))

    assert note.symbol == 'ACME'
    assert note.name == 'Acme Industries'
    assert note.sector == 'industrial'
    assert note.last_price == 142.35
    assert note.source == DATA_SOURCE
    assert note.label == 'research'


def test_the_data_source_says_the_prices_are_simulated() -> None:
    note = research(ResearchQuery(symbol='ACME'))

    assert 'fixture' in note.source
    assert 'not a market feed' in note.source


def test_an_unknown_symbol_is_not_found() -> None:
    with pytest.raises(NotFound):
        find_instrument('NOPE')


def test_an_empty_symbol_is_refused() -> None:
    from jarvis.core.errors import Refused

    with pytest.raises(Refused):
        find_instrument('   ')


def test_research_accepts_a_symbol_in_any_case() -> None:
    assert research(ResearchQuery(symbol='acme')).symbol == 'ACME'


def test_several_symbols_can_be_researched() -> None:
    notes = research_many(['ACME', 'CRWN'])

    assert [note.symbol for note in notes] == ['ACME', 'CRWN']
    assert all(note.label == 'research' for note in notes)


def test_the_research_report_is_labelled() -> None:
    report = research_report(['ACME', 'CRWN'])

    assert report['label'] == 'research'
    assert report['kind'] == 'research_report'
    assert report['simulation'] is True
    assert report['real_money'] is False
    assert report['live_broker'] is False
    assert report['sector_counts'] == {'industrial': 1, 'consumer': 1}
    assert 'simulated' in report['disclaimer']


def test_the_capability_report_states_that_there_is_no_live_path() -> None:
    report = capability_report()

    assert report['capabilities']['live_broker'] == 'not_implemented'
    assert report['capabilities']['real_money_trading'] == 'not_implemented'
    assert report['capabilities']['payments'] == 'not_implemented'
    assert report['research']['live_data'] is False
    assert report['simulation']['real_money'] is False


def test_the_fixture_dataset_is_not_empty() -> None:
    assert len(FIXTURE_INSTRUMENTS) >= 5
    assert all(instrument.last_price > 0 for instrument in FIXTURE_INSTRUMENTS)
