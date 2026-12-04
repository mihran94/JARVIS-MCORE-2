"""The hardware manager: one measurement, one profile, one bounded worker pool.

The manager owns the read-only probe, the resolved profile budget and the bounded
concurrency counter. It never writes to the machine, never downloads a model and
never claims a capability that was not measured.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .probe import AudioInfo, HardwareReport, NetworkInfo, probe_hardware
from .profiles import ProfileSettings, apply_pressure, detect_profile, resolve_profile
from .sentinel import Unavailable, is_unavailable


class HardwareManager:
    """Measured hardware facts plus the enforced resource budget."""

    def __init__(
        self,
        root: Path | str,
        *,
        collector: Callable[..., dict[str, Any]] | None = None,
        audio_probe: Callable[[], AudioInfo] | None = None,
        network_probe: Callable[[], NetworkInfo] | None = None,
        override: str | None = None,
    ) -> None:
        self.root = Path(root)
        self.collector = collector
        self.audio_probe = audio_probe
        self.network_probe = network_probe
        self.override = override
        self._report: HardwareReport | None = None
        self._settings: ProfileSettings | None = None
        self._lock = threading.Lock()
        self._active_workers = 0

    # ------------------------------------------------------------------ measurement
    def probe(self, *, refresh: bool = False) -> HardwareReport:
        """Return the measurement, taking it once and caching it."""
        with self._lock:
            if self._report is None or refresh:
                self._report = probe_hardware(
                    self.root,
                    collector=self.collector,
                    audio_probe=self.audio_probe,
                    network_probe=self.network_probe,
                )
            return self._report

    def settings(self, *, refresh: bool = False) -> ProfileSettings:
        """The effective budget for this machine."""
        report = self.probe(refresh=refresh)
        with self._lock:
            if self._settings is None or refresh:
                self._settings = apply_pressure(resolve_profile(report, override=self.override), report)
            return self._settings

    def profile(self, *, refresh: bool = False) -> tuple[str, str]:
        """The detected profile and the reason it was chosen."""
        profile, reason = detect_profile(self.probe(refresh=refresh))
        return profile.value, reason

    # ------------------------------------------------------------------ concurrency
    def try_acquire_worker(self) -> bool:
        """Take one worker slot. False when the profile budget is exhausted."""
        settings = self.settings()
        with self._lock:
            if self._active_workers >= settings.max_workers:
                return False
            self._active_workers += 1
            return True

    def release_worker(self) -> None:
        """Give one worker slot back."""
        with self._lock:
            if self._active_workers > 0:
                self._active_workers -= 1

    @property
    def active_workers(self) -> int:
        return self._active_workers

    # ------------------------------------------------------------------- reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status for the HUD and the API."""
        report = self.probe()
        settings = self.settings()
        unknown: list[str] = []
        if is_unavailable(report.cpu.physical_cores):
            unknown.append('physical core count')
        if is_unavailable(report.memory.total_bytes):
            unknown.append('installed RAM')
        if report.gpu.status != 'detected':
            unknown.append('graphics device')
        if report.audio.status != 'detected':
            unknown.append('audio devices')

        return {
            'phase': 6,
            'capabilities': {
                'hardware_detection': 'available',
                'profile_auto_selection': 'available',
                'profile_manual_override': 'available',
                'gpu_acceleration': 'available' if settings.gpu_allowed else 'unavailable',
                'audio_devices': 'available' if report.audio.status == 'detected' else 'not_probed',
                'network_health': report.network.status,
                'local_models': 'available' if settings.local_models_allowed else 'unavailable',
            },
            'measurement': report.model_dump(mode='json'),
            'profile': settings.describe(),
            'active_workers': self._active_workers,
            'unknown_facts': unknown,
            'notes': [
                'The measurement is read-only: no file, process or setting was changed.',
                'Unmeasurable facts are reported as unavailable, never as zero.',
                'No model is ever downloaded by the hardware layer.',
            ],
        }


def build_hardware_manager(
    root: Path | str,
    *,
    override: str | None = None,
    collector: Callable[..., dict[str, Any]] | None = None,
    audio_probe: Callable[[], AudioInfo] | None = None,
    network_probe: Callable[[], NetworkInfo] | None = None,
) -> HardwareManager:
    """Factory for the integrator: one read-only measurement and one resolved budget.

    The override is the owner's manual profile choice. It may only lower the
    detected tier, never raise it above what the machine supports.
    """
    return HardwareManager(
        root,
        override=override,
        collector=collector,
        audio_probe=audio_probe,
        network_probe=network_probe,
    )


def capability_report(
    root: Path | str | None = None,
    *,
    override: str | None = None,
    collector: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Module level capability report, for callers that do not hold a manager."""
    from ..core.paths import default_root

    manager = build_hardware_manager(
        root if root is not None else default_root(), override=override, collector=collector
    )
    return manager.capability_report()


__all__ = ['HardwareManager', 'build_hardware_manager', 'capability_report', 'Unavailable']
