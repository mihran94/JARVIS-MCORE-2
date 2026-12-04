"""Safe filesystem primitives for the owner-controlled data root and workspace.

Windows findings that shaped this module
----------------------------------------
* ``Path.mkdir`` on an *existing* drive root such as ``C:\\`` raises
  ``PermissionError`` (WinError 5), **not** ``FileExistsError``. The Phase 0A
  starter called ``mkdir`` on every ancestor, so creating a data root anywhere
  on this machine always failed. Ancestors are now only created when absent.
* Directory junctions and directory symlinks both set
  ``FILE_ATTRIBUTE_REPARSE_POINT`` (0x400). Both are rejected anywhere on the
  resolved chain. Junctions can be created without administrator rights, so this
  control is genuinely exercised on Windows.
* ``os.path.abspath`` normalises ``..`` lexically. Because every component on the
  chain is verified to be a real directory, lexical and physical resolution agree
  for the paths this module accepts.
"""

from __future__ import annotations

import contextlib
import os
import re
import stat
from pathlib import Path

from .errors import UnsafePath

FILE_ATTRIBUTE_REPARSE_POINT = 0x400

#: Hard ceiling for any file a tool may create. Bounded output, per blueprint section 6.
MAX_FILE_BYTES = 1_048_576

SAFE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
SAFE_SUFFIX = re.compile(r'^\.[A-Za-z0-9]{1,10}$')
_WINDOWS_RESERVED = (
    {'CON', 'PRN', 'AUX', 'NUL'} | {f'COM{i}' for i in range(1, 10)} | {f'LPT{i}' for i in range(1, 10)}
)


def default_root() -> Path:
    """Per-user application data root, deliberately separate from the old JARVIS project."""
    base = os.getenv('LOCALAPPDATA') if os.name == 'nt' else None
    return Path(base or Path.home() / '.local' / 'share') / 'JarvisMCore2'


def is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def checked_directory(path: Path, create: bool = False) -> Path:
    """Return ``path`` after verifying every component is a real, non-reparse directory.

    Raises :class:`UnsafePath` on any symlink, junction, reparse point or non-directory
    component. With ``create=True`` missing components are created owner-private.
    """
    path = Path(os.path.abspath(path))
    for component in (*reversed(path.parents), path):
        if create and not component.exists():
            # Never call mkdir on an existing ancestor: on Windows a drive root exists
            # but raises PermissionError instead of FileExistsError.
            with contextlib.suppress(FileExistsError):
                component.mkdir(mode=0o700)
        info = component.lstat()
        if stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
            raise UnsafePath(f'Symlink or reparse-point directory rejected: {component}')
        if not stat.S_ISDIR(info.st_mode):
            raise UnsafePath(f'Expected a directory: {component}')
    return path


def is_reserved_device_name(path: Path | str) -> bool:
    """True when the final component is a reserved Windows device name.

    Worth checking explicitly: ``os.path.abspath`` maps ``...\\CON.txt`` to the device
    namespace ``\\\\.\\CON``, so a containment check alone reports a confusing "path escapes
    the permitted root" for what is really a reserved-name rejection.
    """
    name = Path(path).name
    return bool(name) and name.split('.')[0].upper() in _WINDOWS_RESERVED


def assert_within(root: Path, candidate: Path) -> Path:
    """Verify ``candidate`` is inside ``root`` after lexical normalisation."""
    root = Path(os.path.abspath(root))
    candidate = Path(os.path.abspath(candidate))
    try:
        candidate.relative_to(root)
    except ValueError:
        raise UnsafePath(f'Path escapes the permitted root: {candidate}') from None
    return candidate


def safe_new_file(root: Path, name: str, suffix: str = '') -> Path:
    """Resolve a *new* file directly inside ``root``.

    Rejects traversal, separators, reserved Windows device names, existing files and
    dangling links. Overwrite is never performed by any caller.
    """
    if not isinstance(name, str) or not SAFE_NAME.fullmatch(name):
        raise UnsafePath('File name must be 1-64 characters of A-Z a-z 0-9 . _ - and start alphanumeric')
    if name.endswith('.'):
        # Windows silently strips a trailing dot, so the created file would not match the
        # path the owner approved.
        raise UnsafePath('File name must not end with a dot; Windows would strip it')
    if is_reserved_device_name(name):
        raise UnsafePath('Reserved Windows device name rejected')
    if suffix and not SAFE_SUFFIX.fullmatch(suffix):
        raise UnsafePath('Invalid file suffix')
    root = checked_directory(root)
    target = root / f'{name}{suffix}'
    if target.parent != root:
        raise UnsafePath('Resolved parent is outside the permitted root')
    if target.exists() or target.is_symlink():
        raise UnsafePath('Destination already exists; overwrite is never performed')
    return target
