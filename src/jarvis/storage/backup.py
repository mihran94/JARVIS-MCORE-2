"""Backup, restore and retention for the owner-controlled SQLite state.

Why this exists: the state database holds the durable task queue, approvals, evidence and
the audit chain. Losing it loses the record of what JARVIS was asked to do and what it
did. This module gives the owner a reviewed, verifiable copy and a restore path that
refuses to guess.

Design rules
------------
* A backup is taken with SQLite's ``VACUUM INTO``, so it is a consistent snapshot even
  while the WAL is active. Copying the file would not be.
* Every backup is accompanied by a manifest holding its SHA-256, size, schema version,
  row counts and the audit-chain verdict. A backup whose checksum does not match its
  manifest is never restored.
* Restore is atomic (write beside the target, then replace), refuses to overwrite an
  existing database unless ``force`` is set, refuses a symlink or reparse-point target,
  and removes stale ``-wal`` / ``-shm`` sidecars so the restored file cannot be silently
  merged with the old write-ahead log.
* Retention deletes by count and by age, and never deletes the most recent backup.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..audit.log import AuditLog
from ..core.errors import Refused, UnsafePath
from ..core.ids import new_id
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT, checked_directory
from .db import Database

BACKUP_SUFFIX = '.sqlite3'
MANIFEST_SUFFIX = '.manifest.json'


@dataclass(frozen=True)
class BackupManifest:
    backup_id: str
    label: str
    created_at: float
    source: str
    schema_version: int
    size_bytes: int
    sha256: str
    audit_chain: dict[str, Any]
    counts: dict[str, int]
    file: str
    note: str = ''

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class _ReadOnlyDatabase:
    """Adapter giving :class:`AuditLog` a read-only connection.

    ``Database`` configures WAL on open, which is a write; a backup must be inspected
    without being modified, so this exposes only the read methods the audit verifier uses.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        row = self.one(sql, params)
        return None if row is None else row[0]


def _open_readonly(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _assert_plain_file(path: Path) -> None:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        raise UnsafePath(f'Refusing to use a symlink or reparse point: {path}')
    if not stat.S_ISREG(info.st_mode):
        raise UnsafePath(f'Not a regular file: {path}')


def _inspect(path: Path) -> dict[str, Any]:
    """Read the facts a manifest records, without modifying the database."""
    conn = _open_readonly(path)
    try:
        integrity = conn.execute('PRAGMA integrity_check').fetchone()[0]
        try:
            schema_version = int(conn.execute('SELECT COALESCE(MAX(version), 0) FROM schema_migrations').fetchone()[0])
        except sqlite3.OperationalError:
            schema_version = 0
        counts: dict[str, int] = {}
        for table in ('tasks', 'actions', 'approvals', 'evidence', 'audit_events'):
            try:
                counts[table] = int(conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0])  # noqa: S608 - fixed table list
            except sqlite3.OperationalError:
                counts[table] = 0
        chain = AuditLog(_ReadOnlyDatabase(conn)).verify_chain()
    finally:
        conn.close()
    return {
        'integrity': integrity,
        'schema_version': schema_version,
        'counts': counts,
        'audit_chain': chain,
    }


def create_backup(
    db: Database,
    dest_dir: Path,
    *,
    label: str = 'manual',
    now_ts: float | None = None,
    note: str = '',
) -> BackupManifest:
    """Write a consistent snapshot plus its manifest. Returns the manifest."""
    stamp = time.time() if now_ts is None else now_ts
    if not label or not label.replace('-', '').replace('_', '').isalnum():
        raise Refused('label must be alphanumeric with - or _')
    dest = checked_directory(Path(dest_dir), create=True)
    backup_id = new_id('bkp')
    stamp_text = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(stamp))
    target = dest / f'state-{label}-{stamp_text}-{backup_id}{BACKUP_SUFFIX}'
    if target.exists():
        raise Refused(f'backup destination already exists: {target}')

    db.conn.execute('VACUUM INTO ?', (str(target),))

    try:
        facts = _inspect(target)
    except sqlite3.Error as exc:
        target.unlink(missing_ok=True)
        raise Refused(f'the snapshot could not be inspected: {exc}') from exc
    if facts['integrity'] != 'ok':
        target.unlink(missing_ok=True)
        raise Refused(f'the snapshot failed its integrity check: {facts["integrity"]}')

    manifest = BackupManifest(
        backup_id=backup_id,
        label=label,
        created_at=stamp,
        source=str(db.path),
        schema_version=facts['schema_version'],
        size_bytes=target.stat().st_size,
        sha256=_sha256(target),
        audit_chain=facts['audit_chain'],
        counts=facts['counts'],
        file=target.name,
        note=note,
    )
    manifest_path = dest / f'{target.stem}{MANIFEST_SUFFIX}'
    manifest_path.write_text(json.dumps(manifest.as_dict(), indent=2, sort_keys=True), encoding='utf-8')
    return manifest


def read_manifest(backup_path: Path) -> BackupManifest:
    manifest_path = Path(backup_path).with_suffix(MANIFEST_SUFFIX)
    if not manifest_path.is_file():
        raise Refused(f'no manifest accompanies {backup_path}')
    data = json.loads(manifest_path.read_text(encoding='utf-8'))
    return BackupManifest(**data)


def verify_backup(backup_path: Path) -> dict[str, Any]:
    """Recompute every recorded fact. A mismatch is reported, never repaired."""
    path = Path(backup_path)
    if not path.is_file():
        raise Refused(f'no such backup: {path}')
    _assert_plain_file(path)
    manifest = read_manifest(path)
    actual_sha = _sha256(path)
    problems: list[str] = []
    # The checksum and the size are checked first and are never skipped. A tampered
    # backup that also happens to be unreadable must still be reported as tampered:
    # the checksum is the primary integrity fact and it does not depend on the file
    # being a readable database.
    if actual_sha != manifest.sha256:
        problems.append('checksum does not match the manifest')
    if path.stat().st_size != manifest.size_bytes:
        problems.append('size does not match the manifest')
    try:
        facts = _inspect(path)
    except sqlite3.Error as exc:
        # A backup that is not even a readable database is a verification failure, not a
        # crash: the caller must still get a refusal it can show the owner.
        return {
            'ok': False,
            'problems': [*problems, f'the backup is not a readable SQLite database: {exc}'],
            'sha256': actual_sha,
            'manifest': manifest.as_dict(),
            'inspected': {},
        }
    if facts['integrity'] != 'ok':
        problems.append(f'integrity check reported {facts["integrity"]}')
    if facts['schema_version'] != manifest.schema_version:
        problems.append('schema version does not match the manifest')
    if not facts['audit_chain'].get('intact'):
        problems.append('the audit chain in the backup is broken')
    return {
        'ok': not problems,
        'problems': problems,
        'sha256': actual_sha,
        'manifest': manifest.as_dict(),
        'inspected': facts,
    }


def restore_backup(
    backup_path: Path,
    target: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Restore a verified backup onto ``target``.

    Refuses an unverified backup, an existing target without ``force``, and a target that
    is a symlink or reparse point. Stale WAL/SHM sidecars are removed so the restored
    database cannot be merged with the previous write-ahead log.
    """
    source = Path(backup_path)
    report = verify_backup(source)
    if not report['ok']:
        raise Refused(f'refusing to restore an unverified backup: {"; ".join(report["problems"])}')

    destination = Path(target)
    if destination.exists():
        _assert_plain_file(destination)
    if destination.exists() and not force:
        raise Refused(f'{destination} already exists; pass force=True to replace it')
    parent = checked_directory(destination.parent, create=True)

    temporary = parent / f'.{destination.name}.restore-{new_id("rst")}'
    try:
        temporary.write_bytes(source.read_bytes())
        _assert_plain_file(temporary)
        for sidecar in (f'{destination}-wal', f'{destination}-shm'):
            Path(sidecar).unlink(missing_ok=True)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)

    return {
        'restored': str(destination),
        'from': str(source),
        'schema_version': report['manifest']['schema_version'],
        'counts': report['inspected']['counts'],
        'audit_chain': report['inspected']['audit_chain'],
    }


def prune_backups(
    dest_dir: Path,
    *,
    keep: int = 5,
    max_age_seconds: float | None = None,
    now_ts: float | None = None,
) -> list[str]:
    """Delete old backups by count and by age. The newest backup is never deleted."""
    if keep < 1:
        raise Refused('keep must be at least 1')
    directory = Path(dest_dir)
    if not directory.is_dir():
        return []
    stamp = time.time() if now_ts is None else now_ts
    entries = sorted(
        (path for path in directory.glob(f'*{BACKUP_SUFFIX}') if path.is_file()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    removed: list[str] = []
    for index, path in enumerate(entries):
        if index < keep:
            continue
        too_old = max_age_seconds is not None and (stamp - path.stat().st_mtime) > max_age_seconds
        if index >= keep and (max_age_seconds is None or too_old):
            manifest = path.with_suffix(MANIFEST_SUFFIX)
            path.unlink(missing_ok=True)
            manifest.unlink(missing_ok=True)
            removed.append(path.name)
    return removed


def list_backups(dest_dir: Path) -> list[dict[str, Any]]:
    directory = Path(dest_dir)
    if not directory.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(directory.glob(f'*{BACKUP_SUFFIX}')):
        try:
            manifest = read_manifest(path)
        except (Refused, ValueError, TypeError):
            out.append({'file': path.name, 'manifest': None, 'problem': 'manifest missing or unreadable'})
            continue
        out.append({'file': path.name, 'manifest': manifest.as_dict(), 'problem': None})
    return out


__all__ = [
    'BackupManifest',
    'create_backup',
    'list_backups',
    'prune_backups',
    'read_manifest',
    'restore_backup',
    'verify_backup',
]
