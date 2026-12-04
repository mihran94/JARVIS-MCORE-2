"""Automatic hardware detection and conservative runtime profiles (F6-01).

Read-only measurement of CPU, RAM, disk, graphics, audio and network interfaces.
Every fact that cannot be measured is reported as UNAVAILABLE, never as zero.

Three profiles are supported: Lite, Hybrid and Ultra. The automatic selection is
conservative and a manual override may only lower the tier. Nothing in this package
downloads a model or claims a GPU that was not detected.
"""

from __future__ import annotations

from .manager import HardwareManager, build_hardware_manager, capability_report
from .probe import (
    AudioInfo,
    CpuInfo,
    DiskInfo,
    GpuDevice,
    GpuInfo,
    HardwareReport,
    MemoryInfo,
    NetworkInfo,
    probe_hardware,
)
from .profiles import (
    BASE_BUDGETS,
    PROFILE_ORDER,
    PerformanceProfile,
    ProfileSettings,
    apply_pressure,
    detect_profile,
    resolve_profile,
    under_pressure,
)
from .sentinel import UNAVAILABLE, Unavailable, is_unavailable

__all__ = [
    'AudioInfo',
    'BASE_BUDGETS',
    'CpuInfo',
    'DiskInfo',
    'GpuDevice',
    'GpuInfo',
    'HardwareManager',
    'HardwareReport',
    'MemoryInfo',
    'NetworkInfo',
    'PROFILE_ORDER',
    'PerformanceProfile',
    'ProfileSettings',
    'UNAVAILABLE',
    'Unavailable',
    'apply_pressure',
    'build_hardware_manager',
    'capability_report',
    'detect_profile',
    'is_unavailable',
    'probe_hardware',
    'resolve_profile',
    'under_pressure',
]
