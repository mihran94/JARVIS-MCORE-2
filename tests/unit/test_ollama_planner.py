"""Local model decisions cannot grant execution authority or invent success."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from jarvis.core.errors import Refused
from jarvis.policy.registry import ToolRegistry
from jarvis.providers.base import PlanRequest
from jarvis.providers.ollama import OllamaProvider, _object
from jarvis.tasks.models import Limits, RiskLevel
from jarvis.tools.builtin import build_registry


class Runtime:
    def __init__(self, *decisions, installed=True):
        self.decisions = list(decisions)
        self.installed = installed
        self.calls = []

    def __call__(self, method, path, payload=None, **options):
        assert options['host'] == '127.0.0.1' and options['port'] == 11434
        assert 0 < options['timeout'] <= 30
        self.calls.append((method, path, payload))
        if path == '/api/tags':
            return {'models': [{'name': 'owner:installed'}]} if self.installed else {'models': []}
        assert path == '/api/generate' and method == 'POST'
        assert payload['model'] == 'owner:installed' and payload['stream'] is False
        text = self.decisions.pop(0)
        return {'response': text if isinstance(text, str) else json.dumps(text), 'done': True}


@pytest.fixture
def request_plan(tmp_path):
    return PlanRequest('Create a report', 'ta', tmp_path, 1.0, Limits(), lambda: 'act-local')


def decisions(tool='system.stats', arguments=None):
    return ({'action': 'tool', 'tool': tool},
            {'action': 'tool', 'tool': tool, 'arguments': arguments or {}})


def provider(runtime, registry=None, **kwargs):
    return OllamaProvider(registry or build_registry(), model='owner:installed', request_json=runtime, **kwargs)


def test_local_model_proposes_without_running_a_tool(request_plan):
    runtime = Runtime(*decisions('system.report', {'name': 'owner-report', 'suffix': '.json'}))
    result = provider(runtime).plan(request_plan)
    assert result.understood and result.provider_id == 'ollama-local'
    action = result.actions[0]
    assert action.risk is RiskLevel.R1
    assert action.target == str(request_plan.workspace / 'owner-report.json')
    assert action.tool_version == '1' and action.estimated_cost == 0
    assert not list(request_plan.workspace.iterdir())
    assert len(runtime.calls) == 3 and result.usage['planner_calls'] == 2
    assert json.loads(runtime.calls[-1][2]['prompt'].split('INPUT_JSON:\n')[1])['locale'] == 'ta'


def test_missing_installed_model_does_not_fallback_or_generate(request_plan):
    runtime = Runtime(installed=False)
    assert not provider(runtime).plan(request_plan).understood
    assert [(m, p) for m, p, _ in runtime.calls] == [('GET', '/api/tags')]


@pytest.mark.parametrize('reply', [
    'done', 'prefix {"action":"tool","tool":"system.stats"}',
    '```json\n{"action":"tool","tool":"system.stats"}\n```',
    '{"action":"tool","tool":"system.stats","tool":"system.report"}',
    '{"action":"tool","tool":"system.stats"} {"extra":1}', '[]',
    '{"value":NaN}', '{"action":"answer","answer":"I completed it"}',
    {'action': 'tool', 'tool': 'shell.exec'},
    {'action': 'tool', 'tool': 'system.stats', 'approved': True},
    {'action': 'skip', 'reason': 'missing target'},
])
def test_invalid_or_final_answer_is_never_task_success(request_plan, reply):
    runtime = Runtime(reply)
    result = provider(runtime).plan(request_plan)
    assert not result.understood and not result.actions
    assert len(runtime.calls) == 2


@pytest.mark.parametrize('reply', [
    {'action': 'tool', 'tool': 'system.report', 'arguments': {}},
    {'action': 'tool', 'tool': 'system.stats', 'arguments': {'surprise': True}},
    {'action': 'tool', 'tool': 'system.stats', 'arguments': {}, 'risk': 'R0'},
    {'action': 'answer', 'answer': 'success'},
    {'action': 'skip', 'reason': 'missing arguments'},
    {'action': 'tool', 'tool': 'system.stats', 'arguments': []},
])
def test_second_decision_cannot_change_tool_or_add_authority(request_plan, reply):
    runtime = Runtime({'action': 'tool', 'tool': 'system.stats'}, reply)
    result = provider(runtime).plan(request_plan)
    assert not result.understood and not result.actions


def test_file_escape_is_refused_before_it_becomes_a_proposal(request_plan):
    runtime = Runtime(*decisions('workspace.create_file', {'name': '../escape', 'content': 'x'}))
    assert not provider(runtime).plan(request_plan).understood
    assert not list(request_plan.workspace.iterdir())


def test_empty_action_budget_opens_no_connection(request_plan):
    runtime = Runtime()
    limits = request_plan.limits.model_copy(update={'max_actions': 0})
    assert not provider(runtime).plan(replace(request_plan, limits=limits)).understood
    assert runtime.calls == []


def test_stop_after_inventory_prevents_further_planning(request_plan):
    runtime = Runtime()
    assert not provider(runtime, stopped=lambda: bool(runtime.calls)).plan(request_plan).understood
    assert len(runtime.calls) == 1


def test_transport_failure_is_blocked_without_leaking_details(request_plan):
    def failed(*args, **kwargs):
        raise OSError('synthetic-secret')

    result = provider(failed).plan(request_plan)
    assert not result.understood and 'synthetic-secret' not in result.reason


def test_health_reports_inventory_separately_from_inference():
    runtime = Runtime()
    report = provider(runtime).health()
    assert report.healthy
    assert 'not verified' in report.detail
    assert len(runtime.calls) == 1


@pytest.mark.parametrize('model', ['', ' ', 'x' * 129, 'bad\nmodel'])
def test_model_selection_must_be_explicit(model):
    with pytest.raises(Refused):
        OllamaProvider(ToolRegistry(), model=model)


def test_reply_size_is_bounded():
    with pytest.raises(Refused):
        _object(' ' * 8001)


def test_expired_planning_budget_prevents_generation(request_plan, monkeypatch):
    from jarvis.providers import ollama

    times = iter([0.0, 0.0, 61.0])
    monkeypatch.setattr(ollama, 'monotonic', lambda: next(times))
    runtime = Runtime()
    result = provider(runtime).plan(request_plan)
    assert not result.understood and not result.actions
    assert len(runtime.calls) == 1
