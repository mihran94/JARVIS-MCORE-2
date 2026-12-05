"""The markets schema.

Own tables only, prefixed with the package name, so the shared core migration
list never has to be touched.

Every table carries a mode column whose check constraint allows exactly one
value: simulation. A row describing a real, funded account therefore cannot even
be written.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

#: Versioned statements. Each version creates only markets_* tables.
MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'phase6_markets',
        [
            """
            CREATE TABLE IF NOT EXISTS markets_sim_accounts (
              account_id    TEXT PRIMARY KEY,
              cash          REAL NOT NULL,
              starting_cash REAL NOT NULL,
              mode          TEXT NOT NULL CHECK (mode = 'simulation'),
              created_at    REAL NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS markets_sim_orders (
              order_id     TEXT PRIMARY KEY,
              account_id   TEXT NOT NULL,
              symbol       TEXT NOT NULL,
              side         TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
              quantity     INTEGER NOT NULL CHECK (quantity > 0),
              limit_price  REAL,
              filled_price REAL,
              status       TEXT NOT NULL,
              mode         TEXT NOT NULL CHECK (mode = 'simulation'),
              created_at   REAL NOT NULL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_markets_sim_orders_account ON markets_sim_orders(account_id, created_at)',
            """
            CREATE TABLE IF NOT EXISTS markets_sim_positions (
              account_id   TEXT NOT NULL,
              symbol       TEXT NOT NULL,
              quantity     INTEGER NOT NULL,
              average_price REAL NOT NULL,
              mode         TEXT NOT NULL CHECK (mode = 'simulation'),
              PRIMARY KEY (account_id, symbol)
            )
            """,
        ],
    ),
]


def _run(conn: sqlite3.Connection, statements: list[str], final: tuple[str, tuple[object, ...]]) -> None:
    """Apply the statements and the version marker inside one transaction."""
    if conn.in_transaction:
        for statement in statements:
            conn.execute(statement)
        conn.execute(final[0], final[1])
        return
    conn.execute('BEGIN IMMEDIATE')
    try:
        for statement in statements:
            conn.execute(statement)
        conn.execute(final[0], final[1])
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    else:
        conn.execute('COMMIT')


def apply(conn: sqlite3.Connection) -> list[int]:
    """Apply the pending markets migrations. Idempotent.

    The shared schema_migrations table is never touched, so this package cannot
    disturb the core schema.
    """
    conn.execute(
        'CREATE TABLE IF NOT EXISTS markets_schema_migrations ('
        ' version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)'
    )
    applied = {int(row[0]) for row in conn.execute('SELECT version FROM markets_schema_migrations')}
    newly_applied: list[int] = []
    for version, name, statements in MIGRATIONS:
        if version in applied:
            continue
        marker = (
            'INSERT OR IGNORE INTO markets_schema_migrations (version, name, applied_at) VALUES (?, ?, ?)',
            (version, name, now()),
        )
        _run(conn, statements, marker)
        newly_applied.append(version)
    return newly_applied


__all__ = ['MIGRATIONS', 'apply']
