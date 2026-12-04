"""Policy decision engine.

Evaluated twice: once when a plan is accepted, and again inside the broker immediately
before dispatch. The second evaluation is the one that matters, because tool outputs,
documents and model proposals are untrusted data and may have changed in between.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ..core.errors import UnsafePath
from ..core.paths import assert_within, is_reserved_device_name
from ..tasks.models import ActionProposal, RiskLevel
from .registry import ToolRegistry
from .risk import ALLOW, DEFAULT_OUTCOME, DENY, PHASE1_MAX_COST, REQUIRE_APPROVAL


@dataclass(frozen=True)
class Decision:
    outcome: str
    reason: str
    risk: RiskLevel | None = None

    @property
    def allowed(self) -> bool:
        return self.outcome == ALLOW

    @property
    def needs_approval(self) -> bool:
        return self.outcome == REQUIRE_APPROVAL

    @property
    def denied(self) -> bool:
        return self.outcome == DENY


class PolicyEngine:
    def __init__(self, registry: ToolRegistry, *, permitted_root: Path, max_cost: float = PHASE1_MAX_COST):
        self.registry = registry
        self.permitted_root = Path(permitted_root)
        self.max_cost = max_cost

    def evaluate(self, proposal: ActionProposal, *, stopped: bool, ts: float) -> Decision:
        """Decide allow / require_approval / deny for one proposed action."""
        if stopped:
            return Decision(DENY, 'emergency_stop_active')

        if not self.registry.known(proposal.tool_id):
            return Decision(DENY, 'unregistered_tool')

        spec, _ = self.registry.get(proposal.tool_id)

        if proposal.tool_version != spec.version:
            return Decision(DENY, 'tool_version_mismatch')
        if tuple(proposal.effects) != spec.effects:
            return Decision(DENY, 'effect_mismatch')
        if proposal.risk is not spec.risk:
            return Decision(DENY, 'risk_mismatch')

        try:
            spec.args_model.model_validate(proposal.typed_args)
        except ValidationError:
            return Decision(DENY, 'invalid_typed_args')

        if proposal.estimated_cost > self.max_cost:
            return Decision(DENY, 'paid_action_not_permitted')
        if proposal.expires_at <= ts:
            return Decision(DENY, 'proposal_expired')

        if spec.writes_file:
            if not proposal.target:
                return Decision(DENY, 'missing_target')
            if is_reserved_device_name(proposal.target):
                return Decision(DENY, 'reserved_device_name')
            try:
                assert_within(self.permitted_root, Path(proposal.target))
            except UnsafePath:
                return Decision(DENY, 'target_outside_permitted_root')

        outcome = DEFAULT_OUTCOME[spec.risk]
        return Decision(outcome, f'{spec.risk.value}_{outcome}', risk=spec.risk)
