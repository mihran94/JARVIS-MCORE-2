"""The pinned Phase 1 tool set.

Adding a tool here is a deliberate act: it becomes reachable by the planner and by the
broker. Nothing else can introduce a tool at runtime.
"""

from __future__ import annotations

from ..policy.registry import ToolRegistry
from .system_report import SystemReportTool
from .system_stats import SystemStatsTool
from .workspace_file import WorkspaceFileTool


def build_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(SystemStatsTool())
    registry.register(SystemReportTool())
    registry.register(WorkspaceFileTool())
    return registry
