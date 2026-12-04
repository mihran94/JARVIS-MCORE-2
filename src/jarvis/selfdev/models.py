"""Typed records for DEV-SELF-01."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class GapStatus(StrEnum):
    IMPLEMENTED = 'implemented'
    PARTIAL = 'partial'
    UNVERIFIED = 'unverified'
    UNIMPLEMENTED = 'unimplemented'


class Budget(BaseModel):
    """Hard ceilings for one self-development run."""

    model_config = ConfigDict(extra='forbid')

    max_cost: float = 0.0
    max_tokens: int = 8000
    max_retries: int = 1
    max_runtime_seconds: float = 120.0
    max_changed_files: int = 5


class PromptBundle(BaseModel):
    """The exact prompt handed to a provider, plus its provenance."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    gap_id: str
    system: str
    user: str
    context_files: list[str] = Field(default_factory=list)
    test_command: str = ''
    allowed_paths: list[str] = Field(default_factory=list)
    budget: Budget = Field(default_factory=Budget)
    digest: str = ''


class ProviderCapability(BaseModel):
    model_config = ConfigDict(extra='forbid')

    provider_id: str
    configured: bool = False
    available: bool = False
    status: str = 'not_configured'
    detail: str = ''
    model: str | None = None
    transport: str = 'none'


class ProviderResponse(BaseModel):
    """A provider's reply. Treated as untrusted data from the moment it arrives."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    model: str | None = None
    text: str = ''
    request_id: str | None = None
    usage: dict[str, Any] = Field(default_factory=dict)
    cost: float = 0.0
    transport: str = 'none'
    error: str | None = None


class SandboxResult(BaseModel):
    model_config = ConfigDict(extra='forbid')

    command: str
    exit_code: int
    stdout: str = ''
    stderr: str = ''
    duration_seconds: float = 0.0
    timed_out: bool = False
    isolation: dict[str, Any] = Field(default_factory=dict)
    isolation_ok: bool = False


class ChangeBundle(BaseModel):
    """A prepared, verified change for owner review. Never activated by the engine."""

    model_config = ConfigDict(extra='forbid')

    bundle_id: str
    gap_id: str
    provider_id: str
    status: str = 'prepared'  # prepared | rejected | failed | blocked | no_change
    summary: str = ''
    workspace: str = ''
    branch: str = ''
    base_commit: str = ''
    changed_files: list[str] = Field(default_factory=list)
    diff: str = ''
    test_command: str = ''
    test_results: list[SandboxResult] = Field(default_factory=list)
    secret_scan: dict[str, Any] = Field(default_factory=dict)
    rollback_plan: str = ''
    prompts: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    requires_owner_review: bool = True
    activated: bool = False
    merged: bool = False
