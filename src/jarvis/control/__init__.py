"""Universal Computer Control Engine (CTRL-01, Blueprint section 8A).

Broad application coverage is a product goal, not a compatibility guarantee. Every
application is classified supported / limited / blocked / not-tested, and an untested
application is never reported as working.
"""

from __future__ import annotations

from .commands import COMMAND_ALLOWLIST, MACHINE_SCOPE_APP_ID, CommandBroker
from .compatibility import browser_engine_matrix, capability_matrix, capability_report
from .downloads import (
    MAX_DOWNLOAD_BYTES,
    DownloadBroker,
    DownloadTransport,
    FixtureDownloadTransport,
)
from .exercises import CapabilityEvidence, ExerciseLedger, ExerciseRecord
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
    'COMMAND_ALLOWLIST',
    'CapabilityEvidence',
    'CapabilityStatus',
    'CommandBroker',
    'ControlAction',
    'ControlActionKind',
    'ControlCategory',
    'ControlLease',
    'ControlSession',
    'ControlSessionManager',
    'ControlTarget',
    'DownloadBroker',
    'DownloadTransport',
    'ExerciseLedger',
    'ExerciseRecord',
    'FixtureDownloadTransport',
    'Geometry',
    'GrantDecision',
    'MACHINE_SCOPE_APP_ID',
    'MAX_DOWNLOAD_BYTES',
    'Observation',
    'browser_engine_matrix',
    'build_inventory',
    'capability_matrix',
    'capability_report',
]
