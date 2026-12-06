"""Mission tracking: the goal above the task.

A task is one action. A mission is the thing the owner wanted, split into
checkpoints, each of which must be verified before the mission may be completed.
"""

from __future__ import annotations

from .models import (
    SETTLED_CHECKPOINT_STATUSES,
    TERMINAL_MISSION_STATUSES,
    Checkpoint,
    CheckpointStatus,
    Mission,
    MissionStatus,
)
from .service import MissionTracker, iter_open_checkpoints, mission_checkpoint_map

__all__ = [
    'SETTLED_CHECKPOINT_STATUSES',
    'TERMINAL_MISSION_STATUSES',
    'Checkpoint',
    'CheckpointStatus',
    'Mission',
    'MissionStatus',
    'MissionTracker',
    'iter_open_checkpoints',
    'mission_checkpoint_map',
]
