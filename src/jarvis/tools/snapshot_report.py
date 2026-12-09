"""Create a file only from the same task's verified diagnostics observation."""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import Refused
from ..core.paths import safe_new_file
from ..tasks.models import RiskLevel
from ..tasks.specialists import SNAPSHOT_TOOL
from ._files import create_verified_file
from .base import Tool, ToolContext, ToolOutcome, ToolSpec


class SnapshotArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=64)
    observation_id: str = Field(min_length=1, max_length=80)
    workspace_observation_id: str = Field(min_length=1, max_length=80)


class SnapshotReportTool(Tool):
    spec = ToolSpec(
        tool_id=SNAPSHOT_TOOL,
        version='1',
        title='Save verified diagnostics from this task to a fresh JSON file',
        risk=RiskLevel.R1,
        effects=('read_verified_task_observation', 'create_new_json_file'),
        args_model=SnapshotArgs,
        writes_file=True,
    )

    def run(self, args: BaseModel, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, SnapshotArgs)
        if ctx.verified_observation is None:
            raise Refused('A verified same-task diagnostics observation is required', code='observation_missing')
        ctx.check_deadline()
        path = safe_new_file(ctx.workspace, args.name, '.json')
        payload = json.dumps(ctx.verified_observation, indent=2, sort_keys=True, allow_nan=False).encode() + b'\n'
        output, evidence = create_verified_file(
            path=path, payload=payload, ctx=ctx, verifier='system.snapshot_report/1', max_bytes=self.spec.max_output_bytes,
        )
        output['observation_id'] = args.observation_id
        output['workspace_observation_id'] = args.workspace_observation_id
        return ToolOutcome(output=output, evidence=[evidence], uncertain=evidence.result != 'pass')
