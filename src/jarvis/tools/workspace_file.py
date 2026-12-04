"""R1 tool: create a fresh text file in the approved workspace.

Overwrite is impossible by construction: the destination must not exist, and the file is
opened with the exclusive-create flag.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ..core.paths import MAX_FILE_BYTES, safe_new_file
from ..tasks.models import RiskLevel
from ._files import create_verified_file
from .base import Tool, ToolContext, ToolOutcome, ToolSpec


class WorkspaceFileArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')

    name: str = Field(min_length=1, max_length=64)
    suffix: str = Field(default='.txt', min_length=2, max_length=11)
    #: Bounded in characters here; the byte ceiling is enforced separately in _files.py,
    #: because a multi-byte character makes the encoded payload larger than the char count.
    content: str = Field(default='', max_length=MAX_FILE_BYTES)


class WorkspaceFileTool(Tool):
    spec = ToolSpec(
        tool_id='workspace.create_file',
        version='1',
        title='Create a fresh text file in the approved workspace',
        risk=RiskLevel.R1,
        effects=('create_new_text_file',),
        args_model=WorkspaceFileArgs,
        idempotent=False,
        writes_file=True,
    )

    def run(self, args: BaseModel, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, WorkspaceFileArgs)
        ctx.check_deadline()
        path = safe_new_file(ctx.workspace, args.name, args.suffix)
        payload = args.content.encode('utf-8')
        output, evidence = create_verified_file(
            path=path,
            payload=payload,
            ctx=ctx,
            verifier='workspace.create_file/1',
            max_bytes=self.spec.max_output_bytes,
        )
        return ToolOutcome(
            output=output,
            evidence=[evidence],
            cost=0.0,
            uncertain=evidence.result != 'pass',
        )
