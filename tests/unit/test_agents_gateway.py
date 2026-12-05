"""The central permission gateway: only the owner may approve, never an agent."""

from __future__ import annotations

from typing import Any

import pytest

from jarvis.agents import AgentRole, AgentSpec, GatewayRequest, PermissionGateway
from jarvis.core.errors import Refused
from jarvis.tasks.models import RiskLevel


class Recorder:
    """A fake audit sink that records the decisions."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def append(self, *, event: str, actor: str = 'system', **kwargs: Any) -> int:
        self.events.append({'event': event, 'actor': actor, **kwargs})
        return len(self.events)


def make_request(**overrides: Any) -> GatewayRequest:
    base: dict[str, Any] = {
        'request_id': 'gre_test',
        'agent_id': 'agt_reader',
        'tool_id': 'system.stats',
        'risk': RiskLevel.R0,
        'action_hash': 'hash-1',
        'summary': 'read the statistics',
    }
    base.update(overrides)
    return GatewayRequest(**base)


@pytest.fixture
def gateway() -> PermissionGateway:
    gw = PermissionGateway(owner_id='local-owner', audit=Recorder())
    gw.register_agent(
        AgentSpec(
            agent_id='agt_reader',
            role=AgentRole.RESEARCHER,
            read_only=True,
            allowed_scopes=('system.stats',),
        )
    )
    gw.register_agent(
        AgentSpec(
            agent_id='agt_writer',
            role=AgentRole.WRITER,
            read_only=False,
            allowed_scopes=('system.stats',),
        )
    )
    return gw


def test_an_unregistered_agent_is_refused(gateway: PermissionGateway) -> None:
    decision = gateway.submit(make_request(agent_id='agt_unknown'))

    assert decision.allowed is False
    assert decision.reason == 'unknown_agent'


def test_a_read_within_the_scope_is_allowed(gateway: PermissionGateway) -> None:
    decision = gateway.submit(make_request())

    assert decision.allowed is True
    assert decision.reason == 'read_only_within_scope'


def test_a_read_outside_the_scope_is_refused(gateway: PermissionGateway) -> None:
    decision = gateway.submit(make_request(tool_id='workspace.create_file'))

    assert decision.allowed is False
    assert decision.reason == 'scope_not_granted'


def test_a_read_only_agent_may_not_cause_an_effect(gateway: PermissionGateway) -> None:
    decision = gateway.submit(make_request(risk=RiskLevel.R1))

    assert decision.allowed is False
    assert decision.reason == 'agent_is_read_only'


def test_a_side_effect_without_an_approval_is_refused(gateway: PermissionGateway) -> None:
    decision = gateway.submit(make_request(agent_id='agt_writer', risk=RiskLevel.R1))

    assert decision.allowed is False
    assert decision.reason == 'approval_required'


def test_the_owner_approval_allows_exactly_one_effect(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)
    approval = gateway.approve(request, approver='local-owner')
    request.approval_id = approval.approval_id

    decision = gateway.submit(request)

    assert decision.allowed is True
    assert decision.reason == 'owner_approved'


def test_an_approval_cannot_be_used_twice(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)
    approval = gateway.approve(request, approver='local-owner')
    request.approval_id = approval.approval_id
    gateway.submit(request)

    decision = gateway.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'approval_already_used'


def test_an_approval_for_another_action_is_refused(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)
    approval = gateway.approve(request, approver='local-owner')
    request.approval_id = approval.approval_id
    request.action_hash = 'a-different-action'

    decision = gateway.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'approval_hash_mismatch'


def test_an_expired_approval_is_refused(gateway: PermissionGateway) -> None:
    clock = {'value': 1000.0}
    gw = PermissionGateway(owner_id='local-owner', approval_ttl=10.0, clock=lambda: clock['value'])
    gw.register_agent(AgentSpec(agent_id='agt_writer', role=AgentRole.WRITER, read_only=False))
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)
    approval = gw.approve(request, approver='local-owner')
    request.approval_id = approval.approval_id

    clock['value'] = 1011.0
    decision = gw.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'approval_expired'


def test_an_agent_may_not_approve_its_own_action(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)

    with pytest.raises(Refused) as info:
        gateway.approve(request, approver='agt_writer')

    assert info.value.code == 'agent_cannot_approve_own_action'


def test_one_agent_may_not_approve_another_agents_action(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)

    with pytest.raises(Refused) as info:
        gateway.approve(request, approver='agt_reader')

    assert info.value.code == 'agent_to_agent_approval_refused'


def test_only_the_owner_may_approve(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)

    with pytest.raises(Refused) as info:
        gateway.approve(request, approver='someone-else')

    assert info.value.code == 'only_the_owner_may_approve'


def test_a_request_that_names_its_own_approver_is_refused(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1, approved_by='agt_writer')

    decision = gateway.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'agent_cannot_approve_own_action'


def test_a_request_naming_another_agent_as_approver_is_refused(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1, approved_by='agt_reader')

    decision = gateway.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'agent_to_agent_approval_refused'


def test_the_side_effect_budget_is_bounded() -> None:
    gw = PermissionGateway(owner_id='local-owner', max_side_effects=1)
    gw.register_agent(AgentSpec(agent_id='agt_writer', role=AgentRole.WRITER, read_only=False))
    first = make_request(agent_id='agt_writer', risk=RiskLevel.R1, request_id='gre_1')
    gw.approve(first, approver='local-owner')
    first.approval_id = gw.approvals()[-1].approval_id
    gw.submit(first)

    second = make_request(agent_id='agt_writer', risk=RiskLevel.R1, request_id='gre_2')
    approval = gw.approve(second, approver='local-owner')
    second.approval_id = approval.approval_id
    decision = gw.submit(second)

    assert decision.allowed is False
    assert decision.reason == 'side_effect_budget_exceeded'


def test_every_decision_is_audited(gateway: PermissionGateway) -> None:
    gateway.submit(make_request())
    gateway.submit(make_request(agent_id='agt_unknown'))

    recorder = gateway.audit
    assert recorder is not None
    events = recorder.events  # type: ignore[union-attr]
    decisions = [event for event in events if event['event'] == 'agent_gateway_decision']
    assert len(decisions) == 2
    assert decisions[0]['decision'] == 'allow'
    assert decisions[1]['decision'] == 'deny'


def test_the_gateway_recovers_after_a_refused_request(gateway: PermissionGateway) -> None:
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)
    first = gateway.submit(request)
    assert first.allowed is False

    approval = gateway.approve(request, approver='local-owner')
    request.approval_id = approval.approval_id
    second = gateway.submit(request)

    assert second.allowed is True
    assert second.reason == 'owner_approved'


def test_an_approved_effect_is_delegated_to_the_executor(gateway: PermissionGateway) -> None:
    executed: list[GatewayRequest] = []

    def executor(request: GatewayRequest) -> dict[str, Any]:
        executed.append(request)
        return {'status': 'succeeded'}

    gateway._executor = executor  # noqa: SLF001 - the executor is injected in production too
    request = make_request(agent_id='agt_writer', risk=RiskLevel.R1)
    approval = gateway.approve(request, approver='local-owner')
    request.approval_id = approval.approval_id

    decision = gateway.submit(request)

    assert decision.executed is True
    assert decision.result == {'status': 'succeeded'}
    assert len(executed) == 1
