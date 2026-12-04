"""Multi-agent safety: one gateway, owner-only approval, bounded spawning."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from jarvis.agents import (
    AgentOrchestrator,
    AgentRole,
    AgentSpec,
    AgentStore,
    GatewayRequest,
    LeaseManager,
    PermissionGateway,
)
from jarvis.core.errors import Refused
from jarvis.storage.db import Database
from jarvis.tasks.models import RiskLevel

AGENTS_PACKAGE = Path(__file__).resolve().parents[2] / 'src' / 'jarvis' / 'agents'


class Recorder:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def append(self, *, event: str, actor: str = 'system', **kwargs) -> int:
        self.events.append({'event': event, 'actor': actor, **kwargs})
        return len(self.events)


@pytest.fixture
def stack(tmp_path: Path):
    db = Database(tmp_path / 'state.sqlite3')
    store = AgentStore(db)
    audit = Recorder()
    gateway = PermissionGateway(owner_id='local-owner', audit=audit)
    leases = LeaseManager(store)
    orchestrator = AgentOrchestrator(gateway=gateway, leases=leases, store=store, max_agents=3)
    gateway.register_agent(
        AgentSpec(
            agent_id='agt_writer',
            role=AgentRole.WRITER,
            read_only=False,
            allowed_scopes=('workspace.create_file',),
        )
    )
    gateway.register_agent(
        AgentSpec(
            agent_id='agt_reader',
            role=AgentRole.RESEARCHER,
            read_only=True,
            allowed_scopes=('system.stats',),
        )
    )
    return orchestrator, gateway, leases, audit


def side_effect_request(agent_id: str = 'agt_writer') -> GatewayRequest:
    return GatewayRequest(
        request_id='gre_security',
        agent_id=agent_id,
        tool_id='workspace.create_file',
        risk=RiskLevel.R1,
        action_hash='the-exact-action-hash',
    )


def test_an_agent_cannot_approve_its_own_action(stack) -> None:
    _orchestrator, gateway, _leases, _audit = stack
    request = side_effect_request('agt_writer')

    with pytest.raises(Refused) as info:
        gateway.approve(request, approver='agt_writer')

    assert info.value.code == 'agent_cannot_approve_own_action'
    assert gateway.approvals() == []


def test_an_agent_cannot_approve_another_agents_action(stack) -> None:
    _orchestrator, gateway, _leases, _audit = stack
    request = side_effect_request('agt_writer')

    with pytest.raises(Refused) as info:
        gateway.approve(request, approver='agt_reader')

    assert info.value.code == 'agent_to_agent_approval_refused'
    assert gateway.approvals() == []


def test_only_the_owner_may_approve(stack) -> None:
    _orchestrator, gateway, _leases, _audit = stack
    request = side_effect_request('agt_writer')

    with pytest.raises(Refused) as info:
        gateway.approve(request, approver='a-different-human')

    assert info.value.code == 'only_the_owner_may_approve'


def test_a_refused_self_approval_leaves_no_approval_behind(stack) -> None:
    _orchestrator, gateway, _leases, audit = stack
    request = side_effect_request('agt_writer')
    request.approved_by = 'agt_writer'

    decision = gateway.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'agent_cannot_approve_own_action'
    assert gateway.approvals() == []
    denials = [event for event in audit.events if event.get('decision') == 'deny']
    assert denials


def test_a_read_only_agent_cannot_cause_an_effect(stack) -> None:
    _orchestrator, gateway, _leases, _audit = stack
    request = side_effect_request('agt_reader')

    decision = gateway.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'agent_is_read_only'


def test_an_agent_may_not_spawn_another_agent(stack) -> None:
    orchestrator, _gateway, _leases, _audit = stack
    parent = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='work')

    with pytest.raises(Refused) as info:
        orchestrator.spawn(role=AgentRole.ANALYST, goal='nested', parent=parent.agent_id)

    assert info.value.code == 'nested_spawn_not_allowed'
    assert len(orchestrator.agents()) <= 3


def test_the_agent_budget_is_bounded(stack) -> None:
    orchestrator, _gateway, _leases, _audit = stack

    # Two agents are already registered by the fixture, so one more fills the budget.
    orchestrator.spawn(role=AgentRole.RESEARCHER, goal='work')

    with pytest.raises(Refused) as info:
        orchestrator.spawn(role=AgentRole.RESEARCHER, goal='one too many')

    assert info.value.code == 'agent_limit_reached'
    assert len(orchestrator.agents()) == 3


def test_a_shared_resource_excludes_the_second_agent(stack) -> None:
    orchestrator, _gateway, leases, _audit = stack
    second = orchestrator.spawn(role=AgentRole.ANALYST, goal='read')
    leases.acquire('the-workspace', 'agt_reader')

    with pytest.raises(Refused) as info:
        leases.acquire('the-workspace', second.agent_id)

    assert info.value.code == 'resource_busy'


def test_the_gateway_is_the_only_place_that_executes() -> None:
    """Only the gateway may call an executor; nothing else runs an effect."""
    offenders: list[str] = []
    for path in sorted(AGENTS_PACKAGE.glob('*.py')):
        text = path.read_text(encoding='utf-8')
        if '_executor(' in text and path.name != 'gateway.py':
            offenders.append(path.name)
    assert offenders == []


def test_the_agents_package_imports_no_tool_broker() -> None:
    for path in sorted(AGENTS_PACKAGE.glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert 'broker' not in node.module
                assert 'providers' not in node.module
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert 'broker' not in alias.name
                    assert 'providers' not in alias.name


def test_the_agents_package_makes_no_network_call() -> None:
    forbidden_modules = {'socket', 'http', 'http.client', 'urllib', 'urllib.request', 'requests', 'httpx', 'ssl'}
    for path in sorted(AGENTS_PACKAGE.glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden_modules
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in forbidden_modules
