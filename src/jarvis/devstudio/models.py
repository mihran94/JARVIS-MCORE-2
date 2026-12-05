"""Typed records for the developer studio (DEV-01)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..selfdev.models import SandboxResult
from ..selfdev.reviewer import ReviewResult
from ..tasks.models import Approval
from .evidence import DependencyDelta


class StudioStatus(StrEnum):
    """The honest outcome of one studio run."""

    PREPARED = 'prepared'
    AWAITING_REVIEW = 'awaiting_review'
    REJECTED = 'rejected'
    FAILED = 'failed'
    BLOCKED = 'blocked'


class StudioApproval(BaseModel):
    """The owner's approval for one studio task.

    The studio never runs without one. The approval names the exact task and the exact
    paths it covers, so it cannot be moved to another task, and it expires.
    """

    model_config = ConfigDict(extra='forbid')

    approval_id: str
    owner_id: str
    scope: str = 'devstudio'
    task_id: str
    approved_paths: list[str] = Field(default_factory=list)
    approved_at: float = 0.0
    expires_at: float = 0.0
    decision: str = 'approved'
    action_hash: str = ''

    @classmethod
    def from_approval(
        cls,
        approval: Approval,
        *,
        task_id: str,
        approved_paths: list[str],
        scope: str = 'devstudio',
    ) -> StudioApproval:
        """Build a studio approval from a consumed owner approval.

        The approval service stays the single source of truth. This only carries the
        facts the studio needs, and the hash binding travels with the record so the
        audit trail still shows which action the owner approved.
        """
        return cls(
            approval_id=approval.approval_id,
            owner_id=approval.owner_id,
            scope=scope,
            task_id=task_id,
            approved_paths=list(approved_paths),
            approved_at=approval.created_at,
            expires_at=approval.expires_at,
            decision=approval.decision,
            action_hash=approval.action_hash,
        )


class StudioTask(BaseModel):
    """One approved repository task."""

    model_config = ConfigDict(extra='forbid')

    task_id: str
    title: str = ''
    requirement_id: str = ''
    approved_paths: list[str] = Field(default_factory=list)
    test_command: str = 'python -m pytest -q'
    author_provider_id: str = 'mock'
    reviewer_provider_id: str = 'mock-reviewer'
    branch: str = ''
    timeout_seconds: float = 120.0
    max_changed_files: int = 5


class StudioRun(BaseModel):
    """The evidence of one studio run.

    The three effect flags are always False. The studio prepares a change; it never
    merges it, never pushes it and never activates it.
    """

    model_config = ConfigDict(extra='forbid')

    run_id: str
    task_id: str
    status: StudioStatus
    summary: str = ''
    branch: str = ''
    base_commit: str = ''
    workspace: str = ''
    changed_files: list[str] = Field(default_factory=list)
    diff: str = ''
    test_command: str = ''
    test_results: list[SandboxResult] = Field(default_factory=list)
    secret_scan: dict[str, Any] = Field(default_factory=dict)
    dependency_delta: DependencyDelta = Field(default_factory=DependencyDelta)
    rollback_plan: str = ''
    review: ReviewResult | None = None
    errors: list[str] = Field(default_factory=list)
    requires_owner_review: bool = True
    merged: bool = False
    pushed: bool = False
    activated: bool = False
    created_at: float = 0.0
