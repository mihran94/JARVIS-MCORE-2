"""Atomic, owner-private JSON files.

The voice package may only import a small set of standard modules, so the
file-writing pattern lives here: an atomic replace needs json, stat, tempfile and
pathlib, and the voice package is not allowed any of them.

Two properties matter here and both are load-bearing:

* the file is **replaced atomically**, so a crash cannot leave a half-written
  settings file behind;
* the file is written with **owner-only permissions** on POSIX. On Windows the mode
  is not a protection - Windows answers with the read-only attribute and leaves
  access to the access-control list - so there the file inherits the list of the
  owner's private data directory, and this module never widens that list.

Nothing here prints, logs or echoes a value.
"""

from __future__ import annotations

import contextlib
import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Any

from .paths import checked_directory

#: Owner read and owner write, nothing else.
OWNER_PRIVATE_MODE = stat.S_IRUSR | stat.S_IWUSR


def read_json_object(path: Path | str) -> dict[str, Any]:
    """Read a JSON object.

    A missing file, an unreadable file or a file that does not hold a JSON object
    all answer with an empty mapping. A settings file that was truncated by a
    crash must not stop the owner from using the application.
    """
    target = Path(path)
    try:
        raw = target.read_text(encoding='utf-8')
    except (FileNotFoundError, OSError):
        return {}
    try:
        payload = json.loads(raw)
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def write_json_object(path: Path | str, payload: dict[str, Any]) -> Path:
    """Write a JSON object atomically, with owner-only permissions.

    The temporary file is created in the same directory, so the replace never
    crosses a filesystem boundary and stays atomic.
    """
    target = Path(path)
    directory = checked_directory(target.parent, create=True)
    handle, temporary = tempfile.mkstemp(dir=str(directory), prefix=f'.{target.name}-', suffix='.tmp')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    os.chmod(target, OWNER_PRIVATE_MODE)
    return target


__all__ = ['OWNER_PRIVATE_MODE', 'read_json_object', 'write_json_object']
