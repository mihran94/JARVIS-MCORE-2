"""Shared doubles for the voice transport tests.

Every double is deterministic: no socket, no clock, no randomness.
"""

from __future__ import annotations

import json
from typing import Any

from jarvis.core.errors import ToolFailed


class FakeClock:
    """A clock that advances by a fixed step on every call."""

    def __init__(self, step: float = 1.0, start: float = 1000.0):
        self.now = start
        self.step = step
        self.calls = 0

    def __call__(self) -> float:
        self.calls += 1
        value = self.now
        self.now += self.step
        return value


class FakeSleeper:
    """A sleeper that records the waits instead of waiting."""

    def __init__(self):
        self.waits: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


class FakeConnection:
    """A websocket double.

    It records what was sent and replays the queued messages. When the queue is
    empty it behaves as the test asks: a closed connection or a timeout.
    """

    def __init__(self, incoming: list[str] | None = None, *, on_empty: str = 'closed'):
        self.incoming = list(incoming or [])
        self.on_empty = on_empty
        self.sent: list[str] = []
        self.closed = False
        self.timeouts = 0

    def send(self, message: str) -> None:
        if self.closed:
            raise ToolFailed('the connection is closed')
        self.sent.append(message)

    def recv(self, timeout: float | None = None) -> str:
        if self.incoming:
            return self.incoming.pop(0)
        if self.on_empty == 'timeout':
            self.timeouts += 1
            raise TimeoutError('nothing arrived before the timeout')
        raise ToolFailed('the connection is closed')

    def close(self) -> None:
        self.closed = True

    def sent_json(self) -> list[Any]:
        """Every message that was sent, parsed."""
        return [json.loads(message) for message in self.sent]


class FakeConnector:
    """A connector double. It never opens a socket."""

    is_live = False

    def __init__(self, connections: list[FakeConnection] | None = None, *, failures: int = 0):
        self.connections = list(connections or [])
        self.failures = failures
        self.calls: list[dict[str, Any]] = []
        self.opened: list[FakeConnection] = []

    def connect(
        self,
        url: str,
        *,
        headers: dict[str, str],
        open_timeout: float,
        close_timeout: float,
    ) -> FakeConnection:
        self.calls.append(
            {
                'url': url,
                'headers': dict(headers),
                'open_timeout': open_timeout,
                'close_timeout': close_timeout,
            }
        )
        if self.failures > 0:
            self.failures -= 1
            raise ToolFailed('the connection failed')
        if not self.connections:
            raise ToolFailed('no connection is left')
        connection = self.connections.pop(0)
        self.opened.append(connection)
        return connection


class LiveFakeConnector(FakeConnector):
    """A connector that claims to be live.

    Only the built-in connector of the transport package claims liveness, and only a
    live connector can move the transport into the live tested state.
    """

    is_live = True
