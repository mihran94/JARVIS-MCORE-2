"""The paper-trading simulation: it only ever moves simulated numbers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.markets import MARKERS, MarketsStore, PaperTradingSimulator, build_paper_trading
from jarvis.storage.db import Database


@pytest.fixture
def simulator(tmp_path: Path) -> PaperTradingSimulator:
    db = Database(tmp_path / 'state.sqlite3')
    store = MarketsStore(db)
    return PaperTradingSimulator(store=store)


def test_an_account_is_created_with_simulated_cash(simulator: PaperTradingSimulator) -> None:
    account = simulator.create_account('acct-1')

    assert account['cash'] == 100_000.0
    assert account['mode'] == 'simulation'
    assert account['simulation'] is True
    assert account['real_money'] is False
    assert account['live_broker'] is False
    assert account['disclaimer']


def test_buying_moves_simulated_cash(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=1000.0)

    order = simulator.place_order('acct-1', 'ACME', 'buy', 2)

    assert order['status'] == 'filled'
    assert order['filled_price'] == 142.35
    assert order['mode'] == 'simulation'
    assert order['real_money'] is False
    portfolio = simulator.portfolio('acct-1')
    assert portfolio['cash'] == pytest.approx(1000.0 - 284.7)
    assert portfolio['equity'] == pytest.approx(1000.0)


def test_selling_moves_simulated_cash_back(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=1000.0)
    simulator.place_order('acct-1', 'ACME', 'buy', 2)

    order = simulator.place_order('acct-1', 'ACME', 'sell', 1)

    assert order['side'] == 'sell'
    portfolio = simulator.portfolio('acct-1')
    assert portfolio['cash'] == pytest.approx(1000.0 - 284.7 + 142.35)
    assert len(portfolio['positions']) == 1
    assert portfolio['positions'][0]['quantity'] == 1


def test_a_buy_beyond_the_simulated_cash_is_refused(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=100.0)

    with pytest.raises(Refused) as info:
        simulator.place_order('acct-1', 'ACME', 'buy', 10)

    assert info.value.code == 'insufficient_simulated_cash'
    portfolio = simulator.portfolio('acct-1')
    assert portfolio['cash'] == 100.0
    assert portfolio['positions'] == []


def test_the_simulator_recovers_after_a_refused_order(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=100.0)

    with pytest.raises(Refused):
        simulator.place_order('acct-1', 'ACME', 'buy', 10)

    order = simulator.place_order('acct-1', 'CRWN', 'buy', 1)

    assert order['quantity'] == 1
    assert order['mode'] == 'simulation'


def test_selling_more_than_held_is_refused(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=1000.0)

    with pytest.raises(Refused) as info:
        simulator.place_order('acct-1', 'ACME', 'sell', 1)

    assert info.value.code == 'insufficient_simulated_position'


def test_an_invalid_quantity_is_refused(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=1000.0)

    with pytest.raises(Refused):
        simulator.place_order('acct-1', 'ACME', 'buy', 0)
    with pytest.raises(Refused):
        simulator.place_order('acct-1', 'ACME', 'buy', -5)


def test_an_invalid_side_is_refused(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=1000.0)

    with pytest.raises(Refused):
        simulator.place_order('acct-1', 'ACME', 'short', 1)


def test_an_unknown_account_is_not_found(simulator: PaperTradingSimulator) -> None:
    with pytest.raises(NotFound):
        simulator.place_order('acct-nope', 'ACME', 'buy', 1)


def test_every_reported_payload_carries_the_simulation_markers(simulator: PaperTradingSimulator) -> None:
    simulator.create_account('acct-1', starting_cash=1000.0)
    simulator.place_order('acct-1', 'ACME', 'buy', 2)

    payloads: list[dict[str, Any]] = [
        simulator.create_account('acct-2'),
        simulator.positions('acct-1')[0],
        simulator.portfolio('acct-1'),
        simulator.orders('acct-1')[0],
    ]

    for payload in payloads:
        assert payload['mode'] == MARKERS['mode']
        assert payload['simulation'] is True
        assert payload['real_money'] is False
        assert payload['live_broker'] is False
        assert payload['disclaimer'] == MARKERS['disclaimer']


def test_the_stored_rows_are_marked_as_simulation(tmp_path: Path) -> None:
    db = Database(tmp_path / 'state.sqlite3')
    store = MarketsStore(db)
    simulator = PaperTradingSimulator(store=store)
    simulator.create_account('acct-1', starting_cash=1000.0)
    simulator.place_order('acct-1', 'ACME', 'buy', 2)

    account = store.get_account('acct-1')
    orders = store.orders_for('acct-1')
    positions = store.positions_for('acct-1')

    assert account is not None
    assert account['mode'] == 'simulation'
    assert all(order['mode'] == 'simulation' for order in orders)
    assert all(position['mode'] == 'simulation' for position in positions)


def test_the_market_factory_builds_a_simulator(tmp_path: Path) -> None:
    db = Database(tmp_path / 'state.sqlite3')

    simulator = build_paper_trading(db)
    account = simulator.create_account('acct-1')

    assert account['mode'] == 'simulation'
    assert simulator.portfolio('acct-1')['live_broker'] is False


def test_a_real_mode_row_cannot_be_written(tmp_path: Path) -> None:
    import sqlite3

    db = Database(tmp_path / 'state.sqlite3')
    store = MarketsStore(db)

    with pytest.raises(sqlite3.IntegrityError), store.db.tx() as cur:
        cur.execute(
            'INSERT INTO markets_sim_accounts (account_id, cash, starting_cash, mode, created_at) '
            "VALUES ('live-account', 10.0, 10.0, 'live', 1000.0)"
        )
