"""Financial research and paper-trading simulation (F6-04).

Two separate scopes:

* **Research** answers questions about instruments using an offline fixture
  dataset. The prices are simulated and every answer is labelled as research.
* **Simulation** moves numbers inside a simulated account.

There is **no real-money trading, no payment and no live broker path** in this
package, and none can be added by configuration. Every report the package
produces carries the simulation markers, so a reader always knows that no real
trade happened.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..core.clock import now
from .research import (
    DATA_SOURCE,
    FIXTURE_INSTRUMENTS,
    RESEARCH_LABEL,
    Instrument,
    ResearchNote,
    ResearchQuery,
    find_instrument,
    research,
    research_many,
    research_report,
)
from .simulation import (
    DEFAULT_STARTING_CASH,
    DISCLAIMER,
    MARKERS,
    SIMULATION_MODE,
    PaperTradingSimulator,
    SimulationAccount,
    SimulationOrder,
    SimulationPosition,
)
from .store import MarketsStore


def build_paper_trading(
    db: Any,
    *,
    clock: Callable[[], float] = now,
    dataset: tuple[Instrument, ...] | list[Instrument] | None = None,
    starting_cash: float = DEFAULT_STARTING_CASH,
) -> PaperTradingSimulator:
    """Factory for the integrator: the paper-trading simulator over the local database.

    The simulator tables are created on first use and only ever hold simulated
    rows. There is no broker connection and no payment path.
    """
    store = MarketsStore(db)
    return PaperTradingSimulator(
        store=store,
        dataset=dataset,
        clock=clock,
        starting_cash=starting_cash,
    )

def capability_report() -> dict[str, Any]:
    """The honest per-capability status of the markets package."""
    return {
        'phase': 6,
        'status': 'available',
        'capabilities': {
            'research_over_fixtures': 'available',
            'paper_trading_simulation': 'available',
            'live_broker': 'not_implemented',
            'real_money_trading': 'not_implemented',
            'payments': 'not_implemented',
        },
        'research': {
            'label': RESEARCH_LABEL,
            'data_source': DATA_SOURCE,
            'symbols': [instrument.symbol for instrument in FIXTURE_INSTRUMENTS],
            'live_data': False,
        },
        'simulation': {
            'mode': SIMULATION_MODE,
            'real_money': False,
            'live_broker': False,
            'disclaimer': DISCLAIMER,
        },
        'notes': [
            'Research uses an offline fixture dataset; the prices are simulated.',
            'The simulation is labelled as a simulation in every report it produces.',
            'No live broker path exists and none can be enabled by configuration.',
            'No payment path exists and no real money can move.',
        ],
    }


__all__ = [
    'DATA_SOURCE',
    'DISCLAIMER',
    'FIXTURE_INSTRUMENTS',
    'MARKERS',
    'RESEARCH_LABEL',
    'SIMULATION_MODE',
    'Instrument',
    'MarketsStore',
    'PaperTradingSimulator',
    'ResearchNote',
    'ResearchQuery',
    'SimulationAccount',
    'SimulationOrder',
    'SimulationPosition',
    'build_paper_trading',
    'capability_report',
    'find_instrument',
    'research',
    'research_many',
    'research_report',
]
