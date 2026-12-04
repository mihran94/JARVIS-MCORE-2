"""Policy engine decisions for every risk level and every rejection reason."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.clock import now
from jarvis.policy.engine import PolicyEngine
from jarvis.policy.risk import ALLOW, DENY, REQUIRE_APPROVAL
from jarvis.tasks.models import ActionProposal, RiskLevel
from jarvis.tools.builtin import build_registry


@pytest.fixture
def registry():
    return build_registry()


@pytest.fixture
def engine(registry, tmp_path: Path):
    return PolicyEngine(registry, permitted_root=tmp_path)


def proposal(tmp_path: Path, **overrides) -> ActionProposal:
    base = {
        'action_id': 'act_' + '0' * 32,
        'task_id': 'tsk_' + '0' * 32,
        'seq': 1,
        'tool_id': 'system.stats',
        'tool_version': '1',
        'typed_args': {},
        'risk': RiskLevel.R0,
        'target': None,
        'effects': ('read_local_system_stats',),
        'estimated_cost': 0.0,
        'idempotency_key': 'k',
        'expires_at': now() + 600,
    }
    base.update(overrides)
    return ActionProposal(**base)


def test_r0_read_only_is_allowed(engine):
    decision = engine.evaluate(proposal(Path('.')), stopped=False, ts=now())
    assert decision.outcome == ALLOW
    assert decision.allowed


def test_r1_requires_approval(engine, tmp_path: Path):
    item = proposal(
        tmp_path,
        tool_id='system.report',
        risk=RiskLevel.R1,
        effects=('read_local_system_stats', 'create_new_json_file'),
        typed_args={'name': 'r', 'suffix': '.json'},
        target=str(tmp_path / 'r.json'),
    )
    decision = engine.evaluate(item, stopped=False, ts=now())
    assert decision.outcome == REQUIRE_APPROVAL
    assert decision.needs_approval


def test_emergency_stop_denies_everything(engine):
    decision = engine.evaluate(proposal(Path('.')), stopped=True, ts=now())
    assert decision.outcome == DENY
    assert decision.reason == 'emergency_stop_active'


def test_unregistered_tool_is_denied(engine):
    item = proposal(Path('.'), tool_id='shell.exec')
    decision = engine.evaluate(item, stopped=False, ts=now())
    assert decision.denied
    assert decision.reason == 'unregistered_tool'


def test_tool_version_mismatch_is_denied(engine):
    decision = engine.evaluate(proposal(Path('.'), tool_version='99'), stopped=False, ts=now())
    assert decision.reason == 'tool_version_mismatch'


def test_effect_mismatch_is_denied(engine):
    decision = engine.evaluate(proposal(Path('.'), effects=('read_local_system_stats', 'delete_everything')), stopped=False, ts=now())
    assert decision.reason == 'effect_mismatch'


def test_understated_risk_is_denied(engine, tmp_path: Path):
    """A proposal claiming R0 for an R1 tool must not be allowed."""
    item = proposal(
        tmp_path,
        tool_id='system.report',
        risk=RiskLevel.R0,
        effects=('read_local_system_stats', 'create_new_json_file'),
        typed_args={'name': 'r', 'suffix': '.json'},
        target=str(tmp_path / 'r.json'),
    )
    decision = engine.evaluate(item, stopped=False, ts=now())
    assert decision.reason == 'risk_mismatch'


def test_invalid_typed_args_are_denied(engine):
    decision = engine.evaluate(proposal(Path('.'), typed_args={'unexpected': 1}), stopped=False, ts=now())
    assert decision.reason == 'invalid_typed_args'


def test_paid_action_is_denied(engine):
    decision = engine.evaluate(proposal(Path('.'), estimated_cost=0.01), stopped=False, ts=now())
    assert decision.reason == 'paid_action_not_permitted'


def test_expired_proposal_is_denied(engine):
    decision = engine.evaluate(proposal(Path('.'), expires_at=now() - 1), stopped=False, ts=now())
    assert decision.reason == 'proposal_expired'


def test_missing_target_for_file_tool_is_denied(engine, tmp_path: Path):
    item = proposal(
        tmp_path,
        tool_id='system.report',
        risk=RiskLevel.R1,
        effects=('read_local_system_stats', 'create_new_json_file'),
        typed_args={'name': 'r', 'suffix': '.json'},
        target=None,
    )
    assert engine.evaluate(item, stopped=False, ts=now()).reason == 'missing_target'


def test_target_outside_permitted_root_is_denied(engine, tmp_path: Path):
    item = proposal(
        tmp_path,
        tool_id='system.report',
        risk=RiskLevel.R1,
        effects=('read_local_system_stats', 'create_new_json_file'),
        typed_args={'name': 'r', 'suffix': '.json'},
        target=str(tmp_path.parent / 'outside.json'),
    )
    assert engine.evaluate(item, stopped=False, ts=now()).reason == 'target_outside_permitted_root'


def test_r3_is_denied_by_default(registry, tmp_path: Path):
    from pydantic import BaseModel, ConfigDict

    from jarvis.policy.registry import ToolRegistry
    from jarvis.tools.base import Tool, ToolContext, ToolOutcome, ToolSpec

    class Args(BaseModel):
        model_config = ConfigDict(extra='forbid')

    class RestrictedTool(Tool):
        spec = ToolSpec(
            tool_id='test.restricted',
            version='1',
            title='restricted',
            risk=RiskLevel.R3,
            effects=('destroy_something',),
            args_model=Args,
        )

        def run(self, args, ctx: ToolContext) -> ToolOutcome:  # pragma: no cover - never reached
            raise AssertionError('R3 tool must never execute')

    custom = ToolRegistry()
    custom.register(RestrictedTool())
    engine = PolicyEngine(custom, permitted_root=tmp_path)
    item = proposal(
        tmp_path,
        tool_id='test.restricted',
        risk=RiskLevel.R3,
        effects=('destroy_something',),
        typed_args={},
    )
    decision = engine.evaluate(item, stopped=False, ts=now())
    assert decision.denied
    assert decision.reason == 'R3_deny'
