"""Conservative performance profiles: Lite, Hybrid and Ultra.

A profile is a *budget*, not a promise. It bounds workers, concurrency, CPU share
and RAM so that a small machine is never asked to behave like a large one.

Automatic selection is conservative: a fact that could not be measured fails its
threshold and selects the smaller profile. The manual override may only lower the
tier, and the resulting budget is additionally clamped by what the machine was
actually measured to have, so an override can never push the runtime outside the
safe limits of the hardware.

No model is ever downloaded by this module.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from ..core.errors import Refused
from .probe import HardwareReport
from .sentinel import UNAVAILABLE, Unavailable, is_unavailable

GIB = 1024**3

#: Pressure threshold, in percent of used RAM, above which heavy work is paused.
PRESSURE_PERCENT = 85.0

#: Pressure threshold, in bytes of free RAM, below which heavy work is paused.
PRESSURE_FREE_BYTES = 1 * GIB


class PerformanceProfile(StrEnum):
    """The three runtime tiers."""

    LITE = 'lite'
    HYBRID = 'hybrid'
    ULTRA = 'ultra'


#: Ordered from the most conservative to the most capable.
PROFILE_ORDER: tuple[PerformanceProfile, ...] = (
    PerformanceProfile.LITE,
    PerformanceProfile.HYBRID,
    PerformanceProfile.ULTRA,
)


def _rank(profile: PerformanceProfile) -> int:
    return PROFILE_ORDER.index(profile)


class ProfileSettings(BaseModel):
    """The enforced resource budget of one profile.

    Every field is a hard ceiling. Nothing in the runtime may exceed them without
    an explicit owner decision recorded elsewhere.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    profile: PerformanceProfile
    max_workers: int
    max_concurrent_tasks: int
    background_concurrency: int
    cpu_budget_percent: int
    ram_budget_bytes: int
    gpu_allowed: bool
    local_models_allowed: bool
    heavy_work_allowed: bool
    reason: str
    source: str = 'detected'
    clamped_from: PerformanceProfile | None = None
    notes: tuple[str, ...] = ()

    def describe(self) -> dict[str, Any]:
        """The JSON shape reported to the HUD and the API."""
        data = self.model_dump(mode='json')
        data['notes'] = list(self.notes)
        return data


#: The static budget table. The RAM figure is the maximum; resolve_profile clamps
#: it further against the measured machine.
BASE_BUDGETS: dict[PerformanceProfile, dict[str, Any]] = {
    PerformanceProfile.LITE: {
        'max_workers': 1,
        'max_concurrent_tasks': 1,
        'background_concurrency': 0,
        'cpu_budget_percent': 50,
        'ram_budget_bytes': 2 * GIB,
        'gpu_allowed': False,
        'local_models_allowed': False,
        'heavy_work_allowed': False,
    },
    PerformanceProfile.HYBRID: {
        'max_workers': 2,
        'max_concurrent_tasks': 2,
        'background_concurrency': 1,
        'cpu_budget_percent': 70,
        'ram_budget_bytes': 8 * GIB,
        'gpu_allowed': True,
        'local_models_allowed': True,
        'heavy_work_allowed': True,
    },
    PerformanceProfile.ULTRA: {
        'max_workers': 4,
        'max_concurrent_tasks': 4,
        'background_concurrency': 2,
        'cpu_budget_percent': 85,
        'ram_budget_bytes': 16 * GIB,
        'gpu_allowed': True,
        'local_models_allowed': True,
        'heavy_work_allowed': True,
    },
}


def _unknown_reason(label: str) -> str:
    return f'{label} could not be measured'


def detect_profile(report: HardwareReport) -> tuple[PerformanceProfile, str]:
    """Choose the conservative automatic profile for the measured machine.

    Returns the profile and the reason. Every criterion that decided the outcome is
    named, and an unmeasurable fact is reported as unknown rather than assumed.
    """
    cores = report.cpu.physical_cores
    ram = report.memory.total_bytes
    disk_free = report.disk.free_bytes

    vram: int | Unavailable = UNAVAILABLE
    if report.gpu.status == 'detected':
        totals = [
            device.vram_total_bytes
            for device in report.gpu.devices
            if not is_unavailable(device.vram_total_bytes)
        ]
        if totals:
            vram = max(totals)

    ultra_missing: list[str] = []
    if is_unavailable(cores):
        ultra_missing.append(_unknown_reason('the physical core count'))
    elif int(cores) < 16:
        ultra_missing.append(f'physical cores {cores} < 16')
    if is_unavailable(ram):
        ultra_missing.append(_unknown_reason('the RAM size'))
    elif int(ram) < 64 * GIB:
        ultra_missing.append(f'RAM {int(ram) / GIB:.1f} GiB < 64 GiB')
    if is_unavailable(disk_free):
        ultra_missing.append(_unknown_reason('the free disk space'))
    elif int(disk_free) < 250 * GIB:
        ultra_missing.append(f'free disk {int(disk_free) / GIB:.1f} GiB < 250 GiB')
    if is_unavailable(vram):
        ultra_missing.append(_unknown_reason('the graphics memory'))
    elif int(vram) < 24 * GIB:
        ultra_missing.append(f'VRAM {int(vram) / GIB:.1f} GiB < 24 GiB')

    if not ultra_missing:
        return (
            PerformanceProfile.ULTRA,
            'the measured machine meets every Ultra threshold '
            f'({cores} physical cores, {int(ram) / GIB:.1f} GiB RAM, '
            f'{int(disk_free) / GIB:.1f} GiB free, {int(vram) / GIB:.1f} GiB VRAM)',
        )

    hybrid_missing: list[str] = []
    if is_unavailable(cores):
        hybrid_missing.append(_unknown_reason('the physical core count'))
    elif int(cores) < 8:
        hybrid_missing.append(f'physical cores {cores} < 8')
    if is_unavailable(ram):
        hybrid_missing.append(_unknown_reason('the RAM size'))
    elif int(ram) < 32 * GIB:
        hybrid_missing.append(f'RAM {int(ram) / GIB:.1f} GiB < 32 GiB')
    if is_unavailable(disk_free):
        hybrid_missing.append(_unknown_reason('the free disk space'))
    elif int(disk_free) < 100 * GIB:
        hybrid_missing.append(f'free disk {int(disk_free) / GIB:.1f} GiB < 100 GiB')

    if not hybrid_missing:
        return (
            PerformanceProfile.HYBRID,
            'the measured machine meets every Hybrid threshold '
            f'({cores} physical cores, {int(ram) / GIB:.1f} GiB RAM, '
            f'{int(disk_free) / GIB:.1f} GiB free)',
        )

    return (
        PerformanceProfile.LITE,
        'below the Hybrid threshold: ' + '; '.join(hybrid_missing),
    )


def resolve_profile(
    report: HardwareReport,
    *,
    override: str | None = None,
) -> ProfileSettings:
    """Resolve the effective budget for this machine.

    The automatic detection decides the ceiling. A manual override may only select
    a *smaller* tier; asking for more than the hardware supports is clamped back
    down and the clamp is reported. The final budget is additionally reduced to
    fit what the machine was actually measured to have.
    """
    detected, reason = detect_profile(report)
    effective = detected
    notes: list[str] = []
    source = 'detected'
    clamped_from: PerformanceProfile | None = None

    if override is not None:
        try:
            requested = PerformanceProfile(override)
        except ValueError as exc:
            raise Refused(
                'profile must be one of ' + ', '.join(p.value for p in PROFILE_ORDER) + f'; got {override!r}'
            ) from exc
        if _rank(requested) > _rank(detected):
            clamped_from = requested
            notes.append(
                f'the manual override to {requested.value} was clamped to {detected.value}: '
                'the measured machine does not meet the higher threshold'
            )
        else:
            effective = requested
            source = 'manual'
            notes.append(f'the owner selected the {requested.value} profile manually')

    budget = dict(BASE_BUDGETS[effective])
    settings_notes = list(notes)

    ram_total = report.memory.total_bytes
    if not is_unavailable(ram_total) and int(ram_total) > 0:
        half = int(ram_total) // 2
        if int(budget['ram_budget_bytes']) > half:
            budget['ram_budget_bytes'] = half
            settings_notes.append(
                f'the RAM budget was reduced to half of the measured {int(ram_total) / GIB:.1f} GiB'
            )

    cores = report.cpu.physical_cores
    if not is_unavailable(cores) and int(cores) > 0:
        worker_cap = max(1, int(cores) // 2)
        if int(budget['max_workers']) > worker_cap:
            budget['max_workers'] = worker_cap
            settings_notes.append(f'the worker count was reduced to {worker_cap} for {cores} physical cores')

    if budget['gpu_allowed'] and report.gpu.status != 'detected':
        budget['gpu_allowed'] = False
        settings_notes.append('graphics acceleration is off: no graphics device was detected')

    return ProfileSettings(
        profile=effective,
        reason=reason,
        source=source,
        clamped_from=clamped_from,
        notes=tuple(settings_notes),
        **budget,
    )


def under_pressure(report: HardwareReport) -> tuple[bool, str]:
    """True when the measured memory state says heavy work must pause."""
    used_percent = report.memory.used_percent
    available = report.memory.available_bytes
    if not is_unavailable(used_percent) and float(used_percent) >= PRESSURE_PERCENT:
        return True, f'RAM usage is {float(used_percent):.1f} percent, at or above {PRESSURE_PERCENT:.0f}'
    if not is_unavailable(available) and int(available) < PRESSURE_FREE_BYTES:
        return True, f'only {int(available) / GIB:.2f} GiB of RAM is available'
    return False, 'the measured memory state is within the normal operating range'


def apply_pressure(settings: ProfileSettings, report: HardwareReport) -> ProfileSettings:
    """Reduce the budget when the machine is under memory pressure."""
    pressured, detail = under_pressure(report)
    if not pressured:
        return settings
    return settings.model_copy(
        update={
            'background_concurrency': 0,
            'heavy_work_allowed': False,
            'notes': settings.notes + (f'heavy work is paused: {detail}',),
        }
    )


__all__ = [
    'BASE_BUDGETS',
    'GIB',
    'PRESSURE_FREE_BYTES',
    'PRESSURE_PERCENT',
    'PROFILE_ORDER',
    'PerformanceProfile',
    'ProfileSettings',
    'apply_pressure',
    'detect_profile',
    'resolve_profile',
    'under_pressure',
]
