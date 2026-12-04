"""Row-to-model mapping so every layer reads the database the same way."""

from __future__ import annotations

import json
from typing import Any

from ..tasks.models import (
    ActionProposal,
    ActionStatus,
    Approval,
    EvidenceRecord,
    ExecutionResult,
    Limits,
    RiskLevel,
    Task,
    TaskStatus,
)


def _load(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def row_to_task(row: Any) -> Task:
    return Task(
        task_id=row['task_id'],
        owner_id=row['owner_id'],
        locale=row['locale'],
        goal=row['goal'],
        source=row['source'],
        status=TaskStatus(row['status']),
        plan_version=row['plan_version'],
        plan_hash=row['plan_hash'],
        provider_id=row['provider_id'],
        limits=Limits.model_validate(_load(row['limits'], {})),
        error_code=row['error_code'],
        error_detail=row['error_detail'],
        created_at=row['created_at'],
        updated_at=row['updated_at'],
    )


def row_to_proposal(row: Any) -> ActionProposal:
    return ActionProposal(
        action_id=row['action_id'],
        task_id=row['task_id'],
        seq=row['seq'],
        tool_id=row['tool_id'],
        tool_version=row['tool_version'],
        typed_args=_load(row['typed_args'], {}),
        risk=RiskLevel(row['risk']),
        target=row['target'],
        effects=tuple(_load(row['effects'], [])),
        estimated_cost=row['estimated_cost'],
        idempotency_key=row['idempotency_key'],
        expires_at=row['expires_at'],
        status=ActionStatus(row['status']),
        action_hash=row['action_hash'],
    )


def row_to_approval(row: Any) -> Approval:
    return Approval(
        approval_id=row['approval_id'],
        action_id=row['action_id'],
        owner_id=row['owner_id'],
        action_hash=row['action_hash'],
        scope=row['scope'],
        nonce=row['nonce'],
        decision=row['decision'],
        created_at=row['created_at'],
        expires_at=row['expires_at'],
        consumed_at=row['consumed_at'],
    )


def row_to_evidence(row: Any) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=row['evidence_id'],
        action_id=row['action_id'],
        kind=row['kind'],
        source=row['source'],
        observed_at=row['observed_at'],
        ref=row['ref'],
        checksum=row['checksum'],
        verifier=row['verifier'],
        result=row['result'],
        detail=row['detail'],
    )


def row_to_result(row: Any) -> ExecutionResult:
    return ExecutionResult(
        action_id=row['action_id'],
        status=row['status'],
        started_at=row['started_at'],
        finished_at=row['finished_at'],
        output=_load(row['output'], {}),
        evidence_ids=_load(row['evidence_ids'], []),
        cost=row['cost'],
        provider_id=row['provider_id'],
        error_code=row['error_code'],
        retryable=bool(row['retryable']),
    )


def dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)
