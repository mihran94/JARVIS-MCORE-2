"""Safe path primitives, including the Windows drive-root regression."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from jarvis.core.errors import UnsafePath
from jarvis.core.paths import assert_within, checked_directory, default_root, safe_new_file
from support import make_dir_link


def test_creates_missing_tree(tmp_path: Path):
    target = tmp_path / 'a' / 'b' / 'c'
    assert checked_directory(target, create=True) == Path(os.path.abspath(target))
    assert target.is_dir()


def test_existing_drive_root_ancestor_is_not_recreated(tmp_path: Path):
    """Regression: the Phase 0A starter called mkdir on every ancestor.

    On Windows an existing drive root such as ``C:\\`` raises PermissionError (WinError 5)
    rather than FileExistsError, so creating any data root failed. Ancestors must only be
    created when absent.
    """
    assert checked_directory(tmp_path, create=True) == Path(os.path.abspath(tmp_path))
    if os.name == 'nt':
        root = Path(os.path.abspath(tmp_path)).anchor
        assert checked_directory(root) == Path(root)


def test_rejects_junction_or_symlink_directory(tmp_path: Path):
    target = tmp_path / 'target'
    target.mkdir()
    link = tmp_path / 'link'
    if not make_dir_link(link, target):
        pytest.skip('directory link creation unavailable on this machine')
    with pytest.raises(UnsafePath):
        checked_directory(link)


def test_rejects_reparse_point_anywhere_on_the_chain(tmp_path: Path):
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'link'
    if not make_dir_link(link, real):
        pytest.skip('directory link creation unavailable on this machine')
    with pytest.raises(UnsafePath):
        checked_directory(link / 'nested' / 'deeper', create=True)


def test_rejects_file_where_directory_expected(tmp_path: Path):
    blocker = tmp_path / 'file'
    blocker.write_text('x')
    with pytest.raises(UnsafePath):
        checked_directory(blocker / 'child', create=True)


def test_default_root_is_per_user_appdata():
    root = default_root()
    assert root.name == 'JarvisMCore2'
    if os.name == 'nt':
        assert 'AppData' in str(root) or 'LOCALAPPDATA' in os.environ


# --------------------------------------------------------------- safe_new_file
def test_resolves_valid_name(tmp_path: Path):
    assert safe_new_file(tmp_path, 'report-1', '.json') == tmp_path / 'report-1.json'


@pytest.mark.parametrize(
    'name',
    [
        '../escape',
        '..',
        'a/b',
        'a\\b',
        '/absolute',
        'C:drive',
        '.hidden',
        'trailing.',
        'with space',
        'tab\tname',
        '',
        'x' * 65,
    ],
)
def test_rejects_unsafe_names(tmp_path: Path, name: str):
    with pytest.raises(UnsafePath):
        safe_new_file(tmp_path, name, '.txt')


@pytest.mark.parametrize('name', ['CON', 'con', 'NUL', 'COM1', 'LPT9', 'aux.txt'])
def test_rejects_reserved_windows_device_names(tmp_path: Path, name: str):
    with pytest.raises(UnsafePath):
        safe_new_file(tmp_path, name, '.txt')


def test_rejects_bad_suffix(tmp_path: Path):
    with pytest.raises(UnsafePath):
        safe_new_file(tmp_path, 'ok', '.tar.gz')
    with pytest.raises(UnsafePath):
        safe_new_file(tmp_path, 'ok', 'no-dot')


def test_rejects_existing_destination(tmp_path: Path):
    (tmp_path / 'taken.txt').write_text('keep')
    with pytest.raises(UnsafePath):
        safe_new_file(tmp_path, 'taken', '.txt')


def test_rejects_reparse_point_destination(tmp_path: Path):
    """A destination that is itself a junction must never be written through."""
    target = tmp_path / 'real-dir'
    target.mkdir()
    link = tmp_path / 'link.txt'
    if not make_dir_link(link, target):
        pytest.skip('directory link creation unavailable on this machine')
    with pytest.raises(UnsafePath):
        safe_new_file(tmp_path, 'link', '.txt')


# ---------------------------------------------------------------- assert_within
def test_assert_within_accepts_child(tmp_path: Path):
    assert assert_within(tmp_path, tmp_path / 'a' / 'b.txt') == tmp_path / 'a' / 'b.txt'


@pytest.mark.parametrize('candidate', ['../outside.txt', '..', '../../etc/passwd'])
def test_assert_within_rejects_escape(tmp_path: Path, candidate: str):
    with pytest.raises(UnsafePath):
        assert_within(tmp_path / 'root', (tmp_path / 'root' / candidate))
