"""Bounded multi-agent orchestration: bounded spawning, leases and one gateway."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from jarvis.agents import (
    AgentOrchestrator,
    AgentRole,
    AgentSpec,
    AgentStore,
    LeaseManager,
    PermissionGateway,
    build_agent_stack,
    capability_report,
)
from jarvis.core.errors import NotFound, Refused
from jarvis.storage.db import Database
from jarvis.tasks.models import RiskLevel


@pytest.fixture
def stack(tmp_path: Path):
    """A gateway, a lease manager and an orchestrator over one temporary database."""
    db = Database(tmp_path / 'state.sqlite3')
    store = AgentStore(db)
    gateway = PermissionGateway(owner_id='local-owner')
    leases = LeaseManager(store)
    orchestrator = AgentOrchestrator(gateway=gateway, leases=leases, store=store, max_agents=3)
    return orchestrator, gateway, leases, store


def test_an_agent_is_read_only_by_default(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack

    spec = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read the workspace')

    assert spec.read_only is True
    assert spec.allowed_scopes == ()


def test_spawning_is_bounded(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack

    for _ in range(3):
        orchestrator.spawn(role=AgentRole.RESEARCHER, goal='work')

    with pytest.raises(Refused) as info:
        orchestrator.spawn(role=AgentRole.RESEARCHER, goal='one too many')

    assert info.value.code == 'agent_limit_reached'


def test_an_agent_may_not_spawn_another_agent(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack
    parent = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='work')

    with pytest.raises(Refused) as info:
        orchestrator.spawn(role=AgentRole.ANALYST, goal='nested', parent=parent.agent_id)

    assert info.value.code == 'nested_spawn_not_allowed'


def test_a_run_is_recorded(stack) -> None:
    orchestrator, _gateway, _leases, store = stack
    spec = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read')

    result = orchestrator.run(spec.agent_id, 'read', lambda ctx: {'summary': 'read two files', 'cost': 0.0})

    assert result['state'] == 'succeeded'
    assert result['summary'] == 'read two files'
    assert store.runs_for_agent(spec.agent_id)[0]['state'] == 'succeeded'


def test_an_unknown_agent_cannot_run(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack

    with pytest.raises(NotFound):
        orchestrator.run('agt_unknown', 'work', lambda ctx: {})


def test_the_step_budget_is_enforced(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack
    spec = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read', max_steps=2)

    def worker(ctx: Any) -> dict[str, Any]:
        for _ in range(5):
            ctx.step()
        return {'summary': 'never reached'}

    result = orchestrator.run(spec.agent_id, 'read', worker)

    assert result['state'] == 'refused'
    assert 'step_budget_exceeded' in result['summary']


def test_a_failing_agent_is_reported_as_failed(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack
    spec = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read')

    def worker(ctx: Any) -> dict[str, Any]:
        raise ValueError('the worker exploded')

    result = orchestrator.run(spec.agent_id, 'read', worker)

    assert result['state'] == 'failed'
    assert 'ValueError' in result['summary']


def test_a_side_effect_from_an_agent_needs_the_owner(stack) -> None:
    orchestrator, gateway, _leases, _store = stack
    spec = orchestrator.spawn(role=AgentRole.WRITER, goal='write', scopes=('workspace.create_file',))
    gateway.register_agent(
        AgentSpec(
            agent_id=spec.agent_id,
            role=AgentRole.WRITER,
            read_only=False,
            allowed_scopes=('workspace.create_file',),
        )
    )

    def worker(ctx: Any) -> dict[str, Any]:
        decision = ctx.request_side_effect(
            tool_id='workspace.create_file',
            action_hash='hash-of-the-action',
            risk=RiskLevel.R1,
        )
        return {'summary': decision.reason, 'cost': 0.0}

    result = orchestrator.run(spec.agent_id, 'write', worker)

    assert result['summary'] == 'approval_required'


def test_a_shared_resource_can_only_be_leased_once(stack) -> None:
    orchestrator, _gateway, leases, _store = stack
    first = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read')
    second = orchestrator.spawn(role=AgentRole.ANALYST, goal='read')

    leases.acquire('workspace', first.agent_id)

    with pytest.raises(Refused) as info:
        leases.acquire('workspace', second.agent_id)

    assert info.value.code == 'resource_busy'


def test_only_the_holder_may_release_a_lease(stack) -> None:
    orchestrator, _gateway, leases, _store = stack
    first = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read')
    second = orchestrator.spawn(role=AgentRole.ANALYST, goal='read')
    lease = leases.acquire('workspace', first.agent_id)

    with pytest.raises(Refused) as info:
        leases.release(lease.lease_id, second.agent_id)

    assert info.value.code == 'not_lease_holder'


def test_a_released_lease_can_be_taken_again(stack) -> None:
    orchestrator, _gateway, leases, _store = stack
    first = orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read')
    second = orchestrator.spawn(role=AgentRole.ANALYST, goal='read')
    lease = leases.acquire('workspace', first.agent_id)

    leases.release(lease.lease_id, first.agent_id)
    taken = leases.acquire('workspace', second.agent_id)

    assert taken.agent_id == second.agent_id
    assert leases.holder('workspace') == second.agent_id


def test_an_expired_lease_frees_the_resource(tmp_path: Path) -> None:
    clock = {'value': 1000.0}
    db = Database(tmp_path / 'lease.sqlite3')
    store = AgentStore(db)
    leases = LeaseManager(store, clock=lambda: clock['value'], ttl=10.0)
    leases.acquire('workspace', 'agt_one')

    clock['value'] = 1011.0
    taken = leases.acquire('workspace', 'agt_two')

    assert taken.agent_id == 'agt_two'
    db.close()


def test_the_comparison_reports_measured_numbers(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack

    comparison = orchestrator.compare(
        {'actions': 3, 'tool_calls': 4, 'cost': 0.0, 'agents': 1},
        {'actions': 5, 'tool_calls': 9, 'cost': 0.0, 'agents': 3},
    )

    assert comparison['single_planner']['tool_calls'] == 4
    assert comparison['multi_agent']['tool_calls'] == 9
    assert comparison['difference']['tool_calls'] == 5
    assert comparison['difference']['cost'] == 0.0


def test_the_module_level_capability_report_is_static_without_an_engine() -> None:
    report = capability_report()

    assert report['status'] == 'available'
    assert report['agents_registered'] == 0
    assert report['features']['agent_to_agent_approval'] == 'not_implemented'


def test_the_agent_stack_factory_assembles_the_engine(tmp_path: Path) -> None:
    db = Database(tmp_path / 'state.sqlite3')

    built = build_agent_stack(db, owner_id='local-owner')

    assert built.gateway.owner_id == 'local-owner'
    assert built.orchestrator.max_agents == 4
    assert built.store is not None
    assert built.leases is not None


def test_the_capability_report_states_the_limits(stack) -> None:
    orchestrator, _gateway, _leases, _store = stack
    orchestrator.spawn(role=AgentRole.RESEARCHER, goal='read')

    report = orchestrator.capability_report()

    assert report['max_agents'] == 3
    assert report['agents_registered'] == 1
    assert report['features']['agent_to_agent_approval'] == 'not_implemented'
    assert report['features']['unbounded_spawning'] == 'not_implemented'
