"""R1 tool: create a fresh JSON system report in the approved workspace."""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field

from ..core.paths import safe_new_file
from ..diagnostics.system_stats import collect
from ..tasks.models import RiskLevel
from ._files import create_verified_file
from .base import Tool, ToolContext, ToolOutcome, ToolSpec


class SystemReportArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')

    name: str = Field(min_length=1, max_length=64)
    suffix: str = Field(default='.json', min_length=2, max_length=11)


class SystemReportTool(Tool):
    spec = ToolSpec(
        tool_id='system.report',
        version='1',
        title='Create a fresh JSON system report in the approved workspace',
        risk=RiskLevel.R1,
        effects=('read_local_system_stats', 'create_new_json_file'),
        args_model=SystemReportArgs,
        idempotent=False,
        writes_file=True,
    )

    def run(self, args: BaseModel, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, SystemReportArgs)
        ctx.check_deadline()
        path = safe_new_file(ctx.workspace, args.name, args.suffix)
        payload = json.dumps(collect(root=ctx.workspace), indent=2, sort_keys=True).encode('utf-8') + b'\n'
        output, evidence = create_verified_file(
            path=path,
            payload=payload,
            ctx=ctx,
            verifier='system.report/1',
            max_bytes=self.spec.max_output_bytes,
        )
        return ToolOutcome(
            output=output,
            evidence=[evidence],
            cost=0.0,
            uncertain=evidence.result != 'pass',
        )
