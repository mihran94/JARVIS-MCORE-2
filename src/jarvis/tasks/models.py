"""Typed records and enums for the task lifecycle (blueprint section 6)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.hashing import digest


class TaskStatus(StrEnum):
    RECEIVED = 'RECEIVED'
    PLANNED = 'PLANNED'
    WAITING_APPROVAL = 'WAITING_APPROVAL'
    QUEUED = 'QUEUED'
    RUNNING = 'RUNNING'
    VERIFYING = 'VERIFYING'
    SUCCEEDED = 'SUCCEEDED'
    BLOCKED = 'BLOCKED'
    FAILED = 'FAILED'
    CANCELLED = 'CANCELLED'
    NEEDS_RECONCILIATION = 'NEEDS_RECONCILIATION'


class ActionStatus(StrEnum):
    PROPOSED = 'proposed'
    APPROVED = 'approved'
    DENIED = 'denied'
    RUNNING = 'running'
    SUCCEEDED = 'succeeded'
    FAILED = 'failed'
    UNCERTAIN = 'uncertain'
    CANCELLED = 'cancelled'


class RiskLevel(StrEnum):
    R0 = 'R0'  # read-only
    R1 = 'R1'  # bounded reversible
    R2 = 'R2'  # consequential
    R3 = 'R3'  # restricted, disabled by default


RISK_TITLES = {
    RiskLevel.R0: 'read-only',
    RiskLevel.R1: 'bounded reversible',
    RiskLevel.R2: 'consequential',
    RiskLevel.R3: 'restricted',
}


class Limits(BaseModel):
    """Per-task resource ceilings. Every one is enforced, not advisory."""

    model_config = ConfigDict(frozen=True, extra='forbid')

    max_actions: int = Field(default=8, ge=1, le=32)
    max_tool_calls: int = Field(default=16, ge=1, le=64)
    max_runtime_seconds: float = Field(default=120.0, gt=0, le=900)
    max_cost: float = Field(default=0.0, ge=0)
    max_output_bytes: int = Field(default=1_048_576, ge=1024, le=8_388_608)


class Task(BaseModel):
    model_config = ConfigDict(extra='forbid')

    task_id: str
    owner_id: str
    locale: str
    goal: str
    source: str
    status: TaskStatus
    plan_version: int = 0
    plan_hash: str | None = None
    provider_id: str | None = None
    limits: Limits = Field(default_factory=Limits)
    error_code: str | None = None
    error_detail: str | None = None
    created_at: float
    updated_at: float


class ActionProposal(BaseModel):
    """A proposed typed action. Untrusted until the policy gateway and broker accept it."""

    model_config = ConfigDict(extra='forbid')

    action_id: str
    task_id: str
    seq: int
    tool_id: str
    tool_version: str
    typed_args: dict[str, Any]
    risk: RiskLevel
    target: str | None = None
    effects: tuple[str, ...]
    estimated_cost: float = 0.0
    idempotency_key: str
    expires_at: float
    status: ActionStatus = ActionStatus.PROPOSED
    action_hash: str = ''

    def hash_material(self) -> dict[str, Any]:
        """Exact normalised fields an approval is bound to. Excludes mutable state."""
        return {
            'action_id': self.action_id,
            'tool_id': self.tool_id,
            'tool_version': self.tool_version,
            'typed_args': self.typed_args,
            'risk': self.risk.value,
            'target': self.target,
            'effects': list(self.effects),
            'estimated_cost': self.estimated_cost,
            'idempotency_key': self.idempotency_key,
            'expires_at': self.expires_at,
        }

    def compute_hash(self) -> str:
        return digest(self.hash_material())


class Approval(BaseModel):
    model_config = ConfigDict(extra='forbid')

    approval_id: str
    action_id: str
    owner_id: str
    action_hash: str
    scope: str
    nonce: str
    decision: str
    created_at: float
    expires_at: float
    consumed_at: float | None = None


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(extra='forbid')

    evidence_id: str
    action_id: str | None = None
    kind: str
    source: str
    observed_at: float
    ref: str | None = None
    checksum: str | None = None
    verifier: str
    result: str  # 'pass' | 'fail'
    detail: str | None = None


class ExecutionResult(BaseModel):
    model_config = ConfigDict(extra='forbid')

    action_id: str
    status: str
    started_at: float
    finished_at: float | None = None
    output: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    cost: float = 0.0
    provider_id: str | None = None
    error_code: str | None = None
    retryable: bool = False
