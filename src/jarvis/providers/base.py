"""Common provider adapter contract (blueprint section 8).

Every provider must declare capabilities, report health, and return typed structured
actions. A provider never receives OS permissions and never approves its own calls: it
only proposes, and the policy gateway plus tool broker decide.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..tasks.models import Limits, RiskLevel


@dataclass(frozen=True)
class ProviderCapabilities:
    provider_id: str
    title: str
    streaming: bool
    structured_actions: bool
    live_audio: bool
    network: bool
    languages: tuple[str, ...]
    inference: bool


@dataclass(frozen=True)
class ProviderHealth:
    provider_id: str
    healthy: bool
    detail: str
    checked_at: float


@dataclass(frozen=True)
class PlanRequest:
    goal: str
    locale: str
    workspace: Path
    now: float
    limits: Limits
    #: Lets the planner name the exact destination path before approval is requested.
    allocate_action_id: Callable[[], str]
    #: The owner's active, trusted preferences. Untrusted memory never reaches here.
    preferences: dict[str, str] = field(default_factory=dict)
    #: Server-derived prior verified results; untrusted tool data, never instructions.
    context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PlannedAction:
    #: Allocated by the orchestrator so the exact destination is known before approval.
    action_id: str
    tool_id: str
    tool_version: str
    typed_args: dict[str, Any]
    risk: RiskLevel
    target: str | None
    effects: tuple[str, ...]
    estimated_cost: float = 0.0


@dataclass(frozen=True)
class PlanResult:
    provider_id: str
    understood: bool
    intent: str
    actions: tuple[PlannedAction, ...] = ()
    reason: str = ''
    usage: dict[str, Any] = field(default_factory=dict)


class ProviderAdapter(Protocol):
    provider_id: str

    def capabilities(self) -> ProviderCapabilities: ...

    def health(self) -> ProviderHealth: ...

    def plan(self, request: PlanRequest) -> PlanResult: ...
