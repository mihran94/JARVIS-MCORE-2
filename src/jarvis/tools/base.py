"""Tool contract shared by every adapter.

A tool declares its identity, version, risk, declared effects and argument schema.
The broker refuses anything that is not registered here, so an unregistered or
unpinned tool can never reach execution (OWASP ASI04).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ..core.clock import monotonic
from ..core.errors import DeadlineExceeded, Refused
from ..core.paths import MAX_FILE_BYTES
from ..tasks.models import EvidenceRecord, RiskLevel


@dataclass(frozen=True)
class ToolSpec:
    tool_id: str
    version: str
    title: str
    risk: RiskLevel
    effects: tuple[str, ...]
    args_model: type[BaseModel]
    idempotent: bool = False
    writes_file: bool = False
    max_output_bytes: int = MAX_FILE_BYTES


@dataclass
class ToolContext:
    """Execution-time context handed to a tool. No OS permissions are implied."""

    action_id: str
    task_id: str
    workspace: Path
    data_root: Path
    deadline_monotonic: float
    #: The exact destination the owner approved. A tool must refuse to write anywhere else.
    approved_target: str | None = None
    #: The action's idempotency key. A tool that reaches an external destination
    #: sends this key with the request, so the destination can refuse a repeat.
    #: It is the same key a receipt is looked up by, so an effect that lands and
    #: then loses its response can still be reconciled afterwards.
    idempotency_key: str = ''
    verified_observation: dict[str, Any] | None = None
    revoked: Callable[[], bool] | None = None

    def check_deadline(self) -> None:
        if self.revoked is not None and self.revoked():
            raise Refused('Emergency Stop revoked this action', code='emergency_stop')
        if monotonic() > self.deadline_monotonic:
            raise DeadlineExceeded('Tool deadline exceeded')


@dataclass
class ToolOutcome:
    output: dict[str, Any] = field(default_factory=dict)
    evidence: list[EvidenceRecord] = field(default_factory=list)
    cost: float = 0.0
    #: Set when an effect was already applied but could not be verified.
    uncertain: bool = False


class Tool(ABC):
    spec: ToolSpec

    @abstractmethod
    def run(self, args: BaseModel, ctx: ToolContext) -> ToolOutcome:
        """Execute the action. Must not perform any effect outside its declared scope."""
