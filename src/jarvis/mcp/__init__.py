"""Trusted MCP host (MCP-01, blueprint section 8).

Only an allow-listed server may be called, and only after the owner has enabled it.
Every call produces a decision object first, tool schemas are validated, credential
arguments are refused and no token is ever forwarded to a server.
"""

from __future__ import annotations

from .client import InProcessTransport, McpClient, McpTransport, StdioMcpClient
from .fixtures import (
    FakeMcpServer,
    build_fixture_client,
    invalid_schema_tool_definition,
    malicious_tool_definition,
)
from .gateway import McpToolGateway, ToolGateway
from .models import (
    McpCallRequest,
    McpCallResult,
    McpCapabilityStatus,
    McpDecision,
    McpOutcome,
    McpServerSpec,
    McpToolPolicy,
    McpToolSpec,
)
from .registry import McpRegistry
from .validate import is_credential_argument, validate_arguments, validate_input_schema


def capability_report() -> dict:
    """Honest status of the MCP capability without a registry."""
    return {
        'package': 'mcp',
        'phase': 'phase4',
        'capabilities': {
            'trusted_server_registry': {'status': McpCapabilityStatus.AVAILABLE.value},
            'tool_schema_validation': {'status': McpCapabilityStatus.AVAILABLE.value},
            'policy_decision_per_call': {'status': McpCapabilityStatus.AVAILABLE.value},
            'stdio_transport': {'status': McpCapabilityStatus.AVAILABLE.value},
        },
    }


__all__ = [
    'FakeMcpServer',
    'InProcessTransport',
    'McpCallRequest',
    'McpCallResult',
    'McpCapabilityStatus',
    'McpClient',
    'McpDecision',
    'McpOutcome',
    'McpRegistry',
    'McpServerSpec',
    'McpToolPolicy',
    'McpToolSpec',
    'McpToolGateway',
    'McpTransport',
    'StdioMcpClient',
    'ToolGateway',
    'build_fixture_client',
    'capability_report',
    'invalid_schema_tool_definition',
    'malicious_tool_definition',
    'is_credential_argument',
    'validate_arguments',
    'validate_input_schema',
]
