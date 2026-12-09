"""Redaction applied to audit metadata, tool output and every API response.

Two independent passes: sensitive *keys* are masked wholesale, and sensitive
*value shapes* (bearer tokens, common API key prefixes, JWTs) are masked wherever
they appear. This is a defence-in-depth filter, not a guarantee that arbitrary
free text cannot leak a secret.
"""

from __future__ import annotations

import re
from typing import Any

MASK = '[redacted]'
MAX_STRING = 2000
MAX_DEPTH = 8

SENSITIVE_KEY = re.compile(
    r'(?i)(pass(word|phrase)?|secret|token|api[_-]?key|authorization|auth[_-]?header|'
    r'cookie|session[_-]?id|credential|private[_-]?key|bearer|client[_-]?secret|refresh[_-]?token)'
)
SENSITIVE_VALUE = re.compile(
    r'(?i)(\bbearer\s+[A-Za-z0-9._\-]{12,}'
    r'|\bnvapi-[A-Za-z0-9._\-]{12,}'
    r'|\bsk-[A-Za-z0-9._\-]{12,}'
    r'|\bAIza[0-9A-Za-z_\-]{20,}'
    r'|\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}'
    r'|\bgh[pousr]_[A-Za-z0-9]{20,})'
)


def redact_text(text: str) -> str:
    if not isinstance(text, str):
        text = str(text)
    text = SENSITIVE_VALUE.sub(MASK, text)
    if len(text) > MAX_STRING:
        text = text[:MAX_STRING] + f'...[truncated {len(text) - MAX_STRING} chars]'
    return text


def redact(obj: Any, *, depth: int = 0) -> Any:
    """Deep-copy ``obj`` with secrets masked. Never mutates the input."""
    if depth > MAX_DEPTH:
        return '[depth-limit]'
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for key, value in obj.items():
            name = str(key)
            out[name] = MASK if SENSITIVE_KEY.search(name) else redact(value, depth=depth + 1)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact(value, depth=depth + 1) for value in obj]
    if isinstance(obj, str):
        return redact_text(obj)
    if obj is None or isinstance(obj, (int, float, bool)):
        return obj
    return redact_text(repr(obj))
