"""Shared exclusive-create-and-verify helper for file-writing tools.

Every file effect in Phase 1 goes through here, so the guarantees are stated once:
the resolved path must equal the owner-approved path, the file is created exclusively
(never overwritten), it is fsynced, and it is read back and byte-compared before the
action may be reported as succeeded.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..core.errors import Refused, ToolFailed, UncertainEffect
from ..core.hashing import digest_bytes
from ..tasks.models import EvidenceRecord
from ..verification.verifier import verify_written_file
from .base import ToolContext


def create_verified_file(
    *,
    path: Path,
    payload: bytes,
    ctx: ToolContext,
    verifier: str,
    max_bytes: int,
) -> tuple[dict[str, Any], EvidenceRecord]:
    """Create ``path`` exclusively, fsync, then prove the bytes on disk.

    Raises :class:`ToolFailed` when nothing was written, and :class:`UncertainEffect`
    when a file exists but could not be completed or verified. A partially written file
    is never deleted and never retried automatically.
    """
    if ctx.approved_target is not None and str(path) != ctx.approved_target:
        raise Refused('Resolved path differs from the owner-approved path')
    if len(payload) > max_bytes:
        raise ToolFailed(f'Payload of {len(payload)} bytes exceeds the {max_bytes} byte ceiling')

    ctx.check_deadline()
    try:
        with path.open('xb') as handle:  # exclusive create: never overwrite
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise ToolFailed('Destination already exists; overwrite is never performed') from exc
    except OSError as exc:
        raise UncertainEffect(f'Write failed after the file was created; inspect {path}: {exc}') from exc

    evidence = verify_written_file(action_id=ctx.action_id, path=path, expected=payload, verifier=verifier)
    output: dict[str, Any] = {
        'path': str(path),
        'bytes': len(payload),
        'sha256': digest_bytes(payload),
        'verified': evidence.result == 'pass',
    }
    return output, evidence
