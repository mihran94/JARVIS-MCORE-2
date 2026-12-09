"""Read-only workspace probe; it does not enumerate filenames or test writes."""

from __future__ import annotations

import shutil
import stat

from pydantic import BaseModel, ConfigDict

from ..core.errors import ToolFailed
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT
from ..tasks.models import RiskLevel
from ..verification.verifier import observation
from .base import Tool, ToolContext, ToolOutcome, ToolSpec


class WorkspaceHealthArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')


class WorkspaceHealthTool(Tool):
    spec = ToolSpec(
        tool_id='workspace.health', version='1', title='Read metadata and capacity of the approved workspace',
        risk=RiskLevel.R0, effects=('read_workspace_directory_metadata',), args_model=WorkspaceHealthArgs,
        idempotent=True,
    )

    def run(self, args: BaseModel, ctx: ToolContext) -> ToolOutcome:
        ctx.check_deadline()
        try:
            info = ctx.workspace.lstat()
            if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                raise ToolFailed('Workspace is not a normal directory')
            capacity = shutil.disk_usage(ctx.workspace)
        except OSError as exc:
            raise ToolFailed('Workspace metadata is unavailable') from exc
        return ToolOutcome(
            output={'workspace_health': {'directory_observed': True, 'free_bytes': capacity.free,
                                         'total_bytes': capacity.total}},
            evidence=[observation(action_id=ctx.action_id, kind='observation', source='local_workspace',
                                  verifier='workspace.health/1', result='pass',
                                  detail='Regular directory and volume capacity observed; no write attempted.')],
        )
