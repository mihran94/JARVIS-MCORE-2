"""Typed records for the trusted MCP host (MCP-01, blueprint section 8).

An MCP server is a program the assistant may call. Because the server is a program,
it is untrusted by default: it may only be used when the owner has put it on an
explicit allow-list, and every call it receives goes through a decision object first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..tasks.models import RiskLevel


class McpCapabilityStatus(StrEnum):
    """Honest status vocabulary for the MCP capabilities."""

    AVAILABLE = 'available'
    PARTIAL = 'partial'
    DISABLED = 'disabled'
    NOT_AUTHORISED = 'not_authorised'
    NOT_CONFIGURED = 'not_configured'
    NOT_TESTED = 'not_tested'
    UNAVAILABLE = 'unavailable'


class McpOutcome(StrEnum):
    """The three outcomes a decision may carry."""

    ALLOW = 'allow'
    REQUIRE_APPROVAL = 'require_approval'
    DENY = 'deny'


@dataclass(frozen=True)
class McpToolPolicy:
    """The host-side risk policy for one advertised tool."""

    risk: RiskLevel = RiskLevel.R1
    effects: tuple[str, ...] = ()


@dataclass(frozen=True)
class McpServerSpec:
    """An allow-listed MCP server.

    The server is disabled until the owner enables it explicitly. The command is a
    fixed argv: there is no shell, no interpolation and no model-supplied argument.
    Only environment variable *names* are declared; their values are read from the
    owner environment at launch and are never stored.
    """

    server_id: str
    command: str
    args: tuple[str, ...] = ()
    version: str = '1'
    description: str = ''
    scopes: tuple[str, ...] = ()
    enabled: bool = False
    network: bool = False
    default_risk: RiskLevel = RiskLevel.R1
    default_effects: tuple[str, ...] = ()
    env_names: tuple[str, ...] = ()
    tool_policies: tuple[tuple[str, McpToolPolicy], ...] = ()

    def policy_for(self, tool_name: str) -> McpToolPolicy:
        """The policy for one tool, falling back to the server default."""
        for name, policy in self.tool_policies:
            if name == tool_name:
                return policy
        return McpToolPolicy(risk=self.default_risk, effects=self.default_effects)


@dataclass(frozen=True)
class McpToolSpec:
    """One tool advertised by an allow-listed server."""

    tool_id: str
    server_id: str
    name: str
    description: str
    input_schema: dict[str, Any] = field(default_factory=dict)
    risk: RiskLevel = RiskLevel.R1
    effects: tuple[str, ...] = ()
    version: str = '1'


@dataclass(frozen=True)
class McpCallRequest:
    """The exact call an approver is asked about."""

    tool_id: str
    server_id: str
    arguments_hash: str
    risk: RiskLevel
    effects: tuple[str, ...]
    actor: str


@dataclass(frozen=True)
class McpDecision:
    """The decision object produced for every MCP tool call.

    A decision is produced even when the call is refused, so the audit trail always
    explains why something did or did not happen.
    """

    tool_id: str
    server_id: str
    outcome: str
    reason: str
    risk: RiskLevel | None = None
    effects: tuple[str, ...] = ()
    arguments_hash: str = ''
    decided_at: float = 0.0

    @property
    def allowed(self) -> bool:
        return self.outcome == McpOutcome.ALLOW.value

    @property
    def needs_approval(self) -> bool:
        return self.outcome == McpOutcome.REQUIRE_APPROVAL.value

    @property
    def denied(self) -> bool:
        return self.outcome == McpOutcome.DENY.value


@dataclass(frozen=True)
class McpCallResult:
    """The result of one MCP tool call."""

    decision: McpDecision
    status: str
    output: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == 'succeeded'


__all__ = [
    'McpCallRequest',
    'McpCallResult',
    'McpCapabilityStatus',
    'McpDecision',
    'McpOutcome',
    'McpServerSpec',
    'McpToolPolicy',
    'McpToolSpec',
]
