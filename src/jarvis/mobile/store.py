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
from .binding import BindAuthorisation
from .models import DeviceStatus, MobileScope, PairedDevice, PairingRequest
from .schema import apply, apply_transport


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
        self._transport_ready = False
        apply(db.conn)

    def _ensure_transport_tables(self) -> None:
        """Create the transport tables the first time the transport is used."""
        if self._transport_ready:
            return
        apply_transport(self.db.conn)
        self._transport_ready = True

    def _optional_query(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        """A query that tolerates a transport table that was never created."""
        try:
            return self.db.query(sql, params)
        except sqlite3.OperationalError as error:
            if 'no such table' in str(error):
                return []
            raise

    def _optional_one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        """A single row query that tolerates a transport table that was never created."""
        try:
            return self.db.one(sql, params)
        except sqlite3.OperationalError as error:
            if 'no such table' in str(error):
                return None
            raise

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

    def list_requests(self, status: DeviceStatus | None = None) -> list[PairingRequest]:
        """Every pairing request, optionally only the ones in one state."""
        if status is None:
            rows = self.db.query('SELECT * FROM mobile_pairings ORDER BY created_at')
        else:
            rows = self.db.query(
                'SELECT * FROM mobile_pairings WHERE status = ? ORDER BY created_at',
                (status.value,),
            )
        return [
            PairingRequest(
                request_id=row['request_id'],
                label=row['label'],
                status=DeviceStatus(row['status']),
                scopes=_scopes(row['scopes']),
                created_at=float(row['created_at']),
                expires_at=float(row['expires_at']),
                consumed_at=row['consumed_at'],
            )
            for row in rows
        ]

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

    # ----------------------------------------------------------- request nonces
    def claim_nonce(self, device_id: str, nonce: str, *, used_at: float, expires_at: float) -> bool:
        """Claim a signed-request nonce for one device.

        Returns False when the nonce was already used, so a captured signed
        request cannot be replayed.
        """
        self._ensure_transport_tables()
        with self.db.tx() as cur:
            cur.execute(
                'INSERT OR IGNORE INTO mobile_request_nonces (device_id, nonce, used_at, expires_at) '
                'VALUES (?, ?, ?, ?)',
                (device_id, nonce, used_at, expires_at),
            )
            return cur.rowcount > 0

    def prune_nonces(self, *, before: float) -> int:
        """Drop the nonces that can no longer be replayed. Returns how many went."""
        with self.db.tx() as cur:
            cur.execute('DELETE FROM mobile_request_nonces WHERE expires_at <= ?', (before,))
            return max(cur.rowcount, 0)

    # ------------------------------------------------------- bind authorisations
    def record_bind_authorisation(self, authorisation: BindAuthorisation) -> None:
        """Record (or replace) the owner authorisation for one bind address."""
        self._ensure_transport_tables()
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO mobile_bind_authorisations '
                '(bind_host, owner_id, reason, authorised_at, expires_at, revoked_at) '
                'VALUES (?, ?, ?, ?, ?, ?) '
                'ON CONFLICT(bind_host) DO UPDATE SET owner_id = excluded.owner_id, '
                'reason = excluded.reason, authorised_at = excluded.authorised_at, '
                'expires_at = excluded.expires_at, revoked_at = excluded.revoked_at',
                (
                    authorisation.bind_host.strip().lower(),
                    authorisation.owner_id,
                    authorisation.reason,
                    authorisation.authorised_at,
                    authorisation.expires_at,
                    authorisation.revoked_at,
                ),
            )

    def get_bind_authorisation(self, bind_host: str) -> BindAuthorisation | None:
        """The recorded authorisation for one address, if there is one."""
        row = self._optional_one(
            'SELECT * FROM mobile_bind_authorisations WHERE bind_host = ?',
            (str(bind_host).strip().lower(),),
        )
        if row is None:
            return None
        return self._row_to_bind_authorisation(row)

    def list_bind_authorisations(self) -> list[BindAuthorisation]:
        """Every recorded bind authorisation."""
        rows = self._optional_query('SELECT * FROM mobile_bind_authorisations ORDER BY authorised_at')
        return [self._row_to_bind_authorisation(row) for row in rows]

    def revoke_bind_authorisation(self, bind_host: str, *, revoked_at: float) -> bool:
        """Revoke the authorisation for one address. A revoked bind is refused."""
        self._ensure_transport_tables()
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE mobile_bind_authorisations SET revoked_at = ? WHERE bind_host = ?',
                (revoked_at, str(bind_host).strip().lower()),
            )
            return cur.rowcount > 0

    @staticmethod
    def _row_to_bind_authorisation(row: sqlite3.Row) -> BindAuthorisation:
        return BindAuthorisation(
            bind_host=row['bind_host'],
            owner_id=row['owner_id'],
            reason=row['reason'],
            authorised_at=float(row['authorised_at']),
            expires_at=float(row['expires_at']),
            revoked_at=row['revoked_at'],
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
