"""Opaque identifiers, nonces and token fingerprints."""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid

_ID_RE = re.compile(r'^[a-z]{3,8}_[0-9a-f]{32}$')
_PREFIX_RE = re.compile(r'^[a-z]{3,8}$')


def new_id(prefix: str) -> str:
    if not _PREFIX_RE.fullmatch(prefix):
        raise ValueError(f'invalid id prefix: {prefix!r}')
    return f'{prefix}_{uuid.uuid4().hex}'


def is_id(value: object, prefix: str | None = None) -> bool:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        return False
    return prefix is None or value.startswith(prefix + '_')


def new_nonce() -> str:
    return secrets.token_urlsafe(24)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_fingerprint(token: str) -> str:
    """Tokens are never stored; only this SHA-256 fingerprint is persisted."""
    return hashlib.sha256(token.encode('utf-8')).hexdigest()
