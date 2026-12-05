"""The read-only task-list transport.

The transport reads the owner's task lists and reports their deadlines. It changes
nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from ...core.clock import now as clock_now
from ._parsing import iso_utc, parse_instant
from .api import GoogleApiClient

#: The largest window the API is asked for in one call.
MAX_TASKS = 100


class TasksTransport:
    """Reads the tasks of a task list."""

    def __init__(self, *, api: GoogleApiClient, clock: Callable[[], float] = clock_now):
        self.api = api
        self.clock = clock

    def list_tasks(
        self,
        *,
        task_list_id: str = 'primary',
        due_before: float | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """The tasks of the list, optionally bounded by their deadline."""
        count = max(1, min(int(limit), MAX_TASKS))
        params: dict[str, Any] = {
            'maxResults': count,
            'showCompleted': 'false',
            'showDeleted': 'false',
            'showHidden': 'false',
        }
        if due_before is not None:
            params['dueMax'] = iso_utc(due_before)
        payload = self.api.get_json(
            f'/tasks/v1/lists/{quote(str(task_list_id), safe="")}/tasks',
            params=params,
        )
        items = payload.get('items')
        if not isinstance(items, list):
            return []
        tasks: list[dict[str, Any]] = []
        for item in items[:count]:
            if not isinstance(item, dict):
                continue
            tasks.append(
                {
                    'task_id': str(item.get('id') or ''),
                    'title': str(item.get('title') or ''),
                    'due_at': parse_instant(item.get('due')),
                    'completed': str(item.get('status') or '') == 'completed',
                    'notes': item.get('notes'),
                    'source': 'google_tasks',
                }
            )
        return tasks


__all__ = ['MAX_TASKS', 'TasksTransport']
