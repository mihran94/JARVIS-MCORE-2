"""Persistence for the mobile companion.

All SQL lives here. The tables are the ones declared in jarvis.mobile.schema and
are created on first use, so the store is safe to open against a database that
has never seen the companion before.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..storage.db import Database
from .models import DeviceStatus, MobileScope, PairedDevice, PairingRequest
from .schema import apply


def _scopes(value: str) -> tuple[MobileScope, ...]:
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return ()
    scopes: list[MobileScope] = []
    for item in parsed if isinstance(parsed, list) else []:
        try:
            scopes.append(MobileScope(item))
        except ValueError:
            continue
    return tuple(scopes)


def _dump_scopes(scopes: tuple[MobileScope, ...]) -> str:
    return json.dumps(sorted(scope.value for scope in scopes))


class MobileStore:
    """The paired devices and the pairing requests."""

    def __init__(self, db: Database) -> None:
        self.db = db
        apply(db.conn)

    # ------------------------------------------------------------------ pairings
    def create_request(
        self,
        *,
        request_id: str,
        label: str,
        scopes: tuple[MobileScope, ...],
        created_at: float,
        expires_at: float,
    ) -> PairingRequest:
        """Record a pairing request that is waiting for the owner."""
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO mobile_pairings (request_id, label, status, code_fingerprint, scopes, '
                'created_at, expires_at, consumed_at) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)',
                (
                    request_id,
                    label,
                    DeviceStatus.REQUESTED.value,
                    None,
                    _dump_scopes(scopes),
                    created_at,
                    expires_at,
                ),
            )
        return PairingRequest(
            request_id=request_id,
            label=label,
            status=DeviceStatus.REQUESTED,
            scopes=scopes,
            created_at=created_at,
            expires_at=expires_at,
        )

    def approve_request(
        self,
        request_id: str,
        *,
        code_fingerprint: str,
        scopes: tuple[MobileScope, ...],
        expires_at: float,
    ) -> bool:
        """Attach the owner code fingerprint to a waiting request."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE mobile_pairings SET status = ?, code_fingerprint = ?, scopes = ?, expires_at = ? '
                'WHERE request_id = ? AND status = ?',
                (
                    DeviceStatus.APPROVED.value,
                    code_fingerprint,
                    _dump_scopes(scopes),
                    expires_at,
                    request_id,
                    DeviceStatus.REQUESTED.value,
                ),
            )
            return cur.rowcount > 0

    def consume_request(self, request_id: str, *, consumed_at: float) -> bool:
        """Mark a request as used. A pairing code is single use."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE mobile_pairings SET status = ?, consumed_at = ? '
                'WHERE request_id = ? AND status = ?',
                (DeviceStatus.PAIRED.value, consumed_at, request_id, DeviceStatus.APPROVED.value),
            )
            return cur.rowcount > 0

    def get_request(self, request_id: str) -> PairingRequest | None:
        row = self.db.one('SELECT * FROM mobile_pairings WHERE request_id = ?', (request_id,))
        if row is None:
            return None
        return PairingRequest(
            request_id=row['request_id'],
            label=row['label'],
            status=DeviceStatus(row['status']),
            scopes=_scopes(row['scopes']),
            created_at=float(row['created_at']),
            expires_at=float(row['expires_at']),
            consumed_at=row['consumed_at'],
        )

    def request_code_fingerprint(self, request_id: str) -> str | None:
        row = self.db.one('SELECT code_fingerprint FROM mobile_pairings WHERE request_id = ?', (request_id,))
        if row is None:
            return None
        return row['code_fingerprint']

    # ------------------------------------------------------------------- devices
    def upsert_device(self, device: PairedDevice) -> None:
        """Insert or replace one device row."""
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO mobile_devices (device_id, label, status, token_fingerprint, scopes, '
                'created_at, expires_at, revoked_at, last_seen_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) '
                'ON CONFLICT(device_id) DO UPDATE SET label = excluded.label, status = excluded.status, '
                'token_fingerprint = excluded.token_fingerprint, scopes = excluded.scopes, '
                'created_at = excluded.created_at, expires_at = excluded.expires_at, '
                'revoked_at = excluded.revoked_at, last_seen_at = excluded.last_seen_at',
                (
                    device.device_id,
                    device.label,
                    device.status.value,
                    device.token_fingerprint,
                    _dump_scopes(device.scopes),
                    device.created_at,
                    device.expires_at,
                    device.revoked_at,
                    device.last_seen_at,
                ),
            )

    def get_device(self, device_id: str) -> PairedDevice | None:
        row = self.db.one('SELECT * FROM mobile_devices WHERE device_id = ?', (device_id,))
        if row is None:
            return None
        return self._row_to_device(row)

    def list_devices(self) -> list[PairedDevice]:
        rows = self.db.query('SELECT * FROM mobile_devices ORDER BY created_at')
        return [self._row_to_device(row) for row in rows]

    def revoke_device(self, device_id: str, *, revoked_at: float) -> bool:
        """Revoke a device. A revoked device can never authenticate again."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE mobile_devices SET status = ?, revoked_at = ? WHERE device_id = ?',
                (DeviceStatus.REVOKED.value, revoked_at, device_id),
            )
            return cur.rowcount > 0

    def touch_device(self, device_id: str, *, seen_at: float) -> None:
        """Record that the device was seen."""
        with self.db.tx() as cur:
            cur.execute('UPDATE mobile_devices SET last_seen_at = ? WHERE device_id = ?', (seen_at, device_id))

    @staticmethod
    def _row_to_device(row: sqlite3.Row) -> PairedDevice:
        return PairedDevice(
            device_id=row['device_id'],
            label=row['label'],
            status=DeviceStatus(row['status']),
            scopes=_scopes(row['scopes']),
            token_fingerprint=row['token_fingerprint'],
            created_at=float(row['created_at']),
            expires_at=float(row['expires_at']),
            revoked_at=row['revoked_at'],
            last_seen_at=row['last_seen_at'],
        )

    # ------------------------------------------------------------------- counts
    def counts(self) -> dict[str, Any]:
        """How many devices exist in each state."""
        rows = self.db.query('SELECT status, COUNT(*) AS total FROM mobile_devices GROUP BY status')
        counts = {status.value: 0 for status in DeviceStatus}
        for row in rows:
            counts[row['status']] = int(row['total'])
        return counts


__all__ = ['MobileStore']
