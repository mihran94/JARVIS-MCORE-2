"""Evidence producers. Nothing is reported as succeeded without one of these."""

from __future__ import annotations

import stat
from pathlib import Path

from ..core.clock import now
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT
from ..tasks.models import EvidenceRecord


def observation(
    *,
    action_id: str,
    kind: str,
    source: str,
    verifier: str,
    result: str = 'pass',
    detail: str | None = None,
    ref: str | None = None,
    checksum: str | None = None,
) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=new_id('evd'),
        action_id=action_id,
        kind=kind,
        source=source,
        observed_at=now(),
        ref=ref,
        checksum=checksum,
        verifier=verifier,
        result=result,
        detail=detail,
    )


def verify_written_file(*, action_id: str, path: Path, expected: bytes, verifier: str) -> EvidenceRecord:
    """Read the file back and prove it is a regular file holding exactly ``expected``."""
    try:
        info = path.lstat()
    except OSError as exc:
        return observation(
            action_id=action_id,
            kind='file',
            source=str(path),
            verifier=verifier,
            result='fail',
            detail=f'lstat failed: {exc}',
        )

    if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        return observation(
            action_id=action_id,
            kind='file',
            source=str(path),
            verifier=verifier,
            result='fail',
            detail='output is not a regular non-reparse file',
        )

    try:
        data = path.read_bytes()
    except OSError as exc:
        return observation(
            action_id=action_id,
            kind='file',
            source=str(path),
            verifier=verifier,
            result='fail',
            detail=f'read-back failed: {exc}',
        )

    if data != expected:
        return observation(
            action_id=action_id,
            kind='file',
            source=str(path),
            verifier=verifier,
            result='fail',
            ref=str(path),
            checksum=digest_bytes(data),
            detail='content mismatch on read-back',
        )

    return observation(
        action_id=action_id,
        kind='file',
        source=str(path),
        verifier=verifier,
        result='pass',
        ref=str(path),
        checksum=digest_bytes(data),
        detail=f'{len(data)} bytes read back and byte-identical',
    )
