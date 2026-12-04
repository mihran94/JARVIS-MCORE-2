"""Universal Computer Control Engine (CTRL-01, Blueprint section 8A).

Broad application coverage is a product goal, not a compatibility guarantee. Every
application is classified supported / limited / blocked / not-tested, and an untested
application is never reported as working.
"""

from __future__ import annotations

from .inventory import AppInfo, CapabilityStatus, build_inventory
from .models import (
    ActionOutcome,
    ControlAction,
    ControlActionKind,
    ControlCategory,
    ControlSession,
    ControlTarget,
    Geometry,
    Observation,
)
from .session import ControlLease, ControlSessionManager, GrantDecision

__all__ = [
    'ActionOutcome',
    'AppInfo',
    'CapabilityStatus',
    'ControlAction',
    'ControlActionKind',
    'ControlCategory',
    'ControlLease',
    'ControlSession',
    'ControlSessionManager',
    'ControlTarget',
    'Geometry',
    'GrantDecision',
    'Observation',
    'build_inventory',
]
