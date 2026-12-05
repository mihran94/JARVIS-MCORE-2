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
from typing import Any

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
    #: A disabled workflow keeps its history and its version, but is never reusable.
    disabled: bool = False
    #: Which published version of the steps this workflow currently holds. It is
    #: separate from the revision counter, which also moves when the owner
    #: approves, rejects or retires the workflow.
    content_version: int = 1

    @property
    def is_reusable(self) -> bool:
        """True only when the owner approved it and it has not been disabled."""
        return self.status is WorkflowStatus.APPROVED and not self.disabled

    def as_dict(self) -> dict[str, object]:
        return {
            'workflow_id': self.workflow_id,
            'name': self.name,
            'steps': list(self.steps),
            'status': self.status.value,
            'source': self.source,
            'notes': self.notes,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'approved_at': self.approved_at,
            'approved_by': self.approved_by,
            'version': self.version,
            'content_version': self.content_version,
            'disabled': self.disabled,
            'is_reusable': self.is_reusable,
        }


@dataclass(frozen=True)
class WorkflowVersion:
    """One published version of a workflow.

    The content version counts only the published versions of the steps. The
    workflow itself also carries a revision counter, which also moves when the
    owner approves, rejects or retires it, so the two numbers answer different
    questions and are never mixed.
    """

    version_id: str
    workflow_id: str
    content_version: int
    name: str
    steps: tuple[str, ...]
    notes: str | None
    created_at: float
    created_by: str | None

    def as_dict(self) -> dict[str, object]:
        return {
            'version_id': self.version_id,
            'workflow_id': self.workflow_id,
            'content_version': self.content_version,
            'name': self.name,
            'steps': list(self.steps),
            'notes': self.notes,
            'created_at': self.created_at,
            'created_by': self.created_by,
        }


def _dumps(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _step_diff(previous: tuple[str, ...], current: tuple[str, ...]) -> dict[str, list[str]]:
    """What changed between two versions of the steps.

    The owner reviews a proposal, so the review surface has to say what is new and
    what is gone, not only show the new list.
    """
    before = list(previous)
    after = list(current)
    return {
        'added': [step for step in after if step not in before],
        'removed': [step for step in before if step not in after],
    }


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
            disabled=False,
        )
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO memory_workflows (workflow_id, name, steps, status, source, notes, '
                'created_at, updated_at, approved_at, approved_by, version, disabled, content_version) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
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
                    0,
                    1,
                ),
            )
            self._insert_version(cur, workflow, content_version=1, created_by=None, ts=stamp)
        self._audit('workflow.proposed', workflow)
        return workflow

    def approve(
        self,
        workflow_id: str,
        *,
        owner_id: str | None = None,
        notes: str | None = None,
        ts: float | None = None,
        expected_version: int | None = None,
    ) -> Workflow:
        """Approve a candidate. Only the owner can make a workflow reusable."""
        workflow = self.get(workflow_id)
        if expected_version is not None and workflow.version != expected_version:
            raise Refused('Workflow changed. Review the current version before approving.', code='workflow_changed')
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
                'updated_at = ?, version = version + 1 WHERE workflow_id = ? AND version = ?',
                (
                    WorkflowStatus.APPROVED.value,
                    stamp,
                    owner_id,
                    notes if notes is not None else workflow.notes,
                    stamp,
                    workflow_id,
                    workflow.version,
                ),
            )
            if cur.rowcount != 1:
                raise Refused('Workflow changed. Review the current version before approving.', code='workflow_changed')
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

    # ------------------------------------------------------------------ versions
    def publish_version(
        self,
        workflow_id: str,
        *,
        steps: Iterable[str] | None = None,
        name: str | None = None,
        notes: str | None = None,
        owner_id: str | None = None,
        ts: float | None = None,
    ) -> Workflow:
        """Publish a new version of a workflow.

        The previous version is kept, so the owner can see what changed and which
        version was in force when a step ran. Changing the steps of an approved
        workflow returns it to the candidate state: an earlier approval never
        silently covers new steps.
        """
        workflow = self.get(workflow_id)
        ordered = (
            tuple(str(step) for step in steps if str(step).strip())
            if steps is not None
            else workflow.steps
        )
        if not ordered:
            raise Refused('A workflow needs at least one step', code='empty_workflow_steps')
        new_name = (name or workflow.name).strip()
        if not new_name:
            raise Refused('A workflow needs a name', code='empty_workflow_name')
        stamp = self.clock() if ts is None else ts
        version = workflow.version + 1
        content_version = self._next_content_version(workflow_id)
        status = workflow.status
        approved_at = workflow.approved_at
        approved_by = workflow.approved_by
        if steps is not None and status is WorkflowStatus.APPROVED:
            status = WorkflowStatus.CANDIDATE
            approved_at = None
            approved_by = None
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_workflows SET name = ?, steps = ?, notes = ?, status = ?, '
                'approved_at = ?, approved_by = ?, version = ?, content_version = ?, '
                'updated_at = ? WHERE workflow_id = ?',
                (
                    new_name,
                    _dumps(list(ordered)),
                    notes if notes is not None else workflow.notes,
                    status.value,
                    approved_at,
                    approved_by,
                    version,
                    content_version,
                    stamp,
                    workflow_id,
                ),
            )
            snapshot = Workflow(
                workflow_id=workflow.workflow_id,
                name=new_name,
                steps=ordered,
                status=status,
                source=workflow.source,
                notes=notes if notes is not None else workflow.notes,
                created_at=workflow.created_at,
                updated_at=stamp,
                approved_at=approved_at,
                approved_by=approved_by,
                version=version,
                disabled=workflow.disabled,
                content_version=content_version,
            )
            self._insert_version(
                cur,
                snapshot,
                content_version=content_version,
                created_by=owner_id,
                ts=stamp,
            )
        self._audit(
            'workflow.version_published',
            workflow,
            metadata={'content_version': content_version, 'owner_id': owner_id},
        )
        return self.get(workflow_id)

    def versions(self, workflow_id: str) -> list[WorkflowVersion]:
        """Every published version of a workflow, oldest first."""
        self.get(workflow_id)
        rows = self.db.query(
            'SELECT * FROM memory_workflow_versions WHERE workflow_id = ? '
            'ORDER BY content_version ASC, version_id',
            (workflow_id,),
        )
        return [
            WorkflowVersion(
                version_id=row['version_id'],
                workflow_id=row['workflow_id'],
                content_version=int(row['content_version']),
                name=row['name'],
                steps=tuple(json.loads(row['steps'] or '[]')),
                notes=row['notes'],
                created_at=float(row['created_at']),
                created_by=row['created_by'],
            )
            for row in rows
        ]

    # ------------------------------------------------------------ enable / disable
    def disable(self, workflow_id: str, *, ts: float | None = None) -> Workflow:
        """Disable an approved workflow without losing it.

        A disabled workflow keeps its history, its versions and its approval, but it
        is never returned as reusable and it can never be dispatched.
        """
        workflow = self.get(workflow_id)
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_workflows SET disabled = 1, updated_at = ? WHERE workflow_id = ?',
                (stamp, workflow_id),
            )
        self._audit('workflow.disabled', workflow)
        return self.get(workflow_id)

    def enable(self, workflow_id: str, *, ts: float | None = None) -> Workflow:
        """Enable a disabled workflow again. It stays a candidate until approved."""
        workflow = self.get(workflow_id)
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_workflows SET disabled = 0, updated_at = ? WHERE workflow_id = ?',
                (stamp, workflow_id),
            )
        self._audit('workflow.enabled', workflow)
        return self.get(workflow_id)

    # -------------------------------------------------------------------- delete
    def delete(self, workflow_id: str, *, owner_id: str | None = None, ts: float | None = None) -> bool:
        """Delete a workflow and its versions.

        Deleting is the owner's decision and it is recorded in the audit log before
        the row disappears, so the trail says what was removed.
        """
        workflow = self.get(workflow_id)
        self._audit('workflow.deleted', workflow, {'owner_id': owner_id})
        with self.db.tx() as cur:
            cur.execute('DELETE FROM memory_workflows WHERE workflow_id = ?', (workflow_id,))
        return True

    # -------------------------------------------------------------------- review
    def review(self) -> list[dict[str, object]]:
        """The review surface: every workflow with what changed since the version before.

        This is what the owner reads before deciding. It answers three questions:
        which workflows are waiting for a decision, what each one would do, and what
        is different from the version before it.
        """
        report: list[dict[str, object]] = []
        for workflow in self.list_workflows():
            history = self.versions(workflow.workflow_id)
            previous = history[-2].steps if len(history) >= 2 else ()
            report.append(
                {
                    **workflow.as_dict(),
                    'awaiting_decision': workflow.status is WorkflowStatus.CANDIDATE,
                    'changes': _step_diff(previous, workflow.steps),
                    'version_count': len(history),
                }
            )
        return report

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
        """Only owner-approved workflows that are not disabled.

        A disabled workflow keeps its history and its approval, but it is never
        returned here and it can never be dispatched.
        """
        return [item for item in self.list_workflows(status=WorkflowStatus.APPROVED) if not item.disabled]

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

    def _next_content_version(self, workflow_id: str) -> int:
        """The content version the next published version will carry."""
        current = self.db.scalar(
            'SELECT COALESCE(MAX(content_version), 0) FROM memory_workflow_versions WHERE workflow_id = ?',
            (workflow_id,),
        )
        return int(current or 0) + 1

    @staticmethod
    def _insert_version(
        cur: Any,
        workflow: Workflow,
        *,
        content_version: int,
        created_by: str | None,
        ts: float,
    ) -> None:
        """Store the snapshot of one version. The snapshot never changes."""
        cur.execute(
            'INSERT INTO memory_workflow_versions (version_id, workflow_id, content_version, name, '
            'steps, notes, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (
                new_id('wfv'),
                workflow.workflow_id,
                content_version,
                workflow.name,
                _dumps(list(workflow.steps)),
                workflow.notes,
                ts,
                created_by,
            ),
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
            disabled=bool(row['disabled']) if 'disabled' in set(row.keys()) else False,
            content_version=(
                int(row['content_version']) if 'content_version' in set(row.keys()) else 1
            ),
        )


__all__ = ['Workflow', 'WorkflowRegistry', 'WorkflowStatus', 'WorkflowVersion']
