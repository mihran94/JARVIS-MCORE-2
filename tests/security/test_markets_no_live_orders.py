"""The markets package must contain no live order path and no payment path.

These tests are deliberately structural: they read the source of the package and
prove that the code that could place a real order does not exist, and that every
report the package produces is labelled as a simulation.
"""

from __future__ import annotations

import ast
import re
import sqlite3
from pathlib import Path

import pytest

from jarvis.markets import MARKERS, MarketsStore, PaperTradingSimulator, capability_report, research_report
from jarvis.storage.db import Database

MARKETS_PACKAGE = Path(__file__).resolve().parents[2] / 'src' / 'jarvis' / 'markets'

#: Modules that could reach a broker, a network or a payment provider.
FORBIDDEN_IMPORTS = {
    'socket',
    'ssl',
    'http',
    'http.client',
    'urllib',
    'urllib.request',
    'urllib.parse',
    'requests',
    'httpx',
    'websocket',
    'smtplib',
    'ftplib',
    'stripe',
    'boto3',
    'alpaca',
    'ib_insync',
    'ccxt',
}

#: A function name that would suggest a live order or a money movement.
LIVE_NAME = re.compile(
    r'(?i)(live_order|place_live|submit_order|send_order|broker|withdraw|deposit|'
    r'transfer_funds|stripe|payment_intent|charge_card)'
)


def package_sources() -> list[Path]:
    return sorted(path for path in MARKETS_PACKAGE.glob('*.py'))


def test_the_package_imports_no_network_or_payment_module() -> None:
    for path in package_sources():
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in FORBIDDEN_IMPORTS, f'{path.name} imports {alias.name}'
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in FORBIDDEN_IMPORTS, f'{path.name} imports {node.module}'


def test_the_package_imports_no_provider_or_broker_route() -> None:
    for path in package_sources():
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith('jarvis.providers')
                assert not node.module.startswith('jarvis.tools')
                assert not node.module.startswith('jarvis.api')
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith('jarvis.providers')
                    assert not alias.name.startswith('jarvis.tools')


def test_no_function_looks_like_a_live_order_or_a_payment() -> None:
    for path in package_sources():
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert not LIVE_NAME.search(node.name), f'{path.name} defines {node.name}'


def test_the_simulator_exposes_no_live_order_method() -> None:
    simulator = PaperTradingSimulator()

    for name in dir(simulator):
        assert not LIVE_NAME.search(name), name
    assert not hasattr(simulator, 'place_live_order')
    assert not hasattr(simulator, 'connect_broker')
    assert not hasattr(simulator, 'withdraw')


def test_the_package_exposes_no_broker_or_payment_function() -> None:
    import jarvis.markets as markets

    for name in dir(markets):
        assert not LIVE_NAME.search(name), name


def test_the_markers_say_simulation_and_never_real_money() -> None:
    assert MARKERS['mode'] == 'simulation'
    assert MARKERS['simulation'] is True
    assert MARKERS['real_money'] is False
    assert MARKERS['live_broker'] is False
    assert 'No real money' in MARKERS['disclaimer']


def test_the_capability_report_states_that_no_live_path_exists() -> None:
    report = capability_report()

    assert report['capabilities']['live_broker'] == 'not_implemented'
    assert report['capabilities']['real_money_trading'] == 'not_implemented'
    assert report['capabilities']['payments'] == 'not_implemented'
    assert report['simulation']['real_money'] is False
    assert report['simulation']['live_broker'] is False
    assert report['research']['live_data'] is False


def test_the_research_report_is_labelled_as_research() -> None:
    report = research_report(['ACME'])

    assert report['label'] == 'research'
    assert report['real_money'] is False
    assert report['live_broker'] is False


def test_every_simulator_report_is_labelled_as_a_simulation(tmp_path: Path) -> None:
    db = Database(tmp_path / 'state.sqlite3')
    store = MarketsStore(db)
    simulator = PaperTradingSimulator(store=store)
    simulator.create_account('acct-1', starting_cash=1000.0)
    simulator.place_order('acct-1', 'ACME', 'buy', 1)

    reports = [
        simulator.create_account('acct-2'),
        simulator.portfolio('acct-1'),
        simulator.positions('acct-1')[0],
        simulator.orders('acct-1')[0],
    ]

    for report in reports:
        assert report['mode'] == 'simulation'
        assert report['simulation'] is True
        assert report['real_money'] is False
        assert report['live_broker'] is False
        assert 'simulation' in report['disclaimer'].lower()


def test_the_simulation_tables_cannot_hold_a_live_row(tmp_path: Path) -> None:
    db = Database(tmp_path / 'state.sqlite3')
    store = MarketsStore(db)

    for table, columns in (
        ('markets_sim_accounts', "'acct', 1.0, 1.0, 'live', 1.0"),
        ('markets_sim_orders', "'ord', 'acct', 'ACME', 'buy', 1, NULL, NULL, 'filled', 'live', 1.0"),
        ('markets_sim_positions', "'acct', 'ACME', 1, 1.0, 'live'"),
    ):
        with pytest.raises(sqlite3.IntegrityError), store.db.tx() as cur:
            cur.execute(f'INSERT INTO {table} VALUES ({columns})')


def test_no_module_of_the_package_mentions_a_broker_api() -> None:
    for path in package_sources():
        text = path.read_text(encoding='utf-8')
        for token in ('api.broker', 'broker_api', 'live_api', 'order_api', 'http://', 'https://'):
            assert token not in text, f'{path.name} mentions {token}'
