"""The typed records of a mission.

A mission is a goal the owner asked for, split into checkpoints. Each checkpoint
carries its own state, so a partially finished mission is a real thing that can be
resumed rather than a guess.

The states are deliberately small:

* a checkpoint is pending, in progress, verified, failed or skipped;
* a mission is active, blocked, completed, failed or cancelled.

A mission is only "completed" when every checkpoint is verified or skipped. That
rule is the quality gate, and it is enforced in the service, not in the UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class MissionStatus(StrEnum):
    """The lifecycle of a mission."""

    ACTIVE = 'active'
    BLOCKED = 'blocked'
    COMPLETED = 'completed'
    FAILED = 'failed'
    CANCELLED = 'cancelled'


class CheckpointStatus(StrEnum):
    """The state of one checkpoint."""

    PENDING = 'pending'
    IN_PROGRESS = 'in_progress'
    VERIFIED = 'verified'
    FAILED = 'failed'
    SKIPPED = 'skipped'


#: The states a mission may end in.
TERMINAL_MISSION_STATUSES = frozenset(
    {MissionStatus.COMPLETED, MissionStatus.FAILED, MissionStatus.CANCELLED}
)

#: A checkpoint that counts as settled: it either verified or was deliberately
#: skipped by the owner.
SETTLED_CHECKPOINT_STATUSES = frozenset(
    {CheckpointStatus.VERIFIED, CheckpointStatus.SKIPPED}
)


@dataclass(frozen=True)
class Checkpoint:
    """One step of a mission."""

    checkpoint_id: str
    mission_id: str
    ordinal: int
    title: str
    status: CheckpointStatus
    detail: str | None = None
    task_id: str | None = None
    evidence_count: int = 0
    created_at: float = 0.0
    updated_at: float = 0.0
    verified_at: float | None = None

    @property
    def settled(self) -> bool:
        """True when this checkpoint needs no further work."""
        return self.status in SETTLED_CHECKPOINT_STATUSES

    def as_dict(self) -> dict[str, Any]:
        return {
            'checkpoint_id': self.checkpoint_id,
            'mission_id': self.mission_id,
            'ordinal': self.ordinal,
            'title': self.title,
            'status': self.status.value,
            'detail': self.detail,
            'task_id': self.task_id,
            'evidence_count': self.evidence_count,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'verified_at': self.verified_at,
        }


@dataclass(frozen=True)
class Mission:
    """One goal, split into checkpoints."""

    mission_id: str
    goal: str
    status: MissionStatus
    plan_version: int
    owner_id: str
    notes: str | None = None
    created_at: float = 0.0
    updated_at: float = 0.0
    completed_at: float | None = None
    checkpoints: tuple[Checkpoint, ...] = field(default_factory=tuple)
    task_ids: tuple[str, ...] = field(default_factory=tuple)

    @property
    def progress(self) -> dict[str, Any]:
        """How far the mission has come, counted from its checkpoints."""
        total = len(self.checkpoints)
        settled = sum(1 for checkpoint in self.checkpoints if checkpoint.settled)
        verified = sum(1 for checkpoint in self.checkpoints if checkpoint.status is CheckpointStatus.VERIFIED)
        return {
            'total': total,
            'settled': settled,
            'verified': verified,
            'percent': round((settled / total) * 100) if total else 0,
        }

    @property
    def ready_to_complete(self) -> bool:
        """True when every checkpoint is settled, so the mission may be completed."""
        return bool(self.checkpoints) and all(checkpoint.settled for checkpoint in self.checkpoints)

    def as_dict(self) -> dict[str, Any]:
        return {
            'mission_id': self.mission_id,
            'goal': self.goal,
            'status': self.status.value,
            'plan_version': self.plan_version,
            'owner_id': self.owner_id,
            'notes': self.notes,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'completed_at': self.completed_at,
            'progress': self.progress,
            'ready_to_complete': self.ready_to_complete,
            'checkpoints': [checkpoint.as_dict() for checkpoint in self.checkpoints],
            'task_ids': list(self.task_ids),
        }


__all__ = [
    'SETTLED_CHECKPOINT_STATUSES',
    'TERMINAL_MISSION_STATUSES',
    'Checkpoint',
    'CheckpointStatus',
    'Mission',
    'MissionStatus',
]
