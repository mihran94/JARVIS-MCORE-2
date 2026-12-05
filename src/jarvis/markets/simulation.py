"""Paper-trading simulation (F6-04).

This module is a **simulation** and nothing else. There is no broker connection,
no payment path, no live order path and no real money anywhere in it: the only
thing it can do is move numbers inside a simulated account.

Every account, order, position and report carries the simulation markers, so a
reader of any output can see immediately that no real trade happened.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict

from ..core.clock import now
from ..core.errors import NotFound, Refused
from ..core.ids import new_id
from .research import DATA_SOURCE, Instrument, find_instrument
from .store import MarketsStore

#: The one and only mode this module supports.
SIMULATION_MODE = 'simulation'

#: The disclaimer attached to every report this module produces.
DISCLAIMER = (
    'Paper-trading simulation only. No real money, no broker connection, no payment '
    'and no order is ever placed.'
)

#: The markers every report carries.
MARKERS: dict[str, Any] = {
    'mode': SIMULATION_MODE,
    'simulation': True,
    'real_money': False,
    'live_broker': False,
    'disclaimer': DISCLAIMER,
}

DEFAULT_STARTING_CASH = 100_000.0
SIDES = ('buy', 'sell')


class SimulationAccount(BaseModel):
    """A simulated account. It holds simulated cash and nothing else."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    account_id: str
    cash: float
    starting_cash: float
    mode: str = SIMULATION_MODE
    simulation: bool = True
    real_money: bool = False
    live_broker: bool = False
    created_at: float = 0.0


class SimulationPosition(BaseModel):
    """A simulated position."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    account_id: str
    symbol: str
    quantity: int
    average_price: float
    last_price: float
    market_value: float
    unrealized_pnl: float
    mode: str = SIMULATION_MODE
    simulation: bool = True
    real_money: bool = False


class SimulationOrder(BaseModel):
    """A simulated order."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    order_id: str
    account_id: str
    symbol: str
    side: str
    quantity: int
    limit_price: float | None = None
    filled_price: float | None = None
    status: str = 'filled'
    mode: str = SIMULATION_MODE
    simulation: bool = True
    real_money: bool = False
    live_broker: bool = False
    created_at: float = 0.0


class PaperTradingSimulator:
    """A paper-trading simulator over the offline fixture prices.

    It can only move simulated cash. There is deliberately no method that could
    reach a broker, because no such path exists.
    """

    def __init__(
        self,
        *,
        store: MarketsStore | None = None,
        dataset: tuple[Instrument, ...] | list[Instrument] | None = None,
        clock: Callable[[], float] = now,
        starting_cash: float = DEFAULT_STARTING_CASH,
    ) -> None:
        self.store = store
        self.dataset = dataset
        self.clock = clock
        self.starting_cash = float(starting_cash)

    # ------------------------------------------------------------------ accounts
    def create_account(self, account_id: str, *, starting_cash: float | None = None) -> dict[str, Any]:
        """Create a simulated account with simulated cash."""
        if not str(account_id).strip():
            raise Refused('an account id is required')
        cash = self.starting_cash if starting_cash is None else float(starting_cash)
        if cash < 0:
            raise Refused('the starting cash may not be negative')
        stamp = self.clock()
        if self.store is not None:
            existing = self.store.get_account(account_id)
            if existing is not None:
                raise Refused(f'the simulated account {account_id!r} already exists')
            self.store.create_account(
                account_id=account_id,
                cash=cash,
                starting_cash=cash,
                created_at=stamp,
            )
        account = SimulationAccount(
            account_id=account_id,
            cash=cash,
            starting_cash=cash,
            created_at=stamp,
        )
        return self._marked(account.model_dump(mode='json'))

    def _account(self, account_id: str) -> dict[str, Any]:
        if self.store is None:
            raise Refused('the simulator has no store, so no account can be read')
        account = self.store.get_account(account_id)
        if account is None:
            raise NotFound(f'Unknown simulated account: {account_id!r}')
        return account

    # -------------------------------------------------------------------- orders
    def place_order(
        self,
        account_id: str,
        symbol: str,
        side: str,
        quantity: int,
        *,
        limit_price: float | None = None,
    ) -> dict[str, Any]:
        """Simulate one order against the fixture price.

        This moves simulated cash only. There is no live order path in this
        module and no code that could reach one.
        """
        if side not in SIDES:
            raise Refused(f'the side must be one of {", ".join(SIDES)}')
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise Refused('the quantity must be a positive whole number')
        if limit_price is not None and float(limit_price) <= 0:
            raise Refused('the limit price must be positive')

        account = self._account(account_id)
        instrument = find_instrument(symbol, dataset=self.dataset)
        price = float(limit_price) if limit_price is not None else float(instrument.last_price)
        cash = float(account['cash'])
        stamp = self.clock()

        if side == 'buy':
            cost = price * quantity
            if cost > cash + 1e-9:
                raise Refused(
                    f'the simulated account holds {cash:.2f} and the order costs {cost:.2f}',
                    code='insufficient_simulated_cash',
                )
            new_cash = cash - cost
            held = self._position(account_id, instrument.symbol)
            new_quantity = held['quantity'] + quantity
            average = ((held['quantity'] * held['average_price']) + (quantity * price)) / new_quantity
            self._write_position(account_id, instrument.symbol, new_quantity, average)
        else:
            held = self._position(account_id, instrument.symbol)
            if held['quantity'] < quantity:
                raise Refused(
                    f'the simulated account holds {held["quantity"]} of {instrument.symbol} and cannot sell {quantity}',
                    code='insufficient_simulated_position',
                )
            new_cash = cash + price * quantity
            new_quantity = held['quantity'] - quantity
            if new_quantity == 0:
                self._write_position(account_id, instrument.symbol, 0, held['average_price'])
                self._delete_position(account_id, instrument.symbol)
            else:
                self._write_position(account_id, instrument.symbol, new_quantity, held['average_price'])

        if self.store is not None:
            self.store.set_cash(account_id, new_cash)

        order = SimulationOrder(
            order_id=new_id('mso'),
            account_id=account_id,
            symbol=instrument.symbol,
            side=side,
            quantity=quantity,
            limit_price=limit_price,
            filled_price=price,
            status='filled',
            created_at=stamp,
        )
        if self.store is not None:
            self.store.insert_order(order.model_dump(mode='json'))
        return self._marked(order.model_dump(mode='json'))

    # ----------------------------------------------------------------- positions
    def _position(self, account_id: str, symbol: str) -> dict[str, Any]:
        if self.store is None:
            return {'quantity': 0, 'average_price': 0.0}
        for row in self.store.positions_for(account_id):
            if row['symbol'] == symbol:
                return {'quantity': int(row['quantity']), 'average_price': float(row['average_price'])}
        return {'quantity': 0, 'average_price': 0.0}

    def _write_position(self, account_id: str, symbol: str, quantity: int, average_price: float) -> None:
        if self.store is not None:
            self.store.upsert_position(
                account_id=account_id,
                symbol=symbol,
                quantity=quantity,
                average_price=average_price,
            )

    def _delete_position(self, account_id: str, symbol: str) -> None:
        if self.store is not None:
            self.store.delete_position(account_id, symbol)

    def positions(self, account_id: str) -> list[dict[str, Any]]:
        """Every simulated position of an account, marked as simulation."""
        self._account(account_id)
        result: list[dict[str, Any]] = []
        for row in self.store.positions_for(account_id) if self.store else []:
            instrument = find_instrument(str(row['symbol']), dataset=self.dataset)
            quantity = int(row['quantity'])
            average = float(row['average_price'])
            last = float(instrument.last_price)
            position = SimulationPosition(
                account_id=account_id,
                symbol=instrument.symbol,
                quantity=quantity,
                average_price=round(average, 6),
                last_price=last,
                market_value=round(quantity * last, 6),
                unrealized_pnl=round(quantity * (last - average), 6),
            )
            result.append(self._marked(position.model_dump(mode='json')))
        return result

    # ------------------------------------------------------------------ reporting
    def portfolio(self, account_id: str) -> dict[str, Any]:
        """The simulated portfolio. Everything in it is simulated."""
        account = self._account(account_id)
        positions = self.positions(account_id)
        market_value = round(sum(float(item['market_value']) for item in positions), 6)
        cost_basis = round(
            sum(float(item['quantity']) * float(item['average_price']) for item in positions), 6
        )
        unrealized = round(market_value - cost_basis, 6)
        cash = float(account['cash'])
        equity = round(cash + market_value, 6)
        return self._marked(
            {
                'account_id': account_id,
                'cash': round(cash, 6),
                'starting_cash': float(account['starting_cash']),
                'market_value': market_value,
                'unrealized_pnl': unrealized,
                'equity': equity,
                'total_pnl': round(equity - float(account['starting_cash']), 6),
                'positions': positions,
                'price_source': DATA_SOURCE,
            }
        )

    def orders(self, account_id: str) -> list[dict[str, Any]]:
        """Every simulated order of an account, marked as simulation."""
        self._account(account_id)
        rows = self.store.orders_for(account_id) if self.store else []
        return [self._marked(row) for row in rows]

    @staticmethod
    def _marked(payload: dict[str, Any]) -> dict[str, Any]:
        """Attach the simulation markers to a payload."""
        marked = dict(payload)
        marked.update(MARKERS)
        return marked


__all__ = [
    'DEFAULT_STARTING_CASH',
    'DISCLAIMER',
    'MARKERS',
    'SIDES',
    'SIMULATION_MODE',
    'PaperTradingSimulator',
    'SimulationAccount',
    'SimulationOrder',
    'SimulationPosition',
]
