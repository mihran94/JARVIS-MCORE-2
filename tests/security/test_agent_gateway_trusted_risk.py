"""Use the live App gateway and harmless local fixtures to verify dispatch guards."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import pytest

from jarvis.agents import AgentSpec, GatewayRequest, PermissionGateway
from jarvis.api.auth import CSRF_HEADER
from jarvis.core.errors import Refused
from jarvis.tasks.models import RiskLevel


def register(gateway, *, read_only=False, tools=('workspace.create_file',)):
    spec = AgentSpec(agent_id='fixture-writer', role='writer', read_only=read_only, allowed_scopes=tools)
    gateway.register_agent(spec)
    return spec.agent_id


def file_request(agent_id, *, risk=RiskLevel.R0, target=None):
    return GatewayRequest(
        request_id='fixture-intent',
        agent_id=agent_id,
        tool_id='workspace.create_file',
        risk=risk,
        action_hash='fixture-review-id',
        target=target,
        typed_args={'name': 'gateway-note', 'content': 'Owner reviewed note'},
    )


def review(gateway, request):
    approval = gateway.approve(request, approver='local-owner')
    return request.model_copy(update={'approval_id': approval.approval_id})


def test_gateway_uses_pinned_risk_for_a_read_only_agent(app):
    gateway = app.agents.gateway
    request = file_request(register(gateway, read_only=True))

    decision = gateway.submit(request)

    assert decision.risk is RiskLevel.R1
    assert decision.reason == 'agent_is_read_only'
    assert not decision.executed
    assert not app.repos.list_tasks()


def test_owner_intent_approval_never_expands_agent_tool_scope(app):
    gateway = app.agents.gateway
    request = review(gateway, file_request(register(gateway, tools=('system.stats',))))

    decision = gateway.submit(request)

    assert not decision.allowed
    assert decision.reason == 'scope_not_granted'
    assert gateway.approvals()[0].consumed_at is None
    assert not app.repos.list_tasks()


def test_destination_must_match_the_pinned_tools_typed_arguments(app):
    gateway = app.agents.gateway
    request = file_request(register(gateway), target=str(app.workspace / 'different-note.txt'))

    decision = gateway.submit(review(gateway, request))

    assert not decision.allowed
    assert decision.reason == 'tool_target_mismatch'
    assert not app.repos.list_tasks()


def test_approval_is_bound_to_the_reviewed_arguments_not_only_the_caller_hash(app):
    gateway = app.agents.gateway
    original = review(gateway, file_request(register(gateway)))
    changed = original.model_copy(deep=True)
    changed.typed_args['content'] = 'Different note, not reviewed'

    decision = gateway.submit(changed)

    assert not decision.allowed
    assert decision.reason == 'approval_hash_mismatch'
    assert gateway.approvals()[0].consumed_at is None
    assert not app.repos.list_tasks()
    assert gateway.submit(original).result['reason'] == 'awaiting_owner_approval'


def test_agent_still_needs_exact_broker_approval_through_the_hud_api(app, api_client):
    gateway = app.agents.gateway
    requested = file_request(register(gateway))
    assert gateway.submit(requested).reason == 'approval_required'
    decision = gateway.submit(review(gateway, requested))
    assert not decision.executed
    assert decision.result['reason'] == 'awaiting_owner_approval'
    task = app.orchestrator.get_task(decision.result['task_id'])
    action = task['actions'][0]
    target = app.workspace / 'gateway-note.txt'
    assert action['target'] == str(target)
    assert tuple(action['effects']) == ('create_new_text_file',)
    assert not target.exists()

    client, csrf = api_client
    headers = {CSRF_HEADER: csrf}
    approve = client.post(
        f"/api/actions/{action['action_id']}/approve", headers=headers, json={'action_hash': action['action_hash']},
    )
    assert approve.status_code == 200
    run = client.post(f"/api/tasks/{task['task']['task_id']}/run", headers=headers)
    assert run.status_code == 200
    assert run.json()['task']['status'] == 'SUCCEEDED'
    assert target.read_text(encoding='utf-8') == requested.typed_args['content']


def test_hud_emergency_stop_blocks_gateway_before_any_task_is_queued(app, api_client):
    gateway = app.agents.gateway
    request = review(gateway, file_request(register(gateway)))
    client, csrf = api_client
    assert client.post('/api/emergency-stop', headers={CSRF_HEADER: csrf}).status_code == 200

    decision = gateway.submit(request)

    assert decision.reason == 'emergency_stopped'
    assert not decision.executed
    assert not app.repos.list_tasks()
    with pytest.raises(Refused, match='Emergency Stop'):
        gateway.approve(request, approver='local-owner')


def test_stop_then_resume_does_not_restore_an_unconsumed_gateway_approval(app, api_client):
    gateway = app.agents.gateway
    before_stop = review(gateway, file_request(register(gateway)))
    client, csrf = api_client
    headers = {CSRF_HEADER: csrf}
    assert client.post('/api/emergency-stop', headers=headers).status_code == 200
    assert client.post('/api/emergency-resume', headers=headers).status_code == 200

    denied = gateway.submit(before_stop)

    assert denied.reason == 'approval_revoked_by_stop'
    assert not denied.executed
    assert not app.repos.list_tasks()
    now_reviewed = review(gateway, before_stop)
    assert gateway.submit(now_reviewed).result['reason'] == 'awaiting_owner_approval'


def test_shared_agent_approval_can_reach_an_executor_at_most_once(app):
    dispatched = []
    lock = Lock()

    def executor(request):
        with lock:
            dispatched.append(request)
        return {'executed': False, 'reason': 'fixture_only'}

    gateway = PermissionGateway(registry=app.registry, workspace=app.workspace, executor=executor)
    request = review(gateway, file_request(register(gateway)))
    start = Barrier(2, timeout=5)

    def submit():
        start.wait()
        return gateway.submit(request)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        decisions = [future.result(timeout=5) for future in futures]

    assert len(dispatched) == 1
    assert {decision.reason for decision in decisions} == {'approval_already_used', 'owner_approved'}
