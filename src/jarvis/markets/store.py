"""Persistence for the paper-trading simulation.

All SQL lives here and every table is a markets_sim_* table whose mode column is
constrained to simulation. There is no table, and no column, that could hold a
real account.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ..storage.db import Database
from .schema import apply

SIMULATION_MODE = 'simulation'


class MarketsStore:
    """The simulated accounts, orders and positions."""

    def __init__(self, db: Database) -> None:
        self.db = db
        apply(db.conn)

    # ------------------------------------------------------------------ accounts
    def create_account(self, *, account_id: str, cash: float, starting_cash: float, created_at: float) -> None:
        """Create a simulated account."""
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO markets_sim_accounts (account_id, cash, starting_cash, mode, created_at) '
                "VALUES (?, ?, ?, 'simulation', ?)",
                (account_id, float(cash), float(starting_cash), created_at),
            )

    def get_account(self, account_id: str) -> dict[str, Any] | None:
        """One simulated account."""
        row = self.db.one('SELECT * FROM markets_sim_accounts WHERE account_id = ?', (account_id,))
        return dict(row) if row else None

    def set_cash(self, account_id: str, cash: float) -> None:
        """Set the simulated cash balance."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE markets_sim_accounts SET cash = ? WHERE account_id = ?',
                (float(cash), account_id),
            )

    # -------------------------------------------------------------------- orders
    def insert_order(self, order: dict[str, Any]) -> None:
        """Record a simulated order."""
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO markets_sim_orders (order_id, account_id, symbol, side, quantity, limit_price, '
                "filled_price, status, mode, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'simulation', ?)",
                (
                    order['order_id'],
                    order['account_id'],
                    order['symbol'],
                    order['side'],
                    int(order['quantity']),
                    order.get('limit_price'),
                    order.get('filled_price'),
                    order['status'],
                    order['created_at'],
                ),
            )

    def orders_for(self, account_id: str) -> list[dict[str, Any]]:
        """Every simulated order of one account."""
        rows = self.db.query(
            'SELECT * FROM markets_sim_orders WHERE account_id = ? ORDER BY created_at, order_id',
            (account_id,),
        )
        return [dict(row) for row in rows]

    # ----------------------------------------------------------------- positions
    def upsert_position(self, *, account_id: str, symbol: str, quantity: int, average_price: float) -> None:
        """Insert or update one simulated position."""
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO markets_sim_positions (account_id, symbol, quantity, average_price, mode) '
                "VALUES (?, ?, ?, ?, 'simulation') "
                'ON CONFLICT(account_id, symbol) DO UPDATE SET quantity = excluded.quantity, '
                'average_price = excluded.average_price',
                (account_id, symbol, int(quantity), float(average_price)),
            )

    def delete_position(self, account_id: str, symbol: str) -> None:
        """Remove a simulated position that has been fully closed."""
        with self.db.tx() as cur:
            cur.execute(
                'DELETE FROM markets_sim_positions WHERE account_id = ? AND symbol = ?',
                (account_id, symbol),
            )

    def positions_for(self, account_id: str) -> list[dict[str, Any]]:
        """Every simulated position of one account."""
        rows = self.db.query(
            'SELECT * FROM markets_sim_positions WHERE account_id = ? ORDER BY symbol',
            (account_id,),
        )
        return [dict(row) for row in rows]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)


__all__ = ['MarketsStore', 'SIMULATION_MODE']
