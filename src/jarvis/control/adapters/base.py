"""Desktop control adapters.

An adapter knows how to observe a target and perform one typed action on it. It holds
no policy: the policy engine and the tool broker decide whether an action may run at
all. An adapter that cannot verify a target refuses rather than guessing.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ...control.inventory import AppInfo, CapabilityStatus
from ..models import ActionOutcome, ControlAction, ControlTarget, Observation


@runtime_checkable
class DesktopAdapter(Protocol):
    """The contract every control backend implements."""

    adapter_id: str

    def capability_status(self) -> CapabilityStatus:
        """What this adapter can actually do on this machine, right now."""
        ...

    def list_apps(self) -> list[AppInfo]:
        """Applications this adapter can see."""
        ...

    def list_targets(self) -> list[ControlTarget]:
        """Observable targets (windows or tabs) with their current geometry and focus."""
        ...

    def observe(self, target: ControlTarget) -> Observation:
        """Take a fresh look at a target. Never raises for an unavailable target."""
        ...

    def perform(self, action: ControlAction, observation: Observation) -> ActionOutcome:
        """Apply one typed action to the observed target."""
        ...

    def release_all(self) -> None:
        """Release every pressed key and mouse button. Must be safe to call twice."""
        ...

    def owner_intervened(self) -> bool:
        """True when the owner moved the mouse or changed focus during our control."""
        ...


class UnsupportedTarget(Exception):
    """The adapter cannot act on this target. Reported, never bypassed."""


def describe_adapter(adapter: DesktopAdapter) -> dict[str, Any]:
    status = adapter.capability_status()
    return {
        'adapter_id': adapter.adapter_id,
        'available': status.available,
        'detail': status.detail,
        'features': status.features,
    }
