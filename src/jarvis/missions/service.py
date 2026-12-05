"""Mission tracking: a goal, its checkpoints and the quality gate that closes it.

A task answers "did this action run". A mission answers "is the thing the owner
actually wanted done, done". The two are different questions, so a mission is
tracked separately:

* a **mission** holds the goal and the plan version;
* each **checkpoint** holds one step, its own state and the task that carried it;
* the **quality gate** says a mission may only be completed when every checkpoint is
  verified or deliberately skipped.

The service is deliberately boring: it writes to the database inside a
transaction, it appends to the audit log, and it never performs an effect. A
restart cannot lose a mission, a checkpoint or the fact that a checkpoint verified,
because all three are rows that were committed before the fact was reported.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from ..audit.log import AuditLog
from ..core.clock import now as clock_now
from ..core.errors import InvalidState, NotFound, Refused, ValidationFailed
from ..core.ids import new_id
from ..storage.db import Database
from . import schema
from .guards import managed
from .models import (
    TERMINAL_MISSION_STATUSES,
    Checkpoint,
    CheckpointStatus,
    Mission,
    MissionStatus,
)


class MissionTracker:
    """Durable missions and their checkpoints."""

    def __init__(
        self,
        db: Database,
        *,
        audit: AuditLog | None = None,
        owner_id: str = 'local-owner',
        clock: Any = clock_now,
    ):
        schema.apply(db.conn)
        self.db = db
        self.audit = audit
        self.owner_id = owner_id
        self.clock = clock

    # ------------------------------------------------------------------ creation
    def create(
        self,
        *,
        goal: str,
        checkpoints: Sequence[str] | None = None,
        notes: str | None = None,
        owner_id: str | None = None,
        ts: float | None = None,
    ) -> Mission:
        """Create a mission with its first plan of checkpoints.

        A mission without a checkpoint is refused: a goal with no steps cannot be
        tracked and cannot be completed.
        """
        if not isinstance(goal, str) or not goal.strip():
            raise ValidationFailed('A mission needs a goal')
        titles = [str(item).strip() for item in (checkpoints or ()) if str(item).strip()]
        if not titles:
            raise ValidationFailed('A mission needs at least one checkpoint')
        stamp = self.clock() if ts is None else ts
        mission_id = new_id('msn')
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO missions (mission_id, goal, status, plan_version, owner_id, notes, '
                'created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?, ?, ?)',
                (
                    mission_id,
                    goal.strip(),
                    MissionStatus.ACTIVE.value,
                    owner_id or self.owner_id,
                    notes,
                    stamp,
                    stamp,
                ),
            )
            for ordinal, title in enumerate(titles):
                cur.execute(
                    'INSERT INTO mission_checkpoints (checkpoint_id, mission_id, ordinal, title, '
                    'status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (
                        new_id('chk'),
                        mission_id,
                        ordinal,
                        title,
                        CheckpointStatus.PENDING.value,
                        stamp,
                        stamp,
                    ),
                )
        self._audit('mission.created', mission_id, metadata={'goal': goal.strip()})
        return self.get(mission_id)

    def add_checkpoint(self, mission_id: str, *, title: str, ts: float | None = None) -> Mission:
        """Add a checkpoint to an active mission and bump the plan version."""
        self._manual_edit_allowed(mission_id)
        if not isinstance(title, str) or not title.strip():
            raise ValidationFailed('A checkpoint needs a title')
        mission = self.get(mission_id)
        if mission.status in TERMINAL_MISSION_STATUSES:
            raise InvalidState(f'Mission is {mission.status.value} and accepts no new checkpoint')
        stamp = self.clock() if ts is None else ts
        ordinal = len(mission.checkpoints)
        with self.db.tx() as cur:
            self._manual_edit_allowed(mission_id)
            cur.execute(
                'INSERT INTO mission_checkpoints (checkpoint_id, mission_id, ordinal, title, '
                'status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (
                    new_id('chk'),
                    mission_id,
                    ordinal,
                    title.strip(),
                    CheckpointStatus.PENDING.value,
                    stamp,
                    stamp,
                ),
            )
            cur.execute(
                'UPDATE missions SET plan_version = plan_version + 1, updated_at = ? WHERE mission_id = ?',
                (stamp, mission_id),
            )
        self._audit('mission.checkpoint_added', mission_id, metadata={'title': title.strip()})
        return self.get(mission_id)

    # ------------------------------------------------------------------ progress
    def set_checkpoint(
        self,
        mission_id: str,
        checkpoint_id: str,
        *,
        status: CheckpointStatus | str,
        detail: str | None = None,
        task_id: str | None = None,
        evidence_count: int | None = None,
        _from_runner: bool = False,
        ts: float | None = None,
    ) -> Mission:
        """Move one checkpoint to a new state.

        A checkpoint that is already settled is not moved again: the first verdict
        stands, so a later report cannot quietly turn a verified step into a failed
        one.
        """
        if not _from_runner:
            self._manual_edit_allowed(mission_id)
        wanted = CheckpointStatus(status) if not isinstance(status, CheckpointStatus) else status
        checkpoint = self._checkpoint(mission_id, checkpoint_id)
        if checkpoint.settled:
            raise InvalidState(
                f'Checkpoint {checkpoint_id} is already {checkpoint.status.value} and is settled'
            )
        stamp = self.clock() if ts is None else ts
        verified_at = stamp if wanted is CheckpointStatus.VERIFIED else None
        with self.db.tx() as cur:
            if not _from_runner:
                self._manual_edit_allowed(mission_id)
            if self._checkpoint(mission_id, checkpoint_id).settled:
                raise InvalidState('Checkpoint is already settled')
            cur.execute(
                'UPDATE mission_checkpoints SET status = ?, detail = ?, task_id = COALESCE(?, task_id), '
                'evidence_count = COALESCE(?, evidence_count), updated_at = ?, verified_at = ? '
                'WHERE checkpoint_id = ?',
                (
                    wanted.value,
                    detail if detail is not None else checkpoint.detail,
                    task_id,
                    evidence_count,
                    stamp,
                    verified_at,
                    checkpoint_id,
                ),
            )
            cur.execute('UPDATE missions SET updated_at = ? WHERE mission_id = ?', (stamp, mission_id))
        self._audit(
            'mission.checkpoint_updated',
            mission_id,
            metadata={'checkpoint_id': checkpoint_id, 'status': wanted.value},
        )
        return self.get(mission_id)

    def link_task(self, mission_id: str, task_id: str, *, ts: float | None = None, _from_runner: bool = False) -> Mission:
        """Attach a task to a mission, so the task's outcome counts for it."""
        if not _from_runner:
            self._manual_edit_allowed(mission_id)
        self.get(mission_id)
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            if not _from_runner:
                self._manual_edit_allowed(mission_id)
            cur.execute(
                'INSERT OR IGNORE INTO mission_tasks (mission_id, task_id, linked_at) VALUES (?, ?, ?)',
                (mission_id, task_id, stamp),
            )
            cur.execute('UPDATE missions SET updated_at = ? WHERE mission_id = ?', (stamp, mission_id))
        self._audit('mission.task_linked', mission_id, metadata={'task_id': task_id})
        return self.get(mission_id)

    # ------------------------------------------------------------------- closing
    def complete(self, mission_id: str, *, ts: float | None = None, _from_runner: bool = False) -> Mission:
        """Complete a mission - only when the quality gate is satisfied.

        A mission with an unverified checkpoint is refused. The refusal names the
        checkpoints that are still open, so the owner is told exactly what is
        missing instead of being asked to trust a summary.
        """
        if not _from_runner:
            self._manual_edit_allowed(mission_id)
        mission = self.get(mission_id)
        if mission.status in TERMINAL_MISSION_STATUSES:
            raise InvalidState(f'Mission is already {mission.status.value}')
        if not mission.ready_to_complete:
            open_titles = [
                checkpoint.title
                for checkpoint in mission.checkpoints
                if not checkpoint.settled
            ]
            raise Refused(
                'The mission is not ready: '
                + ', '.join(open_titles)
                + ' still need to be verified',
                code='mission_quality_gate',
            )
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            if not _from_runner:
                self._manual_edit_allowed(mission_id)
            current = self.get(mission_id)
            if current.status in TERMINAL_MISSION_STATUSES or not current.ready_to_complete:
                raise Refused('Mission changed before completion')
            cur.execute(
                'UPDATE missions SET status = ?, updated_at = ?, completed_at = ? WHERE mission_id = ?',
                (MissionStatus.COMPLETED.value, stamp, stamp, mission_id),
            )
        self._audit(
            'mission.completed',
            mission_id,
            decision=MissionStatus.COMPLETED.value,
            metadata={'checkpoints': len(mission.checkpoints)},
        )
        return self.get(mission_id)

    def block(self, mission_id: str, *, reason: str, ts: float | None = None) -> Mission:
        """Mark a mission blocked. It keeps its checkpoints and can be resumed."""
        if not reason.strip():
            raise ValidationFailed('A blocked mission needs a reason')
        return self._set_status(mission_id, MissionStatus.BLOCKED, reason=reason, ts=ts)

    def fail(self, mission_id: str, *, reason: str, ts: float | None = None) -> Mission:
        """Mark a mission failed. It is never reopened by the service."""
        if not reason.strip():
            raise ValidationFailed('A failed mission needs a reason')
        return self._set_status(mission_id, MissionStatus.FAILED, reason=reason, ts=ts)

    def cancel(self, mission_id: str, *, reason: str = 'owner cancelled', ts: float | None = None) -> Mission:
        """Cancel a mission. A cancelled mission is never resumed by the service."""
        return self._set_status(mission_id, MissionStatus.CANCELLED, reason=reason, ts=ts)

    def resume(self, mission_id: str, *, ts: float | None = None) -> Mission:
        """Resume a blocked mission. A failed or cancelled mission stays as it is."""
        mission = self.get(mission_id)
        if mission.status is not MissionStatus.BLOCKED:
            raise InvalidState(f'Mission is {mission.status.value} and cannot be resumed')
        return self._set_status(mission_id, MissionStatus.ACTIVE, reason='resumed', ts=ts)

    def _set_status(
        self, mission_id: str, status: MissionStatus, *, reason: str, ts: float | None
    ) -> Mission:
        mission = self.get(mission_id)
        if mission.status in TERMINAL_MISSION_STATUSES:
            raise InvalidState('A terminal mission cannot be reopened')
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            current = self.get(mission_id)
            if current.status in TERMINAL_MISSION_STATUSES:
                raise InvalidState('A terminal mission cannot be reopened')
            if status is MissionStatus.ACTIVE and current.status is not MissionStatus.BLOCKED:
                raise InvalidState('Only a blocked mission can resume')
            cur.execute(
                'UPDATE missions SET status = ?, notes = ?, updated_at = ? WHERE mission_id = ?',
                (status.value, reason, stamp, mission_id),
            )
        self._audit('mission.status_changed', mission_id, decision=status.value, reason=reason)
        return self.get(mission_id)

    def _manual_edit_allowed(self, mission_id: str) -> None:
        if managed(self.db, mission_id):
            raise Refused('An executing mission has a frozen plan and server-verified checkpoints')

    # -------------------------------------------------------------------- reading
    def get(self, mission_id: str) -> Mission:
        """One mission with its checkpoints and its linked tasks."""
        row = self.db.one('SELECT * FROM missions WHERE mission_id = ?', (mission_id,))
        if row is None:
            raise NotFound(f'Unknown mission: {mission_id}')
        checkpoint_rows = self.db.query(
            'SELECT * FROM mission_checkpoints WHERE mission_id = ? ORDER BY ordinal, checkpoint_id',
            (mission_id,),
        )
        task_rows = self.db.query(
            'SELECT task_id FROM mission_tasks WHERE mission_id = ? ORDER BY linked_at',
            (mission_id,),
        )
        return Mission(
            mission_id=row['mission_id'],
            goal=row['goal'],
            status=MissionStatus(row['status']),
            plan_version=int(row['plan_version']),
            owner_id=row['owner_id'],
            notes=row['notes'],
            created_at=float(row['created_at']),
            updated_at=float(row['updated_at']),
            completed_at=None if row['completed_at'] is None else float(row['completed_at']),
            checkpoints=tuple(self._to_checkpoint(item) for item in checkpoint_rows),
            task_ids=tuple(item['task_id'] for item in task_rows),
        )

    def list_missions(self, *, status: MissionStatus | None = None) -> list[Mission]:
        """Every mission, newest first."""
        if status is None:
            rows = self.db.query('SELECT mission_id FROM missions ORDER BY created_at DESC, mission_id')
        else:
            rows = self.db.query(
                'SELECT mission_id FROM missions WHERE status = ? ORDER BY created_at DESC, mission_id',
                (status.value,),
            )
        return [self.get(row['mission_id']) for row in rows]

    def counts(self) -> dict[str, int]:
        """Counts by status, for the HUD."""
        return {
            status.value: int(
                self.db.scalar('SELECT COUNT(*) FROM missions WHERE status = ?', (status.value,)) or 0
            )
            for status in MissionStatus
        }

    def checkpoint(self, mission_id: str, checkpoint_id: str) -> Checkpoint:
        return self._checkpoint(mission_id, checkpoint_id)

    # ------------------------------------------------------------------- internal
    def _checkpoint(self, mission_id: str, checkpoint_id: str) -> Checkpoint:
        row = self.db.one(
            'SELECT * FROM mission_checkpoints WHERE checkpoint_id = ? AND mission_id = ?',
            (checkpoint_id, mission_id),
        )
        if row is None:
            raise NotFound(f'Unknown checkpoint: {checkpoint_id}')
        return self._to_checkpoint(row)

    @staticmethod
    def _to_checkpoint(row: Any) -> Checkpoint:
        return Checkpoint(
            checkpoint_id=row['checkpoint_id'],
            mission_id=row['mission_id'],
            ordinal=int(row['ordinal']),
            title=row['title'],
            status=CheckpointStatus(row['status']),
            detail=row['detail'],
            task_id=row['task_id'],
            evidence_count=int(row['evidence_count']),
            created_at=float(row['created_at']),
            updated_at=float(row['updated_at']),
            verified_at=None if row['verified_at'] is None else float(row['verified_at']),
        )

    def _audit(
        self,
        event: str,
        mission_id: str,
        *,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if self.audit is None:
            return
        self.audit.append(
            event=event,
            actor=self.owner_id,
            decision=decision,
            reason=reason,
            metadata={'mission_id': mission_id, **(metadata or {})},
        )


def mission_checkpoint_map(mission: Mission) -> dict[str, Checkpoint]:
    """The checkpoints of a mission, keyed by checkpoint id."""
    return {checkpoint.checkpoint_id: checkpoint for checkpoint in mission.checkpoints}


def iter_open_checkpoints(mission: Mission) -> Iterable[Checkpoint]:
    """The checkpoints of a mission that still need work."""
    return (checkpoint for checkpoint in mission.checkpoints if not checkpoint.settled)


__all__ = [
    'MissionTracker',
    'iter_open_checkpoints',
    'mission_checkpoint_map',
]
