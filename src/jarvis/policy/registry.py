"""Explicit, pinned tool registry.

Only tools registered here can be planned or executed. There is no dynamic plugin
loading, no import-by-name and no model-supplied tool identifier.
"""

from __future__ import annotations

from ..core.errors import Refused
from ..tools.base import Tool, ToolSpec


class ToolRegistry:
    def __init__(self) -> None:
        self._entries: dict[str, tuple[ToolSpec, Tool]] = {}

    def register(self, tool: Tool) -> None:
        spec = tool.spec
        if spec.tool_id in self._entries:
            raise Refused(f'Duplicate tool registration: {spec.tool_id}')
        self._entries[spec.tool_id] = (spec, tool)

    def known(self, tool_id: object) -> bool:
        return isinstance(tool_id, str) and tool_id in self._entries

    def get(self, tool_id: str) -> tuple[ToolSpec, Tool]:
        try:
            return self._entries[tool_id]
        except KeyError:
            raise Refused(f'Unregistered tool: {tool_id!r}') from None

    def specs(self) -> list[ToolSpec]:
        return [spec for spec, _ in self._entries.values()]

    def describe(self) -> list[dict[str, object]]:
        return [
            {
                'tool_id': spec.tool_id,
                'version': spec.version,
                'title': spec.title,
                'risk': spec.risk.value,
                'effects': list(spec.effects),
                'writes_file': spec.writes_file,
                'idempotent': spec.idempotent,
                'max_output_bytes': spec.max_output_bytes,
            }
            for spec in self.specs()
        ]
