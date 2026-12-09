"""The pinned tool set.

Adding a tool here is a deliberate act: it becomes reachable by the planner and by the
broker. Nothing else can introduce a tool at runtime.

The control tools (CTRL-01) are registered only when a control runtime is supplied, so a
deployment without the control engine has no control capability at all.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..policy.registry import ToolRegistry
from .snapshot_report import SnapshotReportTool
from .system_report import SystemReportTool
from .system_stats import SystemStatsTool
from .workspace_file import WorkspaceFileTool
from .workspace_health import WorkspaceHealthTool

if TYPE_CHECKING:
    from ..control.runtime import ControlRuntime


def build_registry(runtime: ControlRuntime | None = None) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(SystemStatsTool())
    registry.register(SystemReportTool())
    registry.register(SnapshotReportTool())
    registry.register(WorkspaceFileTool())
    registry.register(WorkspaceHealthTool())
    if runtime is not None:
        from ..control.tools import build_control_tools

        for tool in build_control_tools(runtime):
            registry.register(tool)
    return registry
