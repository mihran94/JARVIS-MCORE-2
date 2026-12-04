"""The backup/restore/retention CLI: real processes, real files, real refusals."""

from __future__ import annotations

import json
from pathlib import Path

from jarvis.__main__ import main
from support import REPORT_GOAL


def run(capsys, *args) -> tuple[int, dict | str]:
    code = main(list(args))
    captured = capsys.readouterr()
    text = captured.out.strip()
    try:
        return code, json.loads(text)
    except (TypeError, ValueError):
        return code, captured.err.strip() or text


def _populated_root(capsys, root: Path) -> None:
    assert run(capsys, '--root', str(root), 'submit', REPORT_GOAL)[0] == 0


def test_backup_then_verify_then_list(capsys, tmp_path: Path) -> None:
    root = tmp_path / 'data'
    _populated_root(capsys, root)

    code, manifest = run(capsys, '--root', str(root), 'backup', '--label', 'nightly')
    assert code == 0, manifest
    assert manifest['label'] == 'nightly'
    assert manifest['audit_chain']['intact'] is True

    backup_path = root / 'backups' / manifest['file']
    code, report = run(capsys, '--root', str(root), 'verify-backup', str(backup_path))
    assert code == 0, report
    assert report['ok'] is True

    code, listing = run(capsys, '--root', str(root), 'backups')
    assert code == 0
    assert any(entry['file'] == manifest['file'] for entry in listing['backups'])


def test_restore_into_a_fresh_root_preserves_the_audit_chain(capsys, tmp_path: Path) -> None:
    root = tmp_path / 'data'
    _populated_root(capsys, root)
    _, manifest = run(capsys, '--root', str(root), 'backup', '--label', 'manual')
    backup_path = root / 'backups' / manifest['file']

    target = tmp_path / 'restored' / 'state.sqlite3'
    code, result = run(capsys, '--root', str(root), 'restore', str(backup_path), '--target', str(target))
    assert code == 0, result
    assert result['audit_chain']['intact'] is True
    assert Path(result['restored']).is_file()


def test_restore_refuses_an_existing_database_without_force(capsys, tmp_path: Path) -> None:
    root = tmp_path / 'data'
    _populated_root(capsys, root)
    _, manifest = run(capsys, '--root', str(root), 'backup', '--label', 'manual')
    backup_path = root / 'backups' / manifest['file']

    target = tmp_path / 'taken.sqlite3'
    target.write_bytes(b'existing')
    code, message = run(capsys, '--root', str(root), 'restore', str(backup_path), '--target', str(target))
    assert code == 1
    assert 'force' in str(message)
    assert target.read_bytes() == b'existing'


def test_restore_refuses_a_tampered_backup(capsys, tmp_path: Path) -> None:
    root = tmp_path / 'data'
    _populated_root(capsys, root)
    _, manifest = run(capsys, '--root', str(root), 'backup', '--label', 'manual')
    backup_path = root / 'backups' / manifest['file']

    data = bytearray(backup_path.read_bytes())
    data[0] ^= 0xFF
    backup_path.write_bytes(bytes(data))

    code, message = run(
        capsys, '--root', str(root), 'restore', str(backup_path), '--target', str(tmp_path / 'x.sqlite3')
    )
    assert code == 1
    assert 'unverified' in str(message)


def test_verify_reports_a_tampered_backup(capsys, tmp_path: Path) -> None:
    root = tmp_path / 'data'
    _populated_root(capsys, root)
    _, manifest = run(capsys, '--root', str(root), 'backup', '--label', 'manual')
    backup_path = root / 'backups' / manifest['file']

    data = bytearray(backup_path.read_bytes())
    data[-1] ^= 0xFF
    backup_path.write_bytes(bytes(data))

    code, report = run(capsys, '--root', str(root), 'verify-backup', str(backup_path))
    assert code == 1
    assert report['ok'] is False
    assert report['problems']


def test_prune_keeps_the_newest_backup(capsys, tmp_path: Path) -> None:
    root = tmp_path / 'data'
    _populated_root(capsys, root)
    for index in range(3):
        run(capsys, '--root', str(root), 'backup', '--label', f'run{index}')

    code, result = run(capsys, '--root', str(root), 'prune-backups', '--keep', '1')
    assert code == 0
    assert len(result['removed']) == 2
    remaining = list((root / 'backups').glob('*.sqlite3'))
    assert len(remaining) == 1


def test_backup_maintenance_never_opens_the_live_database(capsys, tmp_path: Path) -> None:
    """``backups`` on a root that was never created must not create it."""
    root = tmp_path / 'never-created'
    code, listing = run(capsys, '--root', str(root), 'backups')
    assert code == 0
    assert listing['backups'] == []
    assert not root.exists()
