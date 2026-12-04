"""Canonical JSON hashing used for plan hashes, action hashes and the audit chain."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any


def canonical(obj: Any) -> bytes:
    """Deterministic JSON encoding: sorted keys, no spaces, ASCII-escaped."""
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str).encode('utf-8')


def digest(obj: Any) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_text(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def constant_time_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)
