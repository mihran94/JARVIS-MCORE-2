"""Google Tasks integration (read first).

Disabled by default. The integration only reads the owner's task lists and reports
its deadlines; it never changes a task.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, ValidationError

from .base import BaseIntegration, IntegrationResult, IntegrationStatus


class TaskItem(BaseModel):
    """One task."""

    model_config = ConfigDict(extra='forbid')

    task_id: str
    title: str
    due_at: float | None = None
    completed: bool = False
    notes: str | None = None
    source: str = 'google_tasks'


class GoogleTasksClient(BaseIntegration):
    """Read-only access to the owner's task lists."""

    name = 'google_tasks'
    scopes = ('https://www.googleapis.com/auth/tasks.readonly',)

    def list_tasks(
        self,
        *,
        task_list_id: str = 'primary',
        due_before: float | None = None,
        limit: int = 50,
    ) -> IntegrationResult:
        """The tasks of one list. Returns an honest status when it cannot run."""
        capability = self.capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return self.refusal()
        raw = self.transport.list_tasks(
            task_list_id=task_list_id, due_before=due_before, limit=limit
        )
        items: list[TaskItem] = []
        for entry in raw:
            try:
                items.append(TaskItem.model_validate(entry))
            except ValidationError:
                continue
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=items)

    def due_soon(self, *, now: float, horizon_seconds: float = 86_400, limit: int = 20) -> IntegrationResult:
        """The tasks that are due inside the horizon."""
        result = self.list_tasks(due_before=now + horizon_seconds, limit=limit)
        if not result.ok:
            return result
        tasks = [task for task in result.items() if task.due_at is not None and task.due_at >= now]
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=tasks)


__all__ = ['GoogleTasksClient', 'TaskItem']
