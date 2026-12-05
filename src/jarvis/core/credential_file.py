"""An owner-private credential file.

The voice package deliberately imports only a handful of standard modules, so the
file-backed store lives here instead: it needs json, stat, tempfile and pathlib.

The file is written with owner-only permissions and replaced atomically, so a crash
cannot leave a half-written secret behind, and a symlink is refused so the secret can
never land somewhere the owner did not choose. Nothing here ever prints, logs or
echoes a value: has() answers with a boolean, and the file is read only by get().

On Windows the POSIX mode is not a protection: Windows answers with the read-only
attribute and leaves access to the access-control list. There the file is protected by
the list it inherits from the owner's private data directory, and this store never
widens that list.
"""

from __future__ import annotations

import contextlib
import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Any

from .errors import UnsafePath, ValidationFailed
from .paths import checked_directory

#: The scope a provider credential belongs to.
DEFAULT_SCOPE = 'voice'


class FileCredentialStore:
    """A credential store that keeps each secret in an owner-private file."""

    def __init__(self, path: Path | str, *, scope: str = DEFAULT_SCOPE):
        self.path = Path(path)
        self.scope = scope

    def _check_path(self) -> None:
        if self.path.is_symlink():
            raise UnsafePath(f'The credential file must not be a symlink: {self.path}')

    def _read(self) -> dict[str, Any]:
        try:
            raw = self.path.read_text(encoding='utf-8')
        except (FileNotFoundError, OSError):
            return {}
        try:
            payload = json.loads(raw)
        except ValueError:
            return {}
        return payload if isinstance(payload, dict) else {}

    def _write(self, payload: dict[str, Any]) -> None:
        directory = checked_directory(self.path.parent, create=True)
        handle, temporary = tempfile.mkstemp(dir=str(directory), prefix='.credentials-', suffix='.tmp')
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                json.dump(payload, stream, indent=2, sort_keys=True)
            os.replace(temporary, self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)

    def _key(self, provider_id: str, scope: str) -> str:
        return f'{scope}:{provider_id}'

    def get(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> str | None:
        self._check_path()
        entry = self._read().get(self._key(provider_id, scope))
        if not isinstance(entry, dict):
            return None
        value = entry.get('credential')
        return value if isinstance(value, str) and value.strip() else None

    def has(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> bool:
        return self.get(provider_id, scope) is not None

    def set(self, provider_id: str, value: str, *, scope: str = DEFAULT_SCOPE) -> None:
        """Store a credential. Refuses an empty value rather than storing a blank."""
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValidationFailed('A credential needs a provider id')
        if not isinstance(value, str) or not value.strip():
            raise ValidationFailed('A credential must be a non-empty string')
        self._check_path()
        payload = self._read()
        payload[self._key(provider_id, scope)] = {'credential': value}
        self._write(payload)

    def clear(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> bool:
        """Forget a credential. Returns whether one was there."""
        self._check_path()
        payload = self._read()
        key = self._key(provider_id, scope)
        if key not in payload:
            return False
        del payload[key]
        self._write(payload)
        return True

    def provider_ids(self, scope: str = DEFAULT_SCOPE) -> tuple[str, ...]:
        self._check_path()
        prefix = f'{scope}:'
        found = set()
        for key in self._read():
            if isinstance(key, str) and key.startswith(prefix):
                found.add(key[len(prefix):])
        return tuple(sorted(found))
