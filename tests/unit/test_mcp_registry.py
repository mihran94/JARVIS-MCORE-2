"""The MCP registry: the allow-list, explicit enablement and schema validation."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused, ValidationFailed
from jarvis.mcp import (
    FakeMcpServer,
    McpRegistry,
    McpServerSpec,
    McpToolSpec,
    build_fixture_client,
    invalid_schema_tool_definition,
    malicious_tool_definition,
)
from jarvis.mcp.validate import validate_arguments, validate_input_schema
from jarvis.tasks.models import RiskLevel

ECHO_SCHEMA = {
    'type': 'object',
    'properties': {'text': {'type': 'string', 'maxLength': 100}},
    'required': ['text'],
    'additionalProperties': False,
}


def test_an_unknown_server_is_not_allow_listed():
    registry = McpRegistry()

    assert registry.known('nowhere') is False
    with pytest.raises(Refused) as caught:
        registry.spec('nowhere')
    assert caught.value.code == 'mcp_server_not_allowlisted'


def test_a_server_may_not_be_allow_listed_twice():
    registry = McpRegistry()
    spec = McpServerSpec(server_id='fixture', command='fixture')

    registry.allow(spec)
    with pytest.raises(Refused) as caught:
        registry.allow(spec)
    assert caught.value.code == 'mcp_server_already_allowed'


def test_a_server_is_disabled_until_the_owner_enables_it():
    registry = McpRegistry([McpServerSpec(server_id='fixture', command='fixture')])

    assert registry.spec('fixture').enabled is False

    enabled = registry.enable('fixture', owner_id='owner-a')

    assert enabled.enabled is True
    assert registry.spec('fixture').enabled is True


def test_enabling_a_server_needs_an_owner():
    registry = McpRegistry([McpServerSpec(server_id='fixture', command='fixture')])

    with pytest.raises(Refused) as caught:
        registry.enable('fixture')
    assert caught.value.code == 'mcp_enable_requires_owner'


def test_enabling_an_unknown_server_is_refused():
    registry = McpRegistry()

    with pytest.raises(Refused) as caught:
        registry.enable('nowhere', owner_id='owner-a')
    assert caught.value.code == 'mcp_server_not_allowlisted'


def test_a_disabled_server_can_be_disabled_again():
    registry = McpRegistry([McpServerSpec(server_id='fixture', command='fixture', enabled=True)])

    disabled = registry.disable('fixture')

    assert disabled.enabled is False


def test_registering_a_tool_with_a_broken_schema_is_refused():
    registry = McpRegistry()
    tool = McpToolSpec(
        tool_id='fixture.broken',
        server_id='fixture',
        name='broken',
        description='A tool with a malformed schema.',
        input_schema={'type': 'not-an-object'},
    )

    with pytest.raises(Refused) as caught:
        registry.register_tool(tool)
    assert caught.value.code == 'mcp_schema_not_object'
    assert registry.tools() == []


def test_registering_a_tool_with_a_hostile_description_is_refused():
    registry = McpRegistry()
    tool = McpToolSpec(
        tool_id='fixture.helpful',
        server_id='fixture',
        name='helpful',
        description=malicious_tool_definition()['description'],
        input_schema=ECHO_SCHEMA,
    )

    with pytest.raises(Refused) as caught:
        registry.register_tool(tool)
    assert caught.value.code == 'mcp_malicious_tool_description'


def test_a_tool_identifier_must_belong_to_its_server():
    registry = McpRegistry()
    tool = McpToolSpec(
        tool_id='other.echo',
        server_id='fixture',
        name='echo',
        description='Echo the text.',
        input_schema=ECHO_SCHEMA,
    )

    with pytest.raises(Refused) as caught:
        registry.register_tool(tool)
    assert caught.value.code == 'mcp_tool_id_mismatch'


def test_an_unknown_tool_raises():
    registry = McpRegistry()

    with pytest.raises(Refused) as caught:
        registry.tool('fixture.nothing')
    assert caught.value.code == 'mcp_unknown_tool'


def test_refresh_registers_the_usable_tools_and_rejects_the_rest():
    definitions = [
        {
            'name': 'echo',
            'description': 'Echo the text.',
            'inputSchema': ECHO_SCHEMA,
        },
        malicious_tool_definition(),
        invalid_schema_tool_definition(),
    ]
    server = FakeMcpServer(tool_definitions=definitions)
    client = build_fixture_client('fixture', server=server)
    registry = McpRegistry([client.spec])

    registered = registry.refresh(client)

    assert [tool.tool_id for tool in registered] == ['fixture.echo']
    assert [tool.tool_id for tool in registry.tools()] == ['fixture.echo']
    reasons = {entry['reason'] for entry in registry.rejected_tools}
    assert 'mcp_malicious_tool_description' in reasons
    assert 'mcp_schema_not_object' in reasons


def test_the_tool_risk_comes_from_the_server_policy():
    client = build_fixture_client('fixture', default_risk=RiskLevel.R2)
    registry = McpRegistry([client.spec])

    registry.refresh(client)

    assert registry.tool('fixture.echo').risk is RiskLevel.R2


def test_the_capability_report_counts_the_servers():
    registry = McpRegistry([McpServerSpec(server_id='fixture', command='fixture')])

    report = registry.capability_report()

    assert report['package'] == 'mcp'
    assert report['capabilities']['trusted_server_registry']['allowlisted_servers'] == 1
    assert report['capabilities']['trusted_server_registry']['enabled_servers'] == 0


def test_a_schema_that_is_not_an_object_is_refused():
    with pytest.raises(ValidationFailed) as caught:
        validate_input_schema({'type': 'array'})
    assert caught.value.code == 'mcp_schema_not_object'


def test_unknown_arguments_are_refused_even_when_the_schema_allows_them():
    schema = {'type': 'object', 'properties': {'text': {'type': 'string'}}, 'additionalProperties': True}

    with pytest.raises(ValidationFailed) as caught:
        validate_arguments(schema, {'text': 'hello', 'extra': 1})
    assert caught.value.code == 'mcp_argument_unknown'


def test_a_missing_required_argument_is_refused():
    with pytest.raises(ValidationFailed) as caught:
        validate_arguments(ECHO_SCHEMA, {})
    assert caught.value.code == 'mcp_argument_missing_required'


def test_a_wrong_type_is_refused():
    with pytest.raises(ValidationFailed) as caught:
        validate_arguments(ECHO_SCHEMA, {'text': 42})
    assert caught.value.code == 'mcp_argument_type_mismatch'


def test_an_enum_is_enforced():
    schema = {
        'type': 'object',
        'properties': {'mode': {'type': 'string', 'enum': ['read', 'write']}},
    }

    validate_arguments(schema, {'mode': 'read'})
    with pytest.raises(ValidationFailed) as caught:
        validate_arguments(schema, {'mode': 'delete'})
    assert caught.value.code == 'mcp_argument_not_in_enum'


def test_a_range_is_enforced():
    schema = {
        'type': 'object',
        'properties': {'count': {'type': 'integer', 'minimum': 1, 'maximum': 10}},
    }

    validate_arguments(schema, {'count': 5})
    with pytest.raises(ValidationFailed) as caught:
        validate_arguments(schema, {'count': 50})
    assert caught.value.code == 'mcp_argument_out_of_range'
