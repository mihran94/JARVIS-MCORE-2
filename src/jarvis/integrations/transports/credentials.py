"""The credential store of the Google authorisation.

The store is injected. It is the only place where a token may exist, and the store
keeps it out of the source, out of a log and out of a URL. The value that travels
through the rest of the package is a fingerprint.
"""

from __future__ import annotations

import contextlib
import json
import os
import stat
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ...core.clock import now as clock_now
from ...core.errors import UnsafePath
from ...core.paths import checked_directory

#: A token is refreshed this many seconds before it expires.
REFRESH_MARGIN_SECONDS = 120.0


@dataclass(frozen=True)
class StoredToken:
    """One authorised Google account.

    The secrets are hidden from the representation, so an accidental print or a
    traceback cannot leak them.
    """

    account: str
    access_token: str = field(repr=False)
    refresh_token: str | None = field(default=None, repr=False)
    scopes: tuple[str, ...] = ()
    expires_at: float | None = None
    obtained_at: float = 0.0

    def is_expired(self, now: float) -> bool:
        """True when the access token is past its expiry."""
        return self.expires_at is not None and self.expires_at <= now

    def needs_refresh(self, now: float, margin: float = REFRESH_MARGIN_SECONDS) -> bool:
        """True when the access token is expired or expires within the margin."""
        if self.expires_at is None:
            return False
        return self.expires_at - now <= margin

    def as_dict(self) -> dict[str, Any]:
        """A view without any secret."""
        return {
            'account': self.account,
            'scopes': list(self.scopes),
            'expires_at': self.expires_at,
            'obtained_at': self.obtained_at,
            'has_refresh_token': bool(self.refresh_token),
        }


class CredentialStore(Protocol):
    """Where an authorised account lives between runs."""

    def load(self, account: str) -> StoredToken | None:
        """The stored grant of an account, or None."""

    def save(self, token: StoredToken) -> None:
        """Store or replace the grant of an account."""

    def forget(self, account: str) -> None:
        """Remove the grant of an account for good."""


class InMemoryCredentialStore:
    """A credential store that lives in the process only.

    It is the default for tests and for an owner who does not want a token on disk.
    """

    def __init__(self) -> None:
        self._tokens: dict[str, StoredToken] = {}

    def load(self, account: str) -> StoredToken | None:
        """The stored grant of an account, or None."""
        return self._tokens.get(account)

    def save(self, token: StoredToken) -> None:
        """Store the grant of an account."""
        self._tokens[token.account] = token

    def forget(self, account: str) -> None:
        """Remove the grant of an account."""
        self._tokens.pop(account, None)

    def accounts(self) -> tuple[str, ...]:
        """The accounts that hold a grant."""
        return tuple(sorted(self._tokens))


class JsonCredentialStore:
    """A credential store that keeps the grant in an owner-private file.

    The file is written with owner-only permissions and replaced atomically, so a
    crash cannot leave a half written token behind. A symlink is refused: the token
    must never land somewhere the owner did not choose.
    """

    def __init__(self, path: Path | str, *, clock: Callable[[], float] = clock_now):
        self.path = Path(path)
        self.clock = clock

    def _read(self) -> dict[str, Any]:
        try:
            raw = self.path.read_text(encoding='utf-8')
        except FileNotFoundError:
            return {}
        except OSError:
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

    def _check_path(self) -> None:
        if self.path.is_symlink():
            raise UnsafePath(f'The credential file must not be a symlink: {self.path}')

    def load(self, account: str) -> StoredToken | None:
        """The stored grant of an account, or None."""
        self._check_path()
        entry = self._read().get(account)
        if not isinstance(entry, dict):
            return None
        access_token = entry.get('access_token')
        if not isinstance(access_token, str) or not access_token:
            return None
        refresh_token = entry.get('refresh_token')
        scopes = entry.get('scopes')
        return StoredToken(
            account=account,
            access_token=access_token,
            refresh_token=refresh_token if isinstance(refresh_token, str) else None,
            scopes=tuple(scopes) if isinstance(scopes, list) else (),
            expires_at=entry.get('expires_at'),
            obtained_at=entry.get('obtained_at', 0.0),
        )

    def save(self, token: StoredToken) -> None:
        """Store the grant of an account."""
        self._check_path()
        payload = self._read()
        payload[token.account] = {
            'access_token': token.access_token,
            'refresh_token': token.refresh_token,
            'scopes': list(token.scopes),
            'expires_at': token.expires_at,
            'obtained_at': token.obtained_at or self.clock(),
        }
        self._write(payload)

    def forget(self, account: str) -> None:
        """Remove the grant of an account."""
        self._check_path()
        payload = self._read()
        if account in payload:
            del payload[account]
            self._write(payload)


__all__ = [
    'REFRESH_MARGIN_SECONDS',
    'CredentialStore',
    'InMemoryCredentialStore',
    'JsonCredentialStore',
    'StoredToken',
]
