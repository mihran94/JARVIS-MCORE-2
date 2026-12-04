"""Local event stream.

Every mutating API call publishes an event, and the HUD reacts by refetching backend
state. The HUD never animates a state the backend has not reported.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any

QUEUE_MAXSIZE = 256


class EventHub:
    def __init__(self) -> None:
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]:
        entry = (asyncio.get_running_loop(), asyncio.Queue(maxsize=QUEUE_MAXSIZE))
        self._subscribers.add(entry)
        return entry

    def unsubscribe(self, entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]) -> None:
        self._subscribers.discard(entry)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def publish(self, payload: dict[str, Any]) -> None:
        """Safe to call from a worker thread. Drops the event for a stalled subscriber."""
        for loop, queue in list(self._subscribers):
            try:
                loop.call_soon_threadsafe(self._offer, queue, payload)
            except RuntimeError:
                self._subscribers.discard((loop, queue))

    @staticmethod
    def _offer(queue: asyncio.Queue[dict[str, Any]], payload: dict[str, Any]) -> None:
        with contextlib.suppress(asyncio.QueueFull):
            queue.put_nowait(payload)
