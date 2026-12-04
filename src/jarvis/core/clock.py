"""Time helpers. Storage is always UTC epoch seconds; display uses local time."""

from __future__ import annotations

import time
from datetime import UTC, datetime


def now() -> float:
    """UTC epoch seconds. Every persisted timestamp uses this."""
    return time.time()


def monotonic() -> float:
    """Monotonic clock for deadlines and elapsed measurement only."""
    return time.monotonic()


def to_utc_iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=UTC).isoformat(timespec='seconds')


def to_local_iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec='seconds')
