"""Bounded multi-agent collaboration (F6-05).

A small, bounded set of named agents may work on independent read-only tasks at
the same time. Shared resources are protected by leases, and every side effect an
agent could cause is routed through one central permission gateway.

An agent never approves anything: the owner is the only approver, and the
gateway refuses an approval that comes from an agent, including an agent
approving its own action.
"""

from __future__ import annotations

from .gateway import DEFAULT_APPROVAL_TTL, DEFAULT_MAX_SIDE_EFFECTS, PermissionGateway
from .leases import DEFAULT_LEASE_TTL, DEFAULT_MAX_LEASES, Lease, LeaseManager
from .models import (
    AgentRole,
    AgentRun,
    AgentSpec,
    AgentState,
    GatewayApproval,
    GatewayDecision,
    GatewayRequest,
)
from .orchestrator import (
    DEFAULT_MAX_AGENTS,
    DEFAULT_MAX_STEPS,
    AgentContext,
    AgentOrchestrator,
    AgentStack,
    build_agent_stack,
    capability_report,
)
from .schema import MIGRATIONS
from .store import AgentStore

__all__ = [
    'DEFAULT_APPROVAL_TTL',
    'DEFAULT_LEASE_TTL',
    'DEFAULT_MAX_AGENTS',
    'DEFAULT_MAX_LEASES',
    'DEFAULT_MAX_SIDE_EFFECTS',
    'DEFAULT_MAX_STEPS',
    'MIGRATIONS',
    'AgentContext',
    'AgentOrchestrator',
    'AgentRole',
    'AgentRun',
    'AgentSpec',
    'AgentState',
    'AgentStore',
    'AgentStack',
    'GatewayApproval',
    'GatewayDecision',
    'GatewayRequest',
    'Lease',
    'LeaseManager',
    'PermissionGateway',
    'build_agent_stack',
    'capability_report',
]
