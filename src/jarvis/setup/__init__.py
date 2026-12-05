"""The guided setup: the ordered steps from a fresh install to a working system.

Every state is measured on the running installation, and every step names the exact
command that moves it forward.
"""

from __future__ import annotations

from .desktop import is_windows, probe
from .guide import BLOCKED, DONE, PENDING, UNKNOWN, SetupGuide, SetupStep

__all__ = [
    'BLOCKED',
    'DONE',
    'PENDING',
    'UNKNOWN',
    'SetupGuide',
    'SetupStep',
    'is_windows',
    'probe',
]
