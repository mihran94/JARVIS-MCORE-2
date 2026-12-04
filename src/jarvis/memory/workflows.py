"""Approved workflow learning.

A workflow is a reusable sequence of steps. Learning is deliberately two-staged: a
proposal becomes a candidate, and only an explicit owner approval turns a candidate
into a reusable workflow. Unapproved candidates are never returned by reusable() and
can never be dispatched.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

from ..audit.log import AuditLog
from ..core.clock import now as clock_now
from ..core.errors import NotFound, Refused
from ..core.ids import new_id
from ..storage.db import Database
from . import schema


class WorkflowStatus(StrEnum):
    """Lifecycle of a learned workflow."""

    CANDIDATE = 'candidate'
    APPROVED = 'approved'
    REJECTED = 'rejected'
    RETIRED = 'retired'


@dataclass(frozen=True)
class Workflow:
    """One learned workflow."""

    workflow_id: str
    name: str
    steps: tuple[str, ...]
    status: WorkflowStatus
    source: str
    notes: str | None
    created_at: float
    updated_at: float
    approved_at: float | None
    approved_by: str | None
    version: int

    @property
    def is_reusable(self) -> bool:
        return self.status is WorkflowStatus.APPROVED


def _dumps(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


class WorkflowRegistry:
    """Stores candidate and approved workflows."""

    def __init__(
        self,
        db: Database,
        *,
        audit: AuditLog | None = None,
        actor: str = 'local-owner',
        clock: Callable[[], float] = clock_now,
    ):
        schema.apply(db.conn)
        self.db = db
        self.audit = audit
        self.actor = actor
        self.clock = clock

    def propose(
        self,
        *,
        name: str,
        steps: Iterable[str],
        source: str = 'owner',
        notes: str | None = None,
        ts: float | None = None,
    ) -> Workflow:
        """Record a workflow candidate. A candidate is not reusable."""
        if not name or not name.strip():
            raise Refused('A workflow needs a name', code='empty_workflow_name')
        ordered = tuple(str(step) for step in steps if str(step).strip())
        if not ordered:
            raise Refused('A workflow needs at least one step', code='empty_workflow_steps')
        stamp = self.clock() if ts is None else ts
        workflow = Workflow(
            workflow_id=new_id('wfl'),
            name=name.strip(),
            steps=ordered,
            status=WorkflowStatus.CANDIDATE,
            source=source,
            notes=notes,
            created_at=stamp,
            updated_at=stamp,
            approved_at=None,
            approved_by=None,
            version=1,
        )
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO memory_workflows (workflow_id, name, steps, status, source, notes, '
                'created_at, updated_at, approved_at, approved_by, version) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    workflow.workflow_id,
                    workflow.name,
                    _dumps(list(workflow.steps)),
                    workflow.status.value,
                    workflow.source,
                    workflow.notes,
                    workflow.created_at,
                    workflow.updated_at,
                    workflow.approved_at,
                    workflow.approved_by,
                    workflow.version,
                ),
            )
        self._audit('workflow.proposed', workflow)
        return workflow

    def approve(
        self,
        workflow_id: str,
        *,
        owner_id: str | None = None,
        notes: str | None = None,
        ts: float | None = None,
    ) -> Workflow:
        """Approve a candidate. Only the owner can make a workflow reusable."""
        workflow = self.get(workflow_id)
        if not owner_id:
            raise Refused(
                'A workflow approval needs an owner identity', code='workflow_approval_requires_owner'
            )
        if workflow.status is WorkflowStatus.APPROVED:
            raise Refused('Workflow is already approved', code='workflow_already_approved')
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_workflows SET status = ?, approved_at = ?, approved_by = ?, notes = ?, '
                'updated_at = ?, version = version + 1 WHERE workflow_id = ?',
                (
                    WorkflowStatus.APPROVED.value,
                    stamp,
                    owner_id,
                    notes if notes is not None else workflow.notes,
                    stamp,
                    workflow_id,
                ),
            )
        self._audit('workflow.approved', self.get(workflow_id), {'owner_id': owner_id})
        return self.get(workflow_id)

    def reject(
        self,
        workflow_id: str,
        *,
        owner_id: str | None = None,
        reason: str | None = None,
        ts: float | None = None,
    ) -> Workflow:
        """Reject a candidate. A rejected workflow is never reusable."""
        self.get(workflow_id)
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_workflows SET status = ?, notes = ?, updated_at = ?, version = version + 1 '
                'WHERE workflow_id = ?',
                (WorkflowStatus.REJECTED.value, reason, stamp, workflow_id),
            )
        self._audit('workflow.rejected', self.get(workflow_id), {'owner_id': owner_id, 'reason': reason})
        return self.get(workflow_id)

    def retire(self, workflow_id: str, *, ts: float | None = None) -> Workflow:
        """Retire an approved workflow without deleting its history."""
        self.get(workflow_id)
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_workflows SET status = ?, updated_at = ?, version = version + 1 '
                'WHERE workflow_id = ?',
                (WorkflowStatus.RETIRED.value, stamp, workflow_id),
            )
        self._audit('workflow.retired', self.get(workflow_id))
        return self.get(workflow_id)

    def get(self, workflow_id: str) -> Workflow:
        row = self.db.one('SELECT * FROM memory_workflows WHERE workflow_id = ?', (workflow_id,))
        if row is None:
            raise NotFound(f'Unknown workflow: {workflow_id}')
        return self._row_to_workflow(row)

    def list_workflows(self, *, status: WorkflowStatus | None = None) -> list[Workflow]:
        """All workflows, newest first."""
        if status is None:
            rows = self.db.query('SELECT * FROM memory_workflows ORDER BY created_at DESC, workflow_id')
        else:
            rows = self.db.query(
                'SELECT * FROM memory_workflows WHERE status = ? ORDER BY created_at DESC, workflow_id',
                (status.value,),
            )
        return [self._row_to_workflow(row) for row in rows]

    def candidates(self) -> list[Workflow]:
        """Workflows waiting for an owner decision."""
        return self.list_workflows(status=WorkflowStatus.CANDIDATE)

    def reusable(self) -> list[Workflow]:
        """Only owner-approved workflows. Nothing else is ever returned here."""
        return self.list_workflows(status=WorkflowStatus.APPROVED)

    def counts(self) -> dict[str, int]:
        """Counts by status for the HUD."""
        return {
            status.value: int(
                self.db.scalar('SELECT COUNT(*) FROM memory_workflows WHERE status = ?', (status.value,))
                or 0
            )
            for status in WorkflowStatus
        }

    def _audit(self, event: str, workflow: Workflow, metadata: dict[str, object] | None = None) -> None:
        if self.audit is None:
            return
        self.audit.append(
            event=event,
            actor=self.actor,
            metadata={'workflow_id': workflow.workflow_id, 'name': workflow.name, **(metadata or {})},
        )

    @staticmethod
    def _row_to_workflow(row) -> Workflow:
        return Workflow(
            workflow_id=row['workflow_id'],
            name=row['name'],
            steps=tuple(json.loads(row['steps'] or '[]')),
            status=WorkflowStatus(row['status']),
            source=row['source'],
            notes=row['notes'],
            created_at=float(row['created_at']),
            updated_at=float(row['updated_at']),
            approved_at=None if row['approved_at'] is None else float(row['approved_at']),
            approved_by=row['approved_by'],
            version=int(row['version']),
        )


__all__ = ['Workflow', 'WorkflowRegistry', 'WorkflowStatus']
