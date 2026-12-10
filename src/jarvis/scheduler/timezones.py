"""Timezone and daylight saving handling for the scheduler.

Storage is always UTC epoch seconds. A schedule entered as local wall-clock time is
converted once, at entry, and the timezone is stored with it so a recurring item can
be re-anchored to the same wall-clock time after a daylight saving change.

The conversion handles the two awkward cases explicitly: a local time that does not
exist because the clocks moved forward, and a local time that exists twice because
the clocks moved back. The first is moved to the first instant that exists, the second
resolves to the first of the two.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..core.errors import Refused
from .models import Recurrence

#: How many hours the resolver will search for an existing local time.
MAX_GAP_SEARCH_HOURS = 4


def resolve_timezone(name: str) -> ZoneInfo:
    """Return a timezone, refusing an unknown name.

    Windows has no system timezone database, so ``zoneinfo`` needs the ``tzdata``
    package there. The refusal therefore says what to install rather than only naming
    the zone, because "unknown timezone" on a correct name is otherwise baffling.
    """
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise Refused(
            f'Unknown timezone: {name!r}. If this is Windows, the tzdata package is required; '
            'install the pinned dependencies with '
            'python -m pip install --require-hashes -r requirements.lock.',
            code='unknown_timezone',
        ) from exc


def local_to_epoch(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    timezone: str,
    *,
    second: int = 0,
) -> float:
    """Convert a local wall-clock time into UTC epoch seconds.

    A local time that does not exist because the clocks moved forward is moved to the
    first time that does exist. A local time that exists twice resolves to the first
    of the two.
    """
    zone = resolve_timezone(timezone)
    naive = datetime(year, month, day, hour, minute, second)
    for hours in range(MAX_GAP_SEARCH_HOURS + 1):
        candidate = naive + timedelta(hours=hours)
        aware = candidate.replace(tzinfo=zone, fold=0)
        if aware.astimezone(UTC).astimezone(zone).replace(tzinfo=None) == candidate:
            return aware.timestamp()
    raise Refused(
        f'No valid local time for {naive.isoformat()} in {timezone}', code='nonexistent_local_time'
    )


def to_local(timestamp: float, timezone: str) -> datetime:
    """The local datetime of a UTC instant."""
    zone = resolve_timezone(timezone)
    return datetime.fromtimestamp(timestamp, tz=UTC).astimezone(zone)


def format_local(timestamp: float, timezone: str, *, fmt: str = '%Y-%m-%d %H:%M') -> str:
    """A local time as a short string, for the briefing and the HUD."""
    return to_local(timestamp, timezone).strftime(fmt)


def next_occurrence(
    due_at: float,
    recurrence: Recurrence,
    timezone: str,
) -> float | None:
    """The next occurrence of a recurring item, in UTC epoch seconds.

    Returns None for a non-recurring item or when the recurrence has no next
    occurrence.
    """
    if recurrence is Recurrence.NONE:
        return None
    zone = resolve_timezone(timezone)
    local = datetime.fromtimestamp(due_at, tz=UTC).astimezone(zone)
    if recurrence is Recurrence.DAILY:
        target = local + timedelta(days=1)
    elif recurrence is Recurrence.WEEKLY:
        target = local + timedelta(days=7)
    elif recurrence is Recurrence.WEEKDAYS:
        target = local + timedelta(days=1)
        while target.weekday() >= 5:
            target += timedelta(days=1)
    else:
        return None
    return local_to_epoch(
        target.year,
        target.month,
        target.day,
        target.hour,
        target.minute,
        timezone,
        second=target.second,
    )


def next_anchored_occurrence(anchor_at: float, recurrence: Recurrence, timezone: str, *, after: float) -> float:
    """Next daily/weekly wall-clock occurrence, skipping missed dates without replay."""
    anchor = to_local(anchor_at, timezone)
    if recurrence not in (Recurrence.DAILY, Recurrence.WEEKLY):
        raise Refused('This reminder has no supported repeating rule.')
    step = 1 if recurrence is Recurrence.DAILY else 7
    days = max(0, (to_local(after, timezone).date() - anchor.date()).days)
    target = anchor.date() + timedelta(days=days // step * step)
    candidate = local_to_epoch(target.year, target.month, target.day,
                               anchor.hour, anchor.minute, timezone, second=anchor.second)
    if candidate <= after:
        target += timedelta(days=step)
        candidate = local_to_epoch(target.year, target.month, target.day,
                                   anchor.hour, anchor.minute, timezone, second=anchor.second)
    return candidate


__all__ = [
    'MAX_GAP_SEARCH_HOURS',
    'format_local',
    'local_to_epoch',
    'next_occurrence',
    'resolve_timezone',
    'to_local',
]
