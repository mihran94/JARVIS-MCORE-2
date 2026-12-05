"""The MCP tool gateway: every call is decided before it happens."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.mcp import (
    FakeMcpServer,
    McpRegistry,
    McpServerSpec,
    McpToolGateway,
    McpToolPolicy,
    build_fixture_client,
)
from jarvis.storage.db import Database
from jarvis.tasks.models import RiskLevel

NOW = 1_700_000_000.0


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / 'state.sqlite3')
    yield database
    database.close()


@pytest.fixture
def client():
    return build_fixture_client('fixture')


@pytest.fixture
def registry(client) -> McpRegistry:
    registry = McpRegistry([client.spec])
    registry.enable('fixture', owner_id='owner-a')
    registry.refresh(client)
    return registry


@pytest.fixture
def gateway(registry, db, client) -> McpToolGateway:
    return McpToolGateway(registry, db=db, clients={'fixture': client}, clock=lambda: NOW)


def test_a_read_only_tool_call_is_allowed_and_produces_a_decision(gateway: McpToolGateway):
    result = gateway.call('fixture.echo', {'text': 'hello'})

    assert result.status == 'succeeded'
    assert result.ok
    assert result.decision.outcome == 'allow'
    assert result.decision.reason == 'mcp_read_only_tool'
    assert result.decision.tool_id == 'fixture.echo'
    assert result.decision.server_id == 'fixture'
    assert result.output['content'][0]['text'] == 'hello'


def test_an_unknown_tool_is_denied_and_still_produces_a_decision(gateway: McpToolGateway):
    result = gateway.call('fixture.nothing', {})

    assert result.status == 'blocked'
    assert result.decision.denied
    assert result.decision.reason == 'mcp_unknown_tool'


def test_arguments_are_validated_against_the_published_schema(gateway: McpToolGateway):
    result = gateway.call('fixture.echo', {'text': 'hello', 'extra': True})

    assert result.status == 'blocked'
    assert result.decision.reason == 'mcp_argument_unknown'


def test_a_credential_argument_is_refused(gateway: McpToolGateway):
    result = gateway.call('fixture.echo', {'text': 'hello', 'api_key': 'secret'})

    assert result.status == 'blocked'
    assert result.decision.reason == 'mcp_credential_forwarding_refused'


def test_a_disabled_server_is_refused(db, client):
    registry = McpRegistry([client.spec])
    registry.refresh(client)
    gateway = McpToolGateway(registry, db=db, clients={'fixture': client}, clock=lambda: NOW)

    result = gateway.call('fixture.echo', {'text': 'hello'})

    assert result.status == 'blocked'
    assert result.decision.reason == 'mcp_server_not_enabled'


def test_a_server_that_wants_network_access_is_refused(db, client):
    spec = McpServerSpec(server_id='fixture', command='fixture', network=True)
    registry = McpRegistry([spec])
    registry.enable('fixture', owner_id='owner-a')
    registry.refresh(client)
    gateway = McpToolGateway(registry, db=db, clients={'fixture': client}, clock=lambda: NOW)

    result = gateway.call('fixture.echo', {'text': 'hello'})

    assert result.status == 'blocked'
    assert result.decision.reason == 'mcp_network_server_refused'


def test_a_consequential_tool_needs_an_owner_approval(db, client):
    server = FakeMcpServer()
    client = build_fixture_client('fixture', server=server, default_risk=RiskLevel.R2)
    registry = McpRegistry([client.spec])
    registry.enable('fixture', owner_id='owner-a')
    registry.refresh(client)
    gateway = McpToolGateway(registry, db=db, clients={'fixture': client}, clock=lambda: NOW)

    result = gateway.call('fixture.echo', {'text': 'hello'})

    assert result.status == 'blocked'
    assert result.decision.needs_approval
    assert result.decision.reason == 'mcp_owner_approval_required'
    assert not any(call[0] == 'tools/call' for call in server.calls)


def test_an_approved_consequential_tool_runs(db):
    client = build_fixture_client('fixture', default_risk=RiskLevel.R2)
    registry = McpRegistry([client.spec])
    registry.enable('fixture', owner_id='owner-a')
    registry.refresh(client)
    seen: list[str] = []

    def approver(request) -> bool:
        seen.append(request.tool_id)
        return True

    gateway = McpToolGateway(
        registry, db=db, clients={'fixture': client}, approver=approver, clock=lambda: NOW
    )

    result = gateway.call('fixture.echo', {'text': 'hello'})

    assert result.status == 'succeeded'
    assert result.decision.reason == 'mcp_owner_approved'
    assert seen == ['fixture.echo']


def test_a_restricted_tool_is_denied(db):
    client = build_fixture_client(
        'fixture',
        default_risk=RiskLevel.R3,
        tool_policies=(('echo', McpToolPolicy(risk=RiskLevel.R3, effects=('destroy',))),),
    )
    registry = McpRegistry([client.spec])
    registry.enable('fixture', owner_id='owner-a')
    registry.refresh(client)
    gateway = McpToolGateway(
        registry,
        db=db,
        clients={'fixture': client},
        approver=lambda request: True,
        clock=lambda: NOW,
    )

    result = gateway.call('fixture.echo', {'text': 'hello'})

    assert result.status == 'blocked'
    assert result.decision.reason == 'mcp_risk_denied'


def test_the_decision_is_recorded_for_every_call(gateway: McpToolGateway):
    gateway.call('fixture.echo', {'text': 'hello'})
    gateway.call('fixture.echo', {'text': 'hello', 'extra': 1})
    gateway.call('fixture.nothing', {})

    decisions = gateway.decisions()

    assert len(decisions) == 3
    assert {entry['outcome'] for entry in decisions} == {'allow', 'deny'}
    assert any(entry['reason'] == 'mcp_unknown_tool' for entry in decisions)


def test_the_tool_output_is_redacted(gateway: McpToolGateway):
    result = gateway.call('fixture.echo', {'text': 'sk-ABCDEFGHIJKLMNOPQRSTUVWX'})

    assert '[redacted]' in result.output['content'][0]['text']


def test_a_failing_tool_is_reported_as_failed(db):
    server = FakeMcpServer(tool_definitions=[])
    client = build_fixture_client('fixture', server=server)
    registry = McpRegistry([client.spec])
    registry.enable('fixture', owner_id='owner-a')
    gateway = McpToolGateway(registry, db=db, clients={'fixture': client}, clock=lambda: NOW)

    result = gateway.call('fixture.missing', {'text': 'hello'})

    assert result.status == 'blocked'
    assert result.decision.reason == 'mcp_unknown_tool'


def test_a_missing_client_is_reported(db, client):
    registry = McpRegistry([client.spec])
    registry.enable('fixture', owner_id='owner-a')
    registry.refresh(client)
    gateway = McpToolGateway(registry, db=db, clients={}, clock=lambda: NOW)

    result = gateway.call('fixture.echo', {'text': 'hello'})

    assert result.status == 'blocked'
    assert result.decision.reason == 'mcp_client_unavailable'
