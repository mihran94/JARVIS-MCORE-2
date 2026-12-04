"""The central permission and tool gateway.

Every side effect an agent could cause goes through this one object. The rules are
enforced here, in application code, at the moment of the request:

1. The agent must be registered, and a read-only agent may only read.
2. A read request must name a tool the agent is scoped for.
3. A side effect needs an owner approval that is bound to the exact action hash,
   is unexpired and has not been used before.
4. **An agent may never approve anything.** An approval whose approver is an
   agent, or whose approver is the requesting agent, is refused. The owner is the
   only approver.

The gateway never performs an effect itself. It delegates to the injected
executor, which is expected to be the ordinary tool broker, so the same policy
gateway, approval service and audit log apply.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from ..core.clock import now
from ..core.errors import Refused
from ..core.ids import new_id
from ..tasks.models import RiskLevel
from .models import AgentSpec, GatewayApproval, GatewayDecision, GatewayRequest

#: How long an owner approval stays usable.
DEFAULT_APPROVAL_TTL = 300.0
#: How many side effects one gateway may let through in total.
DEFAULT_MAX_SIDE_EFFECTS = 32


class AuditSink(Protocol):
    """The append-only audit log, used as it is and never re-implemented."""

    def append(
        self,
        *,
        event: str,
        actor: str = 'system',
        task_id: str | None = None,
        action_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int: ...


class PermissionGateway:
    """The only path from an agent to a side effect."""

    def __init__(
        self,
        *,
        owner_id: str = 'local-owner',
        executor: Callable[[GatewayRequest], dict[str, Any]] | None = None,
        audit: AuditSink | None = None,
        max_side_effects: int = DEFAULT_MAX_SIDE_EFFECTS,
        approval_ttl: float = DEFAULT_APPROVAL_TTL,
        clock: Callable[[], float] = now,
    ) -> None:
        self.owner_id = owner_id
        self._executor = executor
        self.audit = audit
        self.max_side_effects = int(max_side_effects)
        self.approval_ttl = float(approval_ttl)
        self.clock = clock
        self._agents: dict[str, AgentSpec] = {}
        self._approvals: dict[str, GatewayApproval] = {}
        self._side_effects = 0

    # ------------------------------------------------------------------- registry
    def register_agent(self, spec: AgentSpec) -> AgentSpec:
        """Register an agent. The registry is the gateway's scope list."""
        self._agents[spec.agent_id] = spec
        return spec

    def agents(self) -> dict[str, AgentSpec]:
        """Every registered agent."""
        return dict(self._agents)

    def is_agent(self, identity: str) -> bool:
        """True when the identity belongs to a registered agent."""
        return identity in self._agents

    # ------------------------------------------------------------------ approvals
    def approve(self, request: GatewayRequest, *, approver: str) -> GatewayApproval:
        """Record an owner approval for one exact action.

        Raises Refused when the approver is not the owner, and in particular when
        the approver is an agent: **an agent cannot approve its own action, and
        no agent can approve another agent's action either.**
        """
        if approver == request.agent_id:
            raise Refused(
                'an agent cannot approve its own action',
                code='agent_cannot_approve_own_action',
            )
        if self.is_agent(approver):
            raise Refused(
                'an agent cannot approve another agent action',
                code='agent_to_agent_approval_refused',
            )
        if approver != self.owner_id:
            raise Refused('only the owner may approve an agent action', code='only_the_owner_may_approve')

        stamp = self.clock()
        approval = GatewayApproval(
            approval_id=new_id('gap'),
            request_id=request.request_id,
            action_hash=request.action_hash,
            approved_by=approver,
            created_at=stamp,
            expires_at=stamp + self.approval_ttl,
        )
        self._approvals[approval.approval_id] = approval
        self._audit(
            'agent_action_approved',
            actor=approver,
            action_id=request.request_id,
            decision='allow',
            reason='owner_approval',
            metadata={'agent_id': request.agent_id, 'tool_id': request.tool_id, 'risk': request.risk.value},
        )
        return approval

    def approvals(self) -> list[GatewayApproval]:
        """Every approval the gateway has issued."""
        return list(self._approvals.values())

    # ------------------------------------------------------------------- requests
    def submit(self, request: GatewayRequest) -> GatewayDecision:
        """Decide one agent request, and execute it when it is allowed.

        A refusal is always explicit: the reason names the rule that stopped it.
        """
        spec = self._agents.get(request.agent_id)
        if spec is None:
            return self._decide(request, False, 'unknown_agent')

        if request.risk is RiskLevel.R0:
            if request.tool_id not in spec.allowed_scopes:
                return self._decide(request, False, 'scope_not_granted')
            # A read is delegated to the same executor, so it still goes through the policy
            # gateway, the tool broker and the audit log. It never touches the side-effect
            # budget, because a read is not a side effect.
            read_result: dict[str, Any] = {}
            read_executed = False
            if self._executor is not None:
                read_result = self._executor(request)
                read_executed = (
                    bool(read_result.get('executed', True)) if isinstance(read_result, dict) else True
                )
            return self._decide(
                request,
                True,
                'read_only_within_scope',
                executed=read_executed,
                result=read_result,
            )

        if spec.read_only:
            return self._decide(request, False, 'agent_is_read_only')

        if request.approved_by is not None:
            if request.approved_by == request.agent_id:
                return self._decide(request, False, 'agent_cannot_approve_own_action')
            if self.is_agent(request.approved_by):
                return self._decide(request, False, 'agent_to_agent_approval_refused')

        approval = self._approvals.get(request.approval_id or '')
        if approval is None:
            return self._decide(request, False, 'approval_required')
        if approval.consumed_at is not None:
            return self._decide(request, False, 'approval_already_used')
        if approval.expires_at <= self.clock():
            return self._decide(request, False, 'approval_expired')
        if approval.action_hash != request.action_hash:
            return self._decide(request, False, 'approval_hash_mismatch')
        if approval.approved_by == request.agent_id:
            return self._decide(request, False, 'agent_cannot_approve_own_action')
        if self.is_agent(approval.approved_by):
            return self._decide(request, False, 'agent_to_agent_approval_refused')
        if approval.approved_by != self.owner_id:
            return self._decide(request, False, 'only_the_owner_may_approve')

        if self._side_effects >= self.max_side_effects:
            return self._decide(request, False, 'side_effect_budget_exceeded')

        approval.consumed_at = self.clock()
        self._side_effects += 1

        result: dict[str, Any] = {}
        executed = False
        if self._executor is not None:
            result = self._executor(request)
            # An executor may legitimately only *queue* work, for example because the
            # broker still needs the owner's exact approval. It must be able to say so:
            # claiming an effect that did not happen would be a lie in the audit trail.
            executed = bool(result.get('executed', True)) if isinstance(result, dict) else True
        return self._decide(request, True, 'owner_approved', executed=executed, result=result)

    # ------------------------------------------------------------------- internals
    def _decide(
        self,
        request: GatewayRequest,
        allowed: bool,
        reason: str,
        *,
        executed: bool = False,
        result: dict[str, Any] | None = None,
    ) -> GatewayDecision:
        decision = GatewayDecision(
            request_id=request.request_id,
            allowed=allowed,
            reason=reason,
            risk=request.risk,
            agent_id=request.agent_id,
            executed=executed,
            result=result or {},
        )
        self._audit(
            'agent_gateway_decision',
            actor=f'agent:{request.agent_id}',
            action_id=request.request_id,
            decision='allow' if allowed else 'deny',
            reason=reason,
            metadata={'tool_id': request.tool_id, 'risk': request.risk.value},
        )
        return decision

    def _audit(
        self,
        event: str,
        *,
        actor: str,
        action_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if self.audit is None:
            return
        self.audit.append(
            event=event,
            actor=actor,
            action_id=action_id,
            decision=decision,
            reason=reason,
            metadata=metadata,
        )


__all__ = [
    'DEFAULT_APPROVAL_TTL',
    'DEFAULT_MAX_SIDE_EFFECTS',
    'AuditSink',
    'PermissionGateway',
]
