"""The deterministic mock provider: reproducible, typed, and registry bound."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.clock import now
from jarvis.core.ids import new_id
from jarvis.providers.base import PlanRequest
from jarvis.providers.mock import MAX_GOAL_CHARS, MockProvider
from jarvis.tasks.models import Limits, RiskLevel
from jarvis.tools.builtin import build_registry


@pytest.fixture
def provider():
    return MockProvider(build_registry())


def request(goal: str, workspace: Path, **overrides) -> PlanRequest:
    base = {
        'goal': goal,
        'locale': 'en',
        'workspace': workspace,
        'now': now(),
        'limits': Limits(),
        'allocate_action_id': lambda: new_id('act'),
    }
    base.update(overrides)
    return PlanRequest(**base)


def test_capabilities_declare_no_inference_and_no_network(provider):
    caps = provider.capabilities()
    assert caps.inference is False
    assert caps.network is False
    assert caps.live_audio is False
    assert caps.streaming is False


def test_health_is_local_only(provider):
    health = provider.health()
    assert health.healthy is True
    assert 'no network' in health.detail


def test_stats_intent(tmp_path: Path, provider):
    result = provider.plan(request('check my pc status', tmp_path))
    assert result.understood
    assert result.intent == 'stats'
    assert [a.tool_id for a in result.actions] == ['system.stats']
    assert result.actions[0].risk is RiskLevel.R0
    assert result.actions[0].target is None


def test_report_intent_names_the_exact_path(tmp_path: Path, provider):
    result = provider.plan(request('create a system report', tmp_path))
    assert result.understood
    action = result.actions[0]
    assert action.tool_id == 'system.report'
    assert action.risk is RiskLevel.R1
    assert action.target == str(tmp_path / f'system-{action.action_id}.json')
    assert action.typed_args == {'name': f'system-{action.action_id}', 'suffix': '.json'}


def test_combined_goal_orders_actions_deterministically(tmp_path: Path, provider):
    result = provider.plan(request('check my pc and create a system report', tmp_path))
    assert [a.tool_id for a in result.actions] == ['system.stats', 'system.report']
    assert result.intent == 'stats+report'


def test_create_file_intent(tmp_path: Path, provider):
    result = provider.plan(request('create a file named notes with content "hello jarvis"', tmp_path))
    action = result.actions[0]
    assert action.tool_id == 'workspace.create_file'
    assert action.typed_args == {'name': 'notes', 'suffix': '.txt', 'content': 'hello jarvis'}
    assert action.target == str(tmp_path / 'notes.txt')


def test_unsupported_goal_is_reported_not_guessed(tmp_path: Path, provider):
    result = provider.plan(request('send an email to my accountant', tmp_path))
    assert not result.understood
    assert result.intent == 'unsupported_intent'
    assert result.actions == ()


def test_empty_goal(tmp_path: Path, provider):
    result = provider.plan(request('   ', tmp_path))
    assert not result.understood
    assert result.intent == 'empty_goal'


def test_goal_too_long(tmp_path: Path, provider):
    result = provider.plan(request('a' * (MAX_GOAL_CHARS + 1), tmp_path))
    assert not result.understood
    assert result.intent == 'goal_too_long'


def test_control_characters_rejected(tmp_path: Path, provider):
    result = provider.plan(request('check my pc\x00status', tmp_path))
    assert not result.understood
    assert result.intent == 'control_characters'


def test_plan_size_respects_task_limits(tmp_path: Path, provider):
    limits = Limits(max_actions=1)
    result = provider.plan(request('check my pc and create a system report', tmp_path, limits=limits))
    assert not result.understood
    assert result.intent == 'plan_too_large'


def test_plan_copies_risk_and_effects_from_the_registry(tmp_path: Path, provider):
    spec, _ = provider.registry.get('system.report')
    action = provider.plan(request('create a system report', tmp_path)).actions[0]
    assert action.risk is spec.risk
    assert action.effects == tuple(spec.effects)
    assert action.tool_version == spec.version


def test_unregistered_tool_is_not_planned(tmp_path: Path):
    from jarvis.policy.registry import ToolRegistry

    empty = MockProvider(ToolRegistry())
    result = empty.plan(request('check my pc status', tmp_path))
    assert not result.understood
    assert result.intent == 'tool_unavailable'


def test_planning_is_deterministic(tmp_path: Path, provider):
    """Same goal, same plan shape. Action ids are fresh by design, so they are excluded."""
    first = provider.plan(request('check my pc and create a system report', tmp_path))
    second = provider.plan(request('check my pc and create a system report', tmp_path))
    assert first.intent == second.intent
    assert [a.tool_id for a in first.actions] == [a.tool_id for a in second.actions]
    assert [a.risk for a in first.actions] == [a.risk for a in second.actions]
    assert [a.effects for a in first.actions] == [a.effects for a in second.actions]
    assert [a.action_id for a in first.actions] != [a.action_id for a in second.actions]


def test_french_goal_is_recognised(tmp_path: Path, provider):
    result = provider.plan(request('verifie le systeme et cree un rapport', tmp_path))
    assert result.understood
    assert 'stats' in result.intent


def test_usage_reports_zero_cost(tmp_path: Path, provider):
    result = provider.plan(request('check my pc status', tmp_path))
    assert result.usage['cost'] == 0.0
    assert result.usage['input_tokens'] == 0
