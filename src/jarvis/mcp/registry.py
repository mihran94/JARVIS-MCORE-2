"""The trusted MCP server and tool registry.

Nothing reaches an MCP server unless the owner put it on the allow-list. A server on
the allow-list is still disabled until the owner enables it, and its tools are only
registered after their schema has been validated. A tool description that tries to
instruct the assistant is refused at registration time.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from ..core.errors import Refused, ValidationFailed
from ..memory.poisoning import scan_content
from .client import McpClient
from .models import McpCapabilityStatus, McpServerSpec, McpToolSpec
from .validate import validate_input_schema


class McpRegistry:
    """Allow-listed servers and the tools they expose."""

    def __init__(self, servers: Iterable[McpServerSpec] = ()):
        self._servers: dict[str, McpServerSpec] = {}
        self._tools: dict[str, McpToolSpec] = {}
        self.rejected_tools: list[dict[str, str]] = []
        for spec in servers:
            self.allow(spec)

    # ------------------------------------------------------------------- servers
    def allow(self, spec: McpServerSpec) -> McpServerSpec:
        """Add a server to the allow-list. A server that is not listed can never run.

        An allow-listed server always starts disabled, even when the specification
        says otherwise: only the explicit owner action in enable can turn it on.
        """
        if spec.server_id in self._servers:
            raise Refused(
                f'MCP server is already allow-listed: {spec.server_id}', code='mcp_server_already_allowed'
            )
        stored = replace(spec, enabled=False)
        self._servers[spec.server_id] = stored
        return stored

    def known(self, server_id: object) -> bool:
        """True when the server is on the allow-list."""
        return isinstance(server_id, str) and server_id in self._servers

    def spec(self, server_id: str) -> McpServerSpec:
        """The allow-list entry of one server."""
        try:
            return self._servers[server_id]
        except KeyError:
            raise Refused(
                f'MCP server is not allow-listed: {server_id!r}', code='mcp_server_not_allowlisted'
            ) from None

    def enable(self, server_id: str, *, owner_id: str | None = None) -> McpServerSpec:
        """Enable an allow-listed server. Only the owner may do this."""
        if not owner_id:
            raise Refused(
                'Enabling an MCP server needs an owner identity', code='mcp_enable_requires_owner'
            )
        spec = self.spec(server_id)
        enabled = replace(spec, enabled=True)
        self._servers[server_id] = enabled
        return enabled

    def disable(self, server_id: str) -> McpServerSpec:
        """Disable a server. Disabled servers are never called."""
        spec = self.spec(server_id)
        disabled = replace(spec, enabled=False)
        self._servers[server_id] = disabled
        return disabled

    def servers(self) -> list[McpServerSpec]:
        """Every allow-listed server, sorted by identifier."""
        return [self._servers[key] for key in sorted(self._servers)]

    # --------------------------------------------------------------------- tools
    def register_tool(self, tool: McpToolSpec) -> McpToolSpec:
        """Register one advertised tool.

        Refuses a tool whose schema is malformed, whose identifier does not belong to
        its server, or whose description tries to instruct the assistant.
        """
        expected_prefix = f'{tool.server_id}.'
        if not tool.tool_id.startswith(expected_prefix):
            raise Refused(
                f'Tool identifier {tool.tool_id!r} does not belong to server {tool.server_id!r}',
                code='mcp_tool_id_mismatch',
            )
        if scan_content(tool.description):
            raise Refused(
                f'Tool {tool.tool_id!r} publishes an instruction-shaped description',
                code='mcp_malicious_tool_description',
            )
        try:
            validate_input_schema(tool.input_schema)
        except ValidationFailed as exc:
            raise Refused(
                f'Tool {tool.tool_id!r} published an invalid schema: {exc.message}',
                code=exc.code,
            ) from exc
        self._tools[tool.tool_id] = tool
        return tool

    def tool(self, tool_id: str) -> McpToolSpec:
        """One registered tool."""
        try:
            return self._tools[tool_id]
        except KeyError:
            raise Refused(f'Unknown MCP tool: {tool_id!r}', code='mcp_unknown_tool') from None

    def tools(self, *, server_id: str | None = None) -> list[McpToolSpec]:
        """Registered tools, optionally for one server."""
        values = [tool for tool in self._tools.values() if server_id is None or tool.server_id == server_id]
        return sorted(values, key=lambda tool: tool.tool_id)

    def refresh(self, client: McpClient) -> list[McpToolSpec]:
        """Read the tool list from a server and register the usable tools.

        A tool with a broken schema or a hostile description is rejected and recorded
        in rejected_tools; it is never registered.
        """
        spec = client.spec
        registered: list[McpToolSpec] = []
        for advertised in client.list_tools():
            name = advertised.get('name')
            description = advertised.get('description', '')
            schema = advertised.get('inputSchema') or advertised.get('input_schema') or {}
            if not isinstance(name, str) or not name:
                self.rejected_tools.append({'tool_id': spec.server_id, 'reason': 'mcp_tool_name_missing'})
                continue
            policy = spec.policy_for(name)
            candidate = McpToolSpec(
                tool_id=f'{spec.server_id}.{name}',
                server_id=spec.server_id,
                name=name,
                description=str(description),
                input_schema=schema if isinstance(schema, dict) else {},
                risk=policy.risk,
                effects=policy.effects,
                version=spec.version,
            )
            try:
                registered.append(self.register_tool(candidate))
            except Refused as exc:
                self.rejected_tools.append({'tool_id': candidate.tool_id, 'reason': exc.code})
        return registered

    # -------------------------------------------------------------------- report
    def capability_report(self) -> dict:
        """Honest status of the MCP subsystem."""
        servers = self.servers()
        enabled = [spec for spec in servers if spec.enabled]
        return {
            'package': 'mcp',
            'phase': 'phase4',
            'capabilities': {
                'trusted_server_registry': {
                    'status': McpCapabilityStatus.AVAILABLE.value,
                    'detail': 'Servers must be allow-listed and explicitly enabled by the owner.',
                    'allowlisted_servers': len(servers),
                    'enabled_servers': len(enabled),
                },
                'tool_schema_validation': {
                    'status': McpCapabilityStatus.AVAILABLE.value,
                    'detail': 'Published schemas are validated and unknown arguments are refused.',
                    'registered_tools': len(self._tools),
                    'rejected_tools': len(self.rejected_tools),
                },
                'policy_decision_per_call': {
                    'status': McpCapabilityStatus.AVAILABLE.value,
                    'detail': 'Every call produces a decision object, including refusals.',
                },
                'stdio_transport': {
                    'status': McpCapabilityStatus.AVAILABLE.value,
                    'detail': 'JSON-RPC over stdio with a fixed argv and a reduced environment.',
                },
            },
            'servers': [
                {
                    'server_id': spec.server_id,
                    'version': spec.version,
                    'enabled': spec.enabled,
                    'network': spec.network,
                    'scopes': list(spec.scopes),
                }
                for spec in servers
            ],
        }


__all__ = ['McpRegistry']
