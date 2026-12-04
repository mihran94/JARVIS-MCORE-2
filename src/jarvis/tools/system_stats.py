"""R0 read-only tool: actual local CPU, RAM, disk and GPU statistics."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..diagnostics.system_stats import collect
from ..tasks.models import RiskLevel
from ..verification.verifier import observation
from .base import Tool, ToolContext, ToolOutcome, ToolSpec


class SystemStatsArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')


class SystemStatsTool(Tool):
    spec = ToolSpec(
        tool_id='system.stats',
        version='1',
        title='Read local CPU, RAM, disk and GPU statistics',
        risk=RiskLevel.R0,
        effects=('read_local_system_stats',),
        args_model=SystemStatsArgs,
        idempotent=True,
        writes_file=False,
    )

    def run(self, args: BaseModel, ctx: ToolContext) -> ToolOutcome:
        ctx.check_deadline()
        stats = collect(root=ctx.workspace)
        evidence = observation(
            action_id=ctx.action_id,
            kind='observation',
            source='local_machine',
            verifier='system.stats/1',
            result='pass',
            detail=(
                f"profile={stats['profile']} logical_cpus={stats['logical_cpus']} "
                f"cpu_percent={stats['cpu_percent']} ram_total={stats['ram_total_bytes']}"
            ),
        )
        return ToolOutcome(output={'stats': stats}, evidence=[evidence], cost=0.0)
