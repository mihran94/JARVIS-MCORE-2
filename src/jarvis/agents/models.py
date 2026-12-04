"""Typed records for bounded multi-agent orchestration (F6-05).

An agent is a named, scoped worker. It may read, and it may only cause an effect
by asking the central permission gateway, which routes the request through the
same policy, approval and broker path as everything else.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..tasks.models import RiskLevel


class AgentRole(StrEnum):
    """The role of an agent."""

    RESEARCHER = 'researcher'
    ANALYST = 'analyst'
    WRITER = 'writer'
    VERIFIER = 'verifier'


class AgentState(StrEnum):
    """The lifecycle of one agent run."""

    IDLE = 'idle'
    RUNNING = 'running'
    SUCCEEDED = 'succeeded'
    REFUSED = 'refused'
    FAILED = 'failed'


class AgentSpec(BaseModel):
    """What an agent is allowed to be and to do.

    read_only defaults to True: an agent that may cause effects has to say so
    explicitly, and even then every effect still needs an owner approval.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    agent_id: str
    role: AgentRole
    read_only: bool = True
    #: The tool ids this agent may read through the gateway.
    allowed_scopes: tuple[str, ...] = ()
    max_steps: int = Field(default=4, ge=1, le=16)
    description: str = ''


class GatewayRequest(BaseModel):
    """One agent request to the permission gateway.

    A request is a proposal. It carries the exact action hash an approval must
    be bound to, and it names the agent that asked, so the gateway can refuse an
    agent that tries to approve itself.
    """

    model_config = ConfigDict(extra='forbid')

    request_id: str
    agent_id: str
    tool_id: str
    risk: RiskLevel = RiskLevel.R0
    action_hash: str
    summary: str = ''
    target: str | None = None
    effects: tuple[str, ...] = ()
    approval_id: str | None = None
    approved_by: str | None = None
    #: The exact typed arguments the tool will be invoked with. Without them the request
    #: cannot become a broker action, so the gateway refuses to claim an effect.
    typed_args: dict[str, Any] = Field(default_factory=dict)


class GatewayApproval(BaseModel):
    """An owner approval, bound to one exact action and usable only once.

    The record is mutable because the gateway marks it as consumed when the
    action runs. An approval that has been consumed can never be used again.
    """

    model_config = ConfigDict(extra='forbid')

    approval_id: str
    request_id: str
    action_hash: str
    approved_by: str
    created_at: float
    expires_at: float
    consumed_at: float | None = None


class GatewayDecision(BaseModel):
    """The gateway answer. It is always explicit, never a silent no."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    request_id: str
    allowed: bool
    reason: str
    risk: RiskLevel
    agent_id: str
    executed: bool = False
    result: dict[str, Any] = Field(default_factory=dict)


class AgentRun(BaseModel):
    """The record of one agent run."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    run_id: str
    agent_id: str
    role: AgentRole
    goal: str
    state: AgentState
    steps_used: int = 0
    created_at: float = 0.0
    finished_at: float | None = None
    summary: str = ''
    cost: float = 0.0


__all__ = [
    'AgentRole',
    'AgentRun',
    'AgentSpec',
    'AgentState',
    'GatewayApproval',
    'GatewayDecision',
    'GatewayRequest',
]
