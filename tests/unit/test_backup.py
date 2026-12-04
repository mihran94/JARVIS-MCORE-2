"""Backup, restore and retention regressions.

The invariants: a backup is a consistent snapshot with a manifest; a backup whose
checksum, size, schema version, integrity or audit chain does not match is never
restored; restore never silently overwrites and never merges a stale write-ahead log;
retention never deletes the newest backup.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.errors import Refused, UnsafePath
from jarvis.storage.backup import (
    create_backup,
    list_backups,
    prune_backups,
    read_manifest,
    restore_backup,
    verify_backup,
)
from support import REPORT_GOAL, approve_all, pending_actions


@pytest.fixture
def populated_app(tmp_path: Path):
    with App.open(tmp_path / 'data') as app:
        task = app.orchestrator.submit(REPORT_GOAL)
        if pending_actions(task):
            task = approve_all(app.orchestrator, task)
        app.orchestrator.run(task['task']['task_id'])
        yield app


def test_a_backup_is_a_verified_snapshot_with_a_manifest(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='nightly', now_ts=1_700_000_000)
    backup = tmp_path / 'backups' / manifest.file

    assert backup.is_file()
    assert manifest.size_bytes == backup.stat().st_size
    assert manifest.schema_version >= 1
    assert manifest.counts['tasks'] == 1
    assert manifest.audit_chain['intact'] is True

    report = verify_backup(backup)
    assert report['ok'] is True, report['problems']
    assert report['sha256'] == manifest.sha256


def test_the_manifest_round_trips(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='manual', now_ts=1_700_000_000)
    reread = read_manifest(tmp_path / 'backups' / manifest.file)
    assert reread.as_dict() == manifest.as_dict()


def test_a_tampered_backup_is_reported_and_never_restored(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='manual', now_ts=1_700_000_000)
    backup = tmp_path / 'backups' / manifest.file

    data = bytearray(backup.read_bytes())
    data[len(data) // 2] ^= 0xFF
    backup.write_bytes(bytes(data))

    report = verify_backup(backup)
    assert report['ok'] is False
    assert any('checksum' in problem for problem in report['problems'])

    with pytest.raises(Refused):
        restore_backup(backup, tmp_path / 'restored.sqlite3', force=True)


def test_a_backup_with_a_broken_audit_chain_is_refused(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='manual', now_ts=1_700_000_000)
    backup = tmp_path / 'backups' / manifest.file

    # Rewrite the copy so the chain no longer verifies, then refresh the manifest checksum
    # so the only remaining problem is the chain itself.
    import sqlite3

    conn = sqlite3.connect(str(backup))
    conn.execute("UPDATE audit_events SET reason = 'tampered' WHERE seq = 1")
    conn.commit()
    conn.close()

    manifest_path = backup.with_suffix('.manifest.json')
    payload = json.loads(manifest_path.read_text(encoding='utf-8'))
    import hashlib

    payload['sha256'] = hashlib.sha256(backup.read_bytes()).hexdigest()
    payload['size_bytes'] = backup.stat().st_size
    manifest_path.write_text(json.dumps(payload), encoding='utf-8')

    report = verify_backup(backup)
    assert report['ok'] is False
    assert any('audit chain' in problem for problem in report['problems'])


def test_restore_refuses_to_overwrite_without_force(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='manual', now_ts=1_700_000_000)
    target = tmp_path / 'state.sqlite3'
    target.write_bytes(b'existing')

    with pytest.raises(Refused):
        restore_backup(tmp_path / 'backups' / manifest.file, target)

    assert target.read_bytes() == b'existing'


def test_restore_replaces_the_database_and_preserves_the_chain(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='manual', now_ts=1_700_000_000)
    target = tmp_path / 'restored' / 'state.sqlite3'

    result = restore_backup(tmp_path / 'backups' / manifest.file, target)

    assert Path(result['restored']).is_file()
    assert result['audit_chain']['intact'] is True
    assert result['counts']['tasks'] == 1

    from jarvis.audit.log import AuditLog
    from jarvis.storage.db import Database

    restored = Database(target)
    try:
        assert AuditLog(restored).verify_chain()['intact'] is True
        assert restored.scalar('SELECT COUNT(*) FROM tasks') == 1
    finally:
        restored.close()


def test_restore_removes_a_stale_write_ahead_log(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='manual', now_ts=1_700_000_000)
    target = tmp_path / 'restored' / 'state.sqlite3'
    target.parent.mkdir(parents=True, exist_ok=True)
    (target.parent / 'state.sqlite3-wal').write_bytes(b'stale wal')

    restore_backup(tmp_path / 'backups' / manifest.file, target, force=True)

    assert not (target.parent / 'state.sqlite3-wal').exists()


def test_restore_refuses_a_symlink_target(populated_app, tmp_path: Path) -> None:
    manifest = create_backup(populated_app.db, tmp_path / 'backups', label='manual', now_ts=1_700_000_000)
    real = tmp_path / 'real.sqlite3'
    real.write_bytes(b'x')
    link = tmp_path / 'link.sqlite3'
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip('symlinks are unavailable here')

    with pytest.raises(UnsafePath):
        restore_backup(tmp_path / 'backups' / manifest.file, link, force=True)


def test_prune_keeps_the_newest_and_reports_what_it_removed(populated_app, tmp_path: Path) -> None:
    dest = tmp_path / 'backups'
    for index in range(5):
        create_backup(populated_app.db, dest, label=f'run{index}', now_ts=1_700_000_000 + index)
        # Distinct mtimes so ordering is deterministic.
        newest = sorted(dest.glob('*.sqlite3'))[-1]
        os.utime(newest, (1_700_000_000 + index, 1_700_000_000 + index))

    removed = prune_backups(dest, keep=2)

    assert len(removed) == 3
    remaining = sorted(path.name for path in dest.glob('*.sqlite3'))
    assert len(remaining) == 2
    # The newest backup survives.
    assert any('run4' in name for name in remaining)


def test_prune_never_deletes_the_only_backup(populated_app, tmp_path: Path) -> None:
    dest = tmp_path / 'backups'
    create_backup(populated_app.db, dest, label='only', now_ts=1_700_000_000)
    assert prune_backups(dest, keep=1) == []
    assert len(list(dest.glob('*.sqlite3'))) == 1


def test_prune_rejects_a_keep_below_one(tmp_path: Path) -> None:
    with pytest.raises(Refused):
        prune_backups(tmp_path, keep=0)


def test_a_bad_label_is_refused(populated_app, tmp_path: Path) -> None:
    with pytest.raises(Refused):
        create_backup(populated_app.db, tmp_path / 'backups', label='../escape', now_ts=1_700_000_000)


def test_listing_reports_a_missing_manifest_honestly(populated_app, tmp_path: Path) -> None:
    dest = tmp_path / 'backups'
    manifest = create_backup(populated_app.db, dest, label='manual', now_ts=1_700_000_000)
    (dest / f'{Path(manifest.file).stem}.manifest.json').unlink()

    entries = list_backups(dest)
    assert len(entries) == 1
    assert entries[0]['manifest'] is None
    assert 'manifest' in entries[0]['problem']


def test_a_backup_without_a_manifest_cannot_be_restored(populated_app, tmp_path: Path) -> None:
    dest = tmp_path / 'backups'
    manifest = create_backup(populated_app.db, dest, label='manual', now_ts=1_700_000_000)
    (dest / f'{Path(manifest.file).stem}.manifest.json').unlink()

    with pytest.raises(Refused):
        restore_backup(dest / manifest.file, tmp_path / 'x.sqlite3', force=True)
