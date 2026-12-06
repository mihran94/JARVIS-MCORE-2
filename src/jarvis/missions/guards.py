"""Durable ownership checks shared by the runner, tracker and execution boundary."""

from __future__ import annotations

from typing import Any


def managed(db: Any, mission_id: str) -> bool:
    return bool(db.one('SELECT 1 FROM mission_execution WHERE mission_id = ?', (mission_id,)))


def task_permitted(db: Any, task_id: str, token: str | None) -> bool:
    if not db.scalar("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mission_step_runs'"):
        return True
    row = db.one(
        'SELECT s.ready, e.active_token, e.plan_version, m.plan_version AS current_version, m.status '
        'FROM mission_step_runs s JOIN mission_execution e ON e.mission_id=s.mission_id '
        'JOIN missions m ON m.mission_id=s.mission_id WHERE s.task_id=?', (task_id,),
    )
    if row is None:
        return True
    return bool(token and row['active_token'] == token and row['ready'] and row['status'] == 'active'
                and row['plan_version'] == row['current_version'])
