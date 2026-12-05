"""The MCP tool gateway: the only path from a tool call to an MCP server.

Every call produces a decision object before anything happens, including the calls
that are refused. The gateway enforces, in this order:

* the tool must be registered and its server must be allow-listed and enabled;
* a server that wants network access is refused;
* a tool description that tries to instruct the assistant is refused;
* credential-shaped arguments are refused, because a token is never forwarded;
* arguments are validated against the published schema;
* R3 is denied, R0 is allowed, and R1 and R2 need an explicit owner approval.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from ..audit.log import AuditLog
from ..core.clock import now as clock_now
from ..core.errors import Refused, ToolFailed, ValidationFailed
from ..core.hashing import digest
from ..core.ids import new_id
from ..core.redaction import redact
from ..memory.poisoning import scan_content
from ..storage.db import Database
from ..tasks.models import RiskLevel
from . import schema
from .client import McpClient
from .models import (
    McpCallRequest,
    McpCallResult,
    McpDecision,
    McpOutcome,
    McpServerSpec,
    McpToolSpec,
)
from .registry import McpRegistry
from .validate import is_credential_argument, validate_arguments


class ToolGateway(Protocol):
    """The contract the application uses to call a tool.

    The policy engine is not extended for MCP: the gateway is the MCP-shaped policy
    decision point and it produces the same kind of decision object.
    """

    def call(
        self, tool_id: str, arguments: dict[str, Any], *, actor: str = 'local-owner'
    ) -> McpCallResult: ...


class McpToolGateway:
    """Calls allow-listed MCP tools behind an explicit decision."""

    def __init__(
        self,
        registry: McpRegistry,
        *,
        db: Database,
        clients: Mapping[str, McpClient] | None = None,
        audit: AuditLog | None = None,
        approver: Callable[[McpCallRequest], bool] | None = None,
        clock: Callable[[], float] = clock_now,
        owner_id: str = 'local-owner',
    ):
        schema.apply(db.conn)
        self.registry = registry
        self.db = db
        self.clients = dict(clients or {})
        self.audit = audit
        self.approver = approver
        self.clock = clock
        self.owner_id = owner_id

    # ---------------------------------------------------------------------- call
    def call(
        self,
        tool_id: str,
        arguments: dict[str, Any],
        *,
        actor: str | None = None,
    ) -> McpCallResult:
        """Call one tool. Never raises for a policy refusal; returns the decision."""
        who = actor or self.owner_id
        started = self.clock()
        payload = dict(arguments or {})
        arguments_hash = digest({'tool_id': tool_id, 'arguments': payload})

        try:
            tool = self.registry.tool(tool_id)
        except Refused as exc:
            decision = McpDecision(
                tool_id=tool_id,
                server_id='',
                outcome=McpOutcome.DENY.value,
                reason=exc.code,
                arguments_hash=arguments_hash,
                decided_at=started,
            )
            return self._record(decision, status='blocked', error_code=exc.code, started=started, actor=who)

        try:
            server = self.registry.spec(tool.server_id)
        except Refused as exc:
            decision = McpDecision(
                tool_id=tool_id,
                server_id=tool.server_id,
                outcome=McpOutcome.DENY.value,
                reason=exc.code,
                risk=tool.risk,
                effects=tool.effects,
                arguments_hash=arguments_hash,
                decided_at=started,
            )
            return self._record(decision, status='blocked', error_code=exc.code, started=started, actor=who)

        decision = self._decide(tool, server, payload, arguments_hash, who, started)
        if not decision.allowed:
            return self._record(decision, status='blocked', error_code=decision.reason, started=started, actor=who)

        client = self.clients.get(tool.server_id)
        if client is None:
            blocked = McpDecision(
                tool_id=tool_id,
                server_id=tool.server_id,
                outcome=McpOutcome.DENY.value,
                reason='mcp_client_unavailable',
                risk=tool.risk,
                effects=tool.effects,
                arguments_hash=arguments_hash,
                decided_at=started,
            )
            return self._record(blocked, status='blocked', error_code='mcp_client_unavailable', started=started, actor=who)

        try:
            raw = client.call_tool(tool.name, payload)
        except ToolFailed as exc:
            failed = McpDecision(
                tool_id=tool_id,
                server_id=tool.server_id,
                outcome=decision.outcome,
                reason=f'{decision.reason}_failed',
                risk=tool.risk,
                effects=tool.effects,
                arguments_hash=arguments_hash,
                decided_at=started,
            )
            return self._record(failed, status='failed', error_code=exc.code, started=started, actor=who)

        return self._record(decision, status='succeeded', output=redact(raw), started=started, actor=who)

    # ------------------------------------------------------------------- decision
    def _decide(
        self,
        tool: McpToolSpec,
        server: McpServerSpec,
        arguments: dict[str, Any],
        arguments_hash: str,
        actor: str,
        ts: float,
    ) -> McpDecision:
        """Produce the decision object for one call."""
        base = {
            'tool_id': tool.tool_id,
            'server_id': tool.server_id,
            'risk': tool.risk,
            'effects': tool.effects,
            'arguments_hash': arguments_hash,
            'decided_at': ts,
        }
        if not server.enabled:
            return McpDecision(outcome=McpOutcome.DENY.value, reason='mcp_server_not_enabled', **base)
        if server.network:
            return McpDecision(
                outcome=McpOutcome.DENY.value, reason='mcp_network_server_refused', **base
            )
        if scan_content(tool.description):
            return McpDecision(
                outcome=McpOutcome.DENY.value, reason='mcp_malicious_tool_description', **base
            )
        for name in arguments:
            if is_credential_argument(name):
                return McpDecision(
                    outcome=McpOutcome.DENY.value,
                    reason='mcp_credential_forwarding_refused',
                    **base,
                )
        try:
            validate_arguments(tool.input_schema, arguments)
        except ValidationFailed as exc:
            return McpDecision(outcome=McpOutcome.DENY.value, reason=exc.code, **base)

        if tool.risk is RiskLevel.R3:
            return McpDecision(outcome=McpOutcome.DENY.value, reason='mcp_risk_denied', **base)
        if tool.risk is RiskLevel.R0:
            return McpDecision(outcome=McpOutcome.ALLOW.value, reason='mcp_read_only_tool', **base)

        request = McpCallRequest(
            tool_id=tool.tool_id,
            server_id=tool.server_id,
            arguments_hash=arguments_hash,
            risk=tool.risk,
            effects=tool.effects,
            actor=actor,
        )
        if self.approver is not None:
            try:
                approved = bool(self.approver(request))
            except Exception:
                approved = False
            if approved:
                return McpDecision(
                    outcome=McpOutcome.ALLOW.value, reason='mcp_owner_approved', **base
                )
        return McpDecision(
            outcome=McpOutcome.REQUIRE_APPROVAL.value, reason='mcp_owner_approval_required', **base
        )

    # ------------------------------------------------------------------- recording
    def _record(
        self,
        decision: McpDecision,
        *,
        status: str,
        output: dict[str, Any] | None = None,
        error_code: str | None = None,
        started: float | None = None,
        actor: str | None = None,
    ) -> McpCallResult:
        """Persist and audit one decision."""
        finished = self.clock()
        duration = max(0.0, finished - (started if started is not None else finished)) * 1000.0

        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO mcp_call_decisions (decision_id, tool_id, server_id, actor, outcome, reason, '
                'risk, effects, arguments_hash, status, output, error_code, decided_at, duration_ms) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    new_id('mcd'),
                    decision.tool_id,
                    decision.server_id,
                    actor or self.owner_id,
                    decision.outcome,
                    decision.reason,
                    decision.risk.value if decision.risk else None,
                    json.dumps(list(decision.effects), ensure_ascii=True),
                    decision.arguments_hash,
                    status,
                    json.dumps(output or {}, sort_keys=True, ensure_ascii=True, default=str),
                    error_code,
                    decision.decided_at,
                    duration,
                ),
            )
        if self.audit is not None:
            self.audit.append(
                event='mcp.tool_call',
                actor=actor or self.owner_id,
                decision=decision.outcome,
                reason=decision.reason,
                metadata={
                    'tool_id': decision.tool_id,
                    'server_id': decision.server_id,
                    'status': status,
                    'error_code': error_code,
                },
            )
        return McpCallResult(
            decision=decision,
            status=status,
            output=output or {},
            error_code=error_code,
        )

    # --------------------------------------------------------------------- report
    def decisions(self, *, tool_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """Recent decisions, newest first. Used by the HUD and by tests."""
        if tool_id is None:
            rows = self.db.query(
                'SELECT * FROM mcp_call_decisions ORDER BY decided_at DESC, rowid DESC LIMIT ?',
                (limit,),
            )
        else:
            rows = self.db.query(
                'SELECT * FROM mcp_call_decisions WHERE tool_id = ? '
                'ORDER BY decided_at DESC, rowid DESC LIMIT ?',
                (tool_id, limit),
            )

        return [
            {
                'tool_id': row['tool_id'],
                'server_id': row['server_id'],
                'outcome': row['outcome'],
                'reason': row['reason'],
                'status': row['status'],
                'risk': row['risk'],
                'error_code': row['error_code'],
                'decided_at': row['decided_at'],
            }
            for row in rows
        ]


__all__ = ['McpToolGateway', 'ToolGateway']
