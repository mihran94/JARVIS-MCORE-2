"""Persistence for the multi-agent engine: shared resource leases and run records."""

from __future__ import annotations

import sqlite3
from typing import Any

from ..storage.db import Database
from .models import AgentRole, AgentRun, AgentState
from .schema import apply


class AgentStore:
    """The agent leases and the agent run history."""

    def __init__(self, db: Database) -> None:
        self.db = db
        apply(db.conn)

    # -------------------------------------------------------------------- leases
    def insert_lease(self, lease: dict[str, Any]) -> None:
        """Record a new lease."""
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO agent_leases (lease_id, resource, agent_id, acquired_at, expires_at, released_at) '
                'VALUES (?, ?, ?, ?, ?, NULL)',
                (
                    lease['lease_id'],
                    lease['resource'],
                    lease['agent_id'],
                    lease['acquired_at'],
                    lease['expires_at'],
                ),
            )

    def release_lease(self, lease_id: str, *, released_at: float) -> bool:
        """Release a lease. A lease is only ever released once."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE agent_leases SET released_at = ? WHERE lease_id = ? AND released_at IS NULL',
                (released_at, lease_id),
            )
            return cur.rowcount > 0

    def active_leases(self, *, at: float) -> list[dict[str, Any]]:
        """Every lease that is held and has not expired."""
        rows = self.db.query(
            'SELECT * FROM agent_leases WHERE released_at IS NULL AND expires_at > ? ORDER BY acquired_at',
            (at,),
        )
        return [dict(row) for row in rows]

    def lease_for_resource(self, resource: str, *, at: float) -> dict[str, Any] | None:
        """The lease currently holding a resource, if any."""
        rows = self.db.query(
            'SELECT * FROM agent_leases WHERE resource = ? AND released_at IS NULL AND expires_at > ? '
            'ORDER BY acquired_at LIMIT 1',
            (resource, at),
        )
        return dict(rows[0]) if rows else None

    # ---------------------------------------------------------------------- runs
    def insert_run(self, run: AgentRun) -> None:
        """Record a new agent run."""
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO agent_runs (run_id, agent_id, role, goal, state, steps_used, cost, summary, '
                'created_at, finished_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    run.run_id,
                    run.agent_id,
                    run.role.value,
                    run.goal,
                    run.state.value,
                    run.steps_used,
                    run.cost,
                    run.summary,
                    run.created_at,
                    run.finished_at,
                ),
            )

    def finish_run(self, run_id: str, *, state: AgentState, steps_used: int, cost: float, summary: str,
                   finished_at: float) -> None:
        """Record the outcome of a run."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE agent_runs SET state = ?, steps_used = ?, cost = ?, summary = ?, finished_at = ? '
                'WHERE run_id = ?',
                (state.value, steps_used, cost, summary, finished_at, run_id),
            )

    def runs_for_agent(self, agent_id: str) -> list[dict[str, Any]]:
        """Every run of one agent."""
        rows = self.db.query(
            'SELECT * FROM agent_runs WHERE agent_id = ? ORDER BY created_at',
            (agent_id,),
        )
        return [self._row_to_run(row).model_dump(mode='json') for row in rows]

    def counts(self) -> dict[str, Any]:
        """How many runs exist in each state."""
        rows = self.db.query('SELECT state, COUNT(*) AS total FROM agent_runs GROUP BY state')
        counts = {state.value: 0 for state in AgentState}
        for row in rows:
            counts[row['state']] = int(row['total'])
        return counts

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> AgentRun:
        return AgentRun(
            run_id=row['run_id'],
            agent_id=row['agent_id'],
            role=AgentRole(row['role']),
            goal=row['goal'],
            state=AgentState(row['state']),
            steps_used=int(row['steps_used']),
            created_at=float(row['created_at']),
            finished_at=row['finished_at'],
            summary=row['summary'],
            cost=float(row['cost']),
        )


__all__ = ['AgentStore']
