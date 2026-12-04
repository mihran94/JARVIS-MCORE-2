"""SQLite access: one connection, one reentrant lock, explicit transactions, WAL.

Concurrency model: a single process owns the database. FastAPI sync endpoints run in a
thread pool, so the connection is created with ``check_same_thread=False`` and every
access is serialised through ``self._lock``.

Transactions are re-entrant through SAVEPOINTs. Repository methods each open their own
``tx()``; when a service wraps several of them in an outer ``tx()`` the inner calls join
it as savepoints, so a group of writes commits or rolls back as one unit. The outermost
transaction uses ``BEGIN IMMEDIATE`` so two writers can never interleave a
read-modify-write on approval consumption.

Callers that must persist state *before* an external effect (the broker marking an action
``running``) deliberately use separate, individually committed transactions.
"""

from __future__ import annotations

import sqlite3
import stat
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..core.errors import UnsafePath
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._assert_safe_file()
        self._lock = threading.RLock()
        self._depth = 0
        self.conn = sqlite3.connect(
            str(self.path),
            timeout=10.0,
            isolation_level=None,  # explicit transaction control
            check_same_thread=False,
        )
        self.conn.row_factory = sqlite3.Row
        self._configure()

    def _assert_safe_file(self) -> None:
        if not (self.path.exists() or self.path.is_symlink()):
            return
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise UnsafePath('Database path is not a regular file')
        if getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            raise UnsafePath('Database path is a reparse point')
        if info.st_nlink != 1:
            raise UnsafePath('Database path has unexpected hard links')

    def _configure(self) -> None:
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA synchronous=FULL')
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.conn.execute('PRAGMA busy_timeout=10000')

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Cursor]:
        """Write transaction. Nested calls become SAVEPOINTs on the outermost transaction."""
        with self._lock:
            depth = self._depth
            cur = self.conn.cursor()
            if depth == 0:
                cur.execute('BEGIN IMMEDIATE')
            else:
                cur.execute(f'SAVEPOINT jmc_sp_{depth}')
            self._depth = depth + 1
            try:
                yield cur
            except BaseException:
                if depth == 0:
                    cur.execute('ROLLBACK')
                else:
                    cur.execute(f'ROLLBACK TO jmc_sp_{depth}')
                    cur.execute(f'RELEASE jmc_sp_{depth}')
                raise
            else:
                if depth == 0:
                    cur.execute('COMMIT')
                else:
                    cur.execute(f'RELEASE jmc_sp_{depth}')
            finally:
                cur.close()
                self._depth = depth

    @property
    def in_transaction(self) -> bool:
        return self._depth > 0

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self.conn.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        row = self.one(sql, params)
        return None if row is None else row[0]

    def close(self) -> None:
        with self._lock:
            self.conn.close()
