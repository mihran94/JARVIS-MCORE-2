"""Durable storage for scheduled items and their deliveries.

The delivery table is the deduplication mechanism. Its primary key is the delivery
key, so a second attempt to claim the same delivery is rejected by the database
itself, not by a check that could race.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from ..core.clock import now as clock_now
from ..core.errors import NotFound
from ..storage.db import Database
from . import schema
from .models import Delivery, DeliveryStatus, Recurrence, ScheduleItem, ScheduleKind, ScheduleStatus

_COLUMNS = (
    'schedule_id',
    'kind',
    'title',
    'body',
    'due_at',
    'timezone',
    'recurrence',
    'status',
    'created_at',
    'updated_at',
    'fired_at',
    'delivery_key',
    'source',
    'metadata',
    'version',
)

_UPDATABLE = frozenset(
    {'title', 'body', 'due_at', 'timezone', 'recurrence', 'status', 'fired_at', 'delivery_key', 'metadata'}
)


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


class SchedulerStore:
    """Reads and writes scheduled items and deliveries."""

    def __init__(self, db: Database, *, clock: Callable[[], float] = clock_now):
        schema.apply(db.conn)
        self.db = db
        self.clock = clock

    # ------------------------------------------------------------------- writing
    def insert(self, item: ScheduleItem) -> ScheduleItem:
        """Store a new scheduled item."""
        values = (
            item.schedule_id,
            item.kind.value,
            item.title,
            item.body,
            item.due_at,
            item.timezone,
            item.recurrence.value,
            item.status.value,
            item.created_at,
            item.updated_at,
            item.fired_at,
            item.delivery_key,
            item.source,
            _dumps(item.metadata),
            item.version,
        )
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO scheduler_items ({", ".join(_COLUMNS)}) '
                f'VALUES ({", ".join("?" * len(_COLUMNS))})',
                values,
            )
        return item

    def update(self, schedule_id: str, *, ts: float, **fields: Any) -> ScheduleItem:
        """Update the whitelisted columns of one item."""
        unknown = set(fields) - _UPDATABLE
        if unknown:
            raise ValueError(f'non-whitelisted scheduler columns: {sorted(unknown)}')
        if not fields:
            return self.get(schedule_id)
        assignments = ', '.join(f'{column} = ?' for column in fields)
        values: list[Any] = []
        for column, value in fields.items():
            if column == 'metadata':
                values.append(_dumps(value))
            elif column in ('due_at', 'fired_at'):
                values.append(value)
            elif column in ('recurrence', 'status'):
                values.append(value.value if hasattr(value, 'value') else value)
            else:
                values.append(value)
        values.extend([ts, schedule_id])
        with self.db.tx() as cur:
            cur.execute(
                f'UPDATE scheduler_items SET {assignments}, updated_at = ?, version = version + 1 '
                'WHERE schedule_id = ?',
                tuple(values),
            )
        return self.get(schedule_id)

    # ------------------------------------------------------------------- reading
    def get(self, schedule_id: str) -> ScheduleItem:
        """One scheduled item."""
        row = self.db.one('SELECT * FROM scheduler_items WHERE schedule_id = ?', (schedule_id,))
        if row is None:
            raise NotFound(f'Unknown scheduled item: {schedule_id}')
        return self._row_to_item(row)

    def find(self, schedule_id: str) -> ScheduleItem | None:
        """One scheduled item, or None."""
        row = self.db.one('SELECT * FROM scheduler_items WHERE schedule_id = ?', (schedule_id,))
        return None if row is None else self._row_to_item(row)

    def find_by_delivery_key(self, delivery_key: str) -> ScheduleItem | None:
        """The item that owns a delivery key, if any."""
        row = self.db.one(
            'SELECT * FROM scheduler_items WHERE delivery_key = ? ORDER BY created_at LIMIT 1',
            (delivery_key,),
        )
        return None if row is None else self._row_to_item(row)

    def list_items(
        self,
        *,
        kind: ScheduleKind | None = None,
        status: ScheduleStatus | None = None,
        limit: int = 200,
    ) -> list[ScheduleItem]:
        """Scheduled items, soonest first."""
        clauses: list[str] = []
        params: list[Any] = []
        if kind is not None:
            clauses.append('kind = ?')
            params.append(kind.value)
        if status is not None:
            clauses.append('status = ?')
            params.append(status.value)
        where = f' WHERE {" AND ".join(clauses)}' if clauses else ''
        params.append(limit)
        rows = self.db.query(
            f'SELECT * FROM scheduler_items{where} ORDER BY due_at, schedule_id LIMIT ?',
            tuple(params),
        )
        return [self._row_to_item(row) for row in rows]

    def due(self, *, now: float, limit: int = 200) -> list[ScheduleItem]:
        """Items that are due at or before now and are still scheduled."""
        rows = self.db.query(
            'SELECT * FROM scheduler_items WHERE status = ? AND due_at <= ? '
            'ORDER BY due_at, schedule_id LIMIT ?',
            (ScheduleStatus.SCHEDULED.value, now, limit),
        )
        return [self._row_to_item(row) for row in rows]

    # ---------------------------------------------------------------- deliveries
    def claim_delivery(
        self,
        delivery_key: str,
        *,
        schedule_id: str,
        scheduled_at: float,
        ts: float,
    ) -> bool:
        """Claim a delivery.

        Returns True only for the caller that wins the claim. A replay after a restart
        returns False, so the reminder is never delivered twice.
        """
        with self.db.tx() as cur:
            cur.execute(
                'INSERT OR IGNORE INTO scheduler_deliveries '
                '(delivery_key, schedule_id, scheduled_at, claimed_at, status, attempts) '
                'VALUES (?, ?, ?, ?, ?, 1)',
                (delivery_key, schedule_id, scheduled_at, ts, DeliveryStatus.PENDING.value),
            )
            return cur.rowcount == 1

    def mark_delivered(self, delivery_key: str, *, ts: float) -> None:
        """Record that a delivery happened."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE scheduler_deliveries SET status = ?, delivered_at = ? WHERE delivery_key = ?',
                (DeliveryStatus.DELIVERED.value, ts, delivery_key),
            )

    def mark_uncertain(self, delivery_key: str, *, ts: float, detail: str) -> None:
        """Record that a delivery may or may not have happened."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE scheduler_deliveries SET status = ?, detail = ? WHERE delivery_key = ?',
                (DeliveryStatus.UNCERTAIN.value, detail, delivery_key),
            )

    def mark_suppressed(self, delivery_key: str, *, ts: float, detail: str) -> None:
        """Record that a delivery was suppressed because it already happened."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE scheduler_deliveries SET status = ?, detail = ? WHERE delivery_key = ?',
                (DeliveryStatus.SUPPRESSED.value, detail, delivery_key),
            )

    def deliveries(self, *, status: DeliveryStatus | None = None, limit: int = 200) -> list[Delivery]:
        """Deliveries, newest first."""
        if status is None:
            rows = self.db.query(
                'SELECT * FROM scheduler_deliveries ORDER BY claimed_at DESC, delivery_key LIMIT ?',
                (limit,),
            )
        else:
            rows = self.db.query(
                'SELECT * FROM scheduler_deliveries WHERE status = ? '
                'ORDER BY claimed_at DESC, delivery_key LIMIT ?',
                (status.value, limit),
            )
        return [self._row_to_delivery(row) for row in rows]

    def pending_deliveries(self) -> list[Delivery]:
        """Deliveries that were claimed but never confirmed.

        These are the ones a crashed process left behind. They are never delivered
        again automatically: the owner reconciles them.
        """
        return self.deliveries(status=DeliveryStatus.PENDING)

    def get_delivery(self, delivery_key: str) -> Delivery | None:
        """One delivery."""
        row = self.db.one(
            'SELECT * FROM scheduler_deliveries WHERE delivery_key = ?', (delivery_key,)
        )
        return None if row is None else self._row_to_delivery(row)

    def counts(self) -> dict[str, int]:
        """Counts for the HUD."""
        items = int(self.db.scalar('SELECT COUNT(*) FROM scheduler_items') or 0)
        pending = int(
            self.db.scalar(
                "SELECT COUNT(*) FROM scheduler_items WHERE status = 'scheduled'"
            )
            or 0
        )
        delivered = int(
            self.db.scalar(
                "SELECT COUNT(*) FROM scheduler_deliveries WHERE status = 'delivered'"
            )
            or 0
        )
        uncertain = int(
            self.db.scalar(
                "SELECT COUNT(*) FROM scheduler_deliveries WHERE status = 'uncertain'"
            )
            or 0
        )
        return {
            'items': items,
            'pending': pending,
            'delivered': delivered,
            'uncertain': uncertain,
        }

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> ScheduleItem:
        return ScheduleItem(
            schedule_id=row['schedule_id'],
            kind=ScheduleKind(row['kind']),
            title=row['title'],
            body=row['body'],
            due_at=float(row['due_at']),
            timezone=row['timezone'],
            recurrence=Recurrence(row['recurrence']),
            status=ScheduleStatus(row['status']),
            created_at=float(row['created_at']),
            updated_at=float(row['updated_at']),
            fired_at=None if row['fired_at'] is None else float(row['fired_at']),
            delivery_key=row['delivery_key'],
            source=row['source'],
            metadata=json.loads(row['metadata'] or '{}'),
            version=int(row['version']),
        )

    @staticmethod
    def _row_to_delivery(row: sqlite3.Row) -> Delivery:
        return Delivery(
            delivery_key=row['delivery_key'],
            schedule_id=row['schedule_id'],
            scheduled_at=float(row['scheduled_at']),
            claimed_at=float(row['claimed_at']),
            delivered_at=None if row['delivered_at'] is None else float(row['delivered_at']),
            status=DeliveryStatus(row['status']),
            attempts=int(row['attempts']),
            detail=row['detail'],
        )


__all__ = ['SchedulerStore']
