"""Shared resource leases.

Two agents that both need the same exclusive resource must not run at the same
time. A lease makes the exclusion explicit: the first agent gets it, the second
is refused, and the lease expires by itself so a crashed agent cannot hold a
resource forever.

The leases are durable, so a restart does not silently hand the same resource to
two agents.
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

from ..core.clock import now
from ..core.errors import NotFound, Refused
from ..core.ids import new_id
from .store import AgentStore

#: How long a lease is held by default.
DEFAULT_LEASE_TTL = 60.0
#: How many leases may exist at the same time.
DEFAULT_MAX_LEASES = 16
MAX_RESOURCE_CHARS = 128


class Lease(BaseModel):
    """One exclusive hold on a shared resource."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    lease_id: str
    resource: str
    agent_id: str
    acquired_at: float
    expires_at: float
    released_at: float | None = None

    def describe(self) -> dict[str, object]:
        """The JSON shape reported to the HUD and the API."""
        return self.model_dump(mode='json')


class LeaseManager:
    """Hands out exclusive leases on shared resources."""

    def __init__(
        self,
        store: AgentStore,
        *,
        clock: Callable[[], float] = now,
        ttl: float = DEFAULT_LEASE_TTL,
        max_leases: int = DEFAULT_MAX_LEASES,
    ) -> None:
        self.store = store
        self.clock = clock
        self.ttl = float(ttl)
        self.max_leases = int(max_leases)

    # ---------------------------------------------------------------------- leases
    def acquire(self, resource: str, agent_id: str, *, ttl: float | None = None) -> Lease:
        """Take an exclusive lease on a resource.

        Raises Refused when another agent already holds the resource, or when the
        lease budget is exhausted. Re-acquiring a resource the same agent already
        holds returns the existing lease.
        """
        name = str(resource).strip()
        if not name or len(name) > MAX_RESOURCE_CHARS:
            raise Refused(f'the resource name must be 1 to {MAX_RESOURCE_CHARS} characters')
        if not str(agent_id).strip():
            raise Refused('an agent id is required')

        stamp = self.clock()
        held = self.store.lease_for_resource(name, at=stamp)
        if held is not None:
            if held['agent_id'] == agent_id:
                return self._to_lease(held)
            raise Refused(
                f'the resource {name!r} is leased by another agent',
                code='resource_busy',
            )

        active = self.store.active_leases(at=stamp)
        if len(active) >= self.max_leases:
            raise Refused('the shared lease budget is exhausted', code='lease_limit_reached')

        lease = Lease(
            lease_id=new_id('als'),
            resource=name,
            agent_id=agent_id,
            acquired_at=stamp,
            expires_at=stamp + (self.ttl if ttl is None else float(ttl)),
        )
        self.store.insert_lease(lease.model_dump())
        return lease

    def release(self, lease_id: str, agent_id: str) -> Lease:
        """Release a lease. Only the holder may release it."""
        stamp = self.clock()
        for lease in self.leases():
            if lease.lease_id == lease_id:
                if lease.agent_id != agent_id:
                    raise Refused('only the lease holder may release it', code='not_lease_holder')
                self.store.release_lease(lease_id, released_at=stamp)
                return lease.model_copy(update={'released_at': stamp})
        raise NotFound(f'Unknown lease: {lease_id!r}')

    def holder(self, resource: str) -> str | None:
        """The agent currently holding a resource, if any."""
        stamp = self.clock()
        held = self.store.lease_for_resource(str(resource), at=stamp)
        return held['agent_id'] if held else None

    def leases(self) -> list[Lease]:
        """Every lease that is still held and has not expired."""
        stamp = self.clock()
        return [self._to_lease(row) for row in self.store.active_leases(at=stamp)]

    @staticmethod
    def _to_lease(row: dict[str, object]) -> Lease:
        return Lease(
            lease_id=str(row['lease_id']),
            resource=str(row['resource']),
            agent_id=str(row['agent_id']),
            acquired_at=float(row['acquired_at']),
            expires_at=float(row['expires_at']),
            released_at=row['released_at'],
        )


__all__ = ['DEFAULT_LEASE_TTL', 'DEFAULT_MAX_LEASES', 'Lease', 'LeaseManager']
