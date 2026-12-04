"""Agent requests reach the typed tool broker, and no owner approval is ever bypassed.

The gateway's approval authorises an agent's *intent*. It is deliberately **not** a
substitute for the owner's exact, single-use approval of the broker action, because the
broker's action hash covers fields that do not exist until the action is created. These
tests prove that a consequential agent action therefore stops at `proposed`, and that the
effect only happens after the owner approves the exact action through the normal path.
"""

from __future__ import annotations

import pytest

from jarvis.agents.models import AgentSpec, GatewayRequest
from jarvis.core.errors import Refused
from jarvis.tasks.models import RiskLevel


@pytest.fixture
def writer_agent(app):
    spec = AgentSpec(
        agent_id='agt_writer',
        role='writer',
        read_only=False,
        allowed_scopes=('system.stats', 'workspace.create_file'),
        max_steps=4,
    )
    app.agents.gateway.register_agent(spec)
    return spec


def _request(app, *, tool_id: str, risk: RiskLevel, typed_args: dict, target: str | None = None) -> GatewayRequest:
    return GatewayRequest(
        request_id='req_1',
        agent_id='agt_writer',
        tool_id=tool_id,
        risk=risk,
        action_hash='agent-side-hash',
        summary='agent request',
        target=target,
        typed_args=typed_args,
    )


def _approve_and_submit(app, request: GatewayRequest):
    approval = app.agents.gateway.approve(request, approver='local-owner')
    request.approval_id = approval.approval_id
    return app.agents.gateway.submit(request)


def test_a_consequential_agent_action_does_not_execute_without_the_owner(app, writer_agent) -> None:
    target = str(app.workspace / 'agent-note.txt')
    request = _request(
        app,
        tool_id='workspace.create_file',
        risk=RiskLevel.R1,
        typed_args={'name': 'agent-note', 'suffix': '.txt', 'content': 'from an agent'},
        target=target,
    )

    decision = _approve_and_submit(app, request)

    assert decision.allowed is True
    assert decision.executed is False, 'the effect must not run without the broker approval'
    assert decision.result['reason'] == 'awaiting_owner_approval'
    assert not (app.workspace / 'agent-note.txt').exists()

    task = app.orchestrator.get_task(decision.result['task_id'])
    assert task['task']['source'] == 'agent'
    assert task['actions'][0]['status'] == 'proposed'
    assert app.repos.get_result(task['actions'][0]['action_id']) is None


def test_the_effect_happens_only_after_the_owner_approves_the_exact_action(app, writer_agent) -> None:
    target = str(app.workspace / 'agent-note.txt')
    request = _request(
        app,
        tool_id='workspace.create_file',
        risk=RiskLevel.R1,
        typed_args={'name': 'agent-note', 'suffix': '.txt', 'content': 'from an agent'},
        target=target,
    )
    decision = _approve_and_submit(app, request)
    task_id = decision.result['task_id']
    action = app.orchestrator.get_task(task_id)['actions'][0]

    approved = app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    assert approved['task']['status'] == 'QUEUED'

    result = app.orchestrator.run(task_id)

    assert result['task']['status'] == 'SUCCEEDED'
    assert (app.workspace / 'agent-note.txt').read_text(encoding='utf-8') == 'from an agent'


def test_a_wrong_action_hash_cannot_approve_the_agent_action(app, writer_agent) -> None:
    target = str(app.workspace / 'agent-note.txt')
    request = _request(
        app,
        tool_id='workspace.create_file',
        risk=RiskLevel.R1,
        typed_args={'name': 'agent-note', 'suffix': '.txt', 'content': 'x'},
        target=target,
    )
    decision = _approve_and_submit(app, request)
    action = app.orchestrator.get_task(decision.result['task_id'])['actions'][0]

    with pytest.raises(Refused):
        app.orchestrator.approve_action(action['action_id'], 'not-the-real-hash')

    assert not (app.workspace / 'agent-note.txt').exists()


def test_a_read_only_agent_request_goes_through_the_broker(app, writer_agent) -> None:
    request = _request(app, tool_id='system.stats', risk=RiskLevel.R0, typed_args={})
    decision = app.agents.gateway.submit(request)

    assert decision.allowed is True
    assert decision.reason == 'read_only_within_scope'
    assert decision.executed is True
    assert decision.result['status'] == 'SUCCEEDED'


def test_a_read_outside_the_agent_scope_is_refused_and_never_dispatched(app, writer_agent) -> None:
    request = _request(app, tool_id='system.report', risk=RiskLevel.R0, typed_args={})
    decision = app.agents.gateway.submit(request)

    assert decision.allowed is False
    assert decision.reason == 'scope_not_granted'
    assert decision.executed is False


def test_an_unregistered_tool_never_becomes_an_action(app, writer_agent) -> None:
    request = _request(app, tool_id='does.not.exist', risk=RiskLevel.R1, typed_args={})
    decision = _approve_and_submit(app, request)

    assert decision.executed is False
    assert decision.result['reason'] == 'unregistered_tool'


def test_an_agent_cannot_approve_its_own_action(app, writer_agent) -> None:
    target = str(app.workspace / 'agent-note.txt')
    request = _request(
        app,
        tool_id='workspace.create_file',
        risk=RiskLevel.R1,
        typed_args={'name': 'agent-note', 'suffix': '.txt', 'content': 'x'},
        target=target,
    )
    with pytest.raises(Refused):
        app.agents.gateway.approve(request, approver='agt_writer')

    decision = app.agents.gateway.submit(request)
    assert decision.allowed is False
    assert decision.executed is False


def test_the_audit_records_the_agent_and_the_refusal_to_execute(app, writer_agent) -> None:
    target = str(app.workspace / 'agent-note.txt')
    request = _request(
        app,
        tool_id='workspace.create_file',
        risk=RiskLevel.R1,
        typed_args={'name': 'agent-note', 'suffix': '.txt', 'content': 'x'},
        target=target,
    )
    _approve_and_submit(app, request)

    events = [event['event'] for event in app.audit.recent(500)]
    assert 'agent_action_awaiting_owner_approval' in events
    assert app.audit.verify_chain()['intact'] is True


def test_invalid_typed_arguments_are_refused_before_any_action_exists(app, writer_agent) -> None:
    request = _request(
        app,
        tool_id='workspace.create_file',
        risk=RiskLevel.R1,
        typed_args={'name': '../escape', 'suffix': '.txt', 'content': 'x'},
        target=str(app.workspace / 'escape.txt'),
    )
    decision = _approve_and_submit(app, request)

    assert decision.executed is False
    assert not (app.workspace / 'escape.txt').exists()
    assert not (app.workspace.parent / 'escape.txt').exists()
