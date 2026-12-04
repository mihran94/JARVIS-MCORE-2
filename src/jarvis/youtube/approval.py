"""Owner approval tokens for publication (YT-01 / F5-06).

Publication needs a separate, explicit owner approval. The token is minted once, is
shown to the owner once, and is never stored: only its SHA-256 fingerprint is kept, so
a stolen database cannot be turned into a publication.

A token is single use. It is consumed before the upload is attempted, so a failed
upload can never be retried with the same token.
"""

from __future__ import annotations

from ..core.clock import now
from ..core.errors import Refused
from ..core.hashing import constant_time_eq
from ..core.ids import new_id, new_token, token_fingerprint
from ..storage.db import Database
from .models import PUBLISH_SCOPE, ApprovalRecord
from .schema import apply as apply_schema

#: How long an approval token stays valid, in seconds.
DEFAULT_TTL_SECONDS = 900.0


class ApprovalService:
    """Mints, verifies and consumes the owner approval tokens."""

    def __init__(self, *, db: Database, clock=now) -> None:
        self.db = db
        self.clock = clock
        apply_schema(db.conn)

    def issue(
        self,
        *,
        bundle_id: str,
        owner_id: str,
        scope: str = PUBLISH_SCOPE,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
    ) -> str:
        """Mint a single-use approval token and return it.

        The token itself is returned once and is not stored. Only its fingerprint is
        persisted. The caller is responsible for showing it to the owner.
        """
        if not owner_id:
            raise Refused('an approval token must name the owner who approved it')
        if ttl_seconds <= 0:
            raise Refused('an approval token must have a positive lifetime')
        token = new_token()
        issued = self.clock()
        record = ApprovalRecord(
            approval_id=new_id('apr'),
            bundle_id=bundle_id,
            scope=scope,
            token_fingerprint=token_fingerprint(token),
            owner_id=owner_id,
            issued_at=issued,
            expires_at=issued + ttl_seconds,
            decision='approved',
        )
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO youtube_approvals (approval_id, bundle_id, scope, token_fingerprint, owner_id, '
                'issued_at, expires_at, consumed_at, decision) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)',
                (
                    record.approval_id,
                    record.bundle_id,
                    record.scope,
                    record.token_fingerprint,
                    record.owner_id,
                    record.issued_at,
                    record.expires_at,
                    record.decision,
                ),
            )
        return token

    def verify(self, *, bundle_id: str, token: str, scope: str = PUBLISH_SCOPE) -> ApprovalRecord:
        """Check a token against a bundle and a scope.

        Raises Refused when the token is unknown, was issued for another bundle, does
        not carry the scope, was not approved, has already been used or has expired.
        """
        if not token or not isinstance(token, str):
            raise Refused('no owner approval token was presented')
        fingerprint = token_fingerprint(token)
        row = self.db.one('SELECT * FROM youtube_approvals WHERE token_fingerprint = ?', (fingerprint,))
        if row is None:
            raise Refused('the owner approval token is not recognised')
        record = ApprovalRecord(
            approval_id=row['approval_id'],
            bundle_id=row['bundle_id'],
            scope=row['scope'],
            token_fingerprint=row['token_fingerprint'],
            owner_id=row['owner_id'],
            issued_at=float(row['issued_at']),
            expires_at=float(row['expires_at']),
            consumed_at=None if row['consumed_at'] is None else float(row['consumed_at']),
            decision=row['decision'],
        )
        if not constant_time_eq(record.token_fingerprint, fingerprint):
            raise Refused('the owner approval token is not recognised')
        if record.scope != scope:
            raise Refused(f'the owner approval token does not carry the {scope} scope')
        if record.bundle_id != bundle_id:
            raise Refused('the owner approval token was issued for a different bundle')
        if record.decision != 'approved':
            raise Refused('the owner did not approve this action')
        if record.consumed_at is not None:
            raise Refused('the owner approval token has already been used')
        if self.clock() > record.expires_at:
            raise Refused('the owner approval token has expired')
        return record

    def consume(self, record: ApprovalRecord) -> ApprovalRecord:
        """Consume a token so it can never be used again."""
        stamp = self.clock()
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE youtube_approvals SET consumed_at = ? WHERE approval_id = ? AND consumed_at IS NULL',
                (stamp, record.approval_id),
            )
        record.consumed_at = stamp
        return record

    def list_for_bundle(self, bundle_id: str) -> list[ApprovalRecord]:
        """Every approval issued for a bundle, oldest first."""
        rows = self.db.query(
            'SELECT * FROM youtube_approvals WHERE bundle_id = ? ORDER BY issued_at, approval_id',
            (bundle_id,),
        )
        records: list[ApprovalRecord] = []
        for row in rows:
            records.append(
                ApprovalRecord(
                    approval_id=row['approval_id'],
                    bundle_id=row['bundle_id'],
                    scope=row['scope'],
                    token_fingerprint=row['token_fingerprint'],
                    owner_id=row['owner_id'],
                    issued_at=float(row['issued_at']),
                    expires_at=float(row['expires_at']),
                    consumed_at=None if row['consumed_at'] is None else float(row['consumed_at']),
                    decision=row['decision'],
                )
            )
        return records
