"""Read-only local machine inspection.

Everything here is observation only: no writes, no process control, no network calls.
``psutil`` and ``pynvml`` are optional; when absent the affected fields are ``null`` and
``probes`` says exactly which capability was unavailable, so a missing number is never
mistaken for a zero.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import time
import warnings
from pathlib import Path
from typing import Any

GIB = 1024**3


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _probe_gpu() -> list[dict[str, Any]] | str:
    """NVIDIA VRAM via NVML. Returns a list, ``'none_detected'`` or ``'not_probed'``."""
    import warnings

    try:
        with warnings.catch_warnings():
            # The installed pynvml shim warns at find_spec time and at import time.
            warnings.simplefilter('ignore', FutureWarning)
            if not _module_available('pynvml'):
                return 'not_probed'
            import pynvml  # type: ignore[import-not-found]

        pynvml.nvmlInit()
        count = pynvml.nvmlDeviceGetCount()
        driver = pynvml.nvmlSystemGetDriverVersion()
        if isinstance(driver, bytes):
            driver = driver.decode('utf-8', 'replace')
        devices: list[dict[str, Any]] = []
        for index in range(count):
            handle = pynvml.nvmlDeviceGetHandleByIndex(index)
            name = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode('utf-8', 'replace')
            memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
            devices.append(
                {
                    'name': name,
                    'vram_total_bytes': int(memory.total),
                    'vram_free_bytes': int(memory.free),
                    'driver': driver,
                }
            )
        return devices or 'none_detected'
    except Exception:  # NVML raises a wide, version-specific exception surface
        return 'not_probed'


def _nearest_existing(path: Path) -> Path:
    path = Path(os.path.abspath(path))
    while not path.exists():
        parent = path.parent
        if parent == path:
            break
        path = parent
    return path


def select_profile(
    *, physical_cores: int | None, ram_bytes: int | None, free_disk_bytes: int | None, vram_bytes: int | None
) -> tuple[str, str]:
    """Conservative automatic profile selection (blueprint section 4).

    Returns ``(profile, reason)``. Thresholds follow the blueprint table; the reason
    string always states which criterion decided the outcome.
    """
    cores = physical_cores or 1
    ram = ram_bytes or 0
    vram = vram_bytes or 0

    if cores >= 16 and ram >= 64 * GIB and free_disk_bytes is not None and free_disk_bytes >= 250 * GIB and vram >= 24 * GIB:
        return 'ultra', f'{cores} physical cores, {ram / GIB:.1f} GiB RAM, {vram / GIB:.1f} GiB VRAM meet Ultra'

    missing_hybrid: list[str] = []
    if cores < 8:
        missing_hybrid.append(f'physical cores {cores} < 8')
    if ram < 32 * GIB:
        missing_hybrid.append(f'RAM {ram / GIB:.1f} GiB < 32 GiB')
    if free_disk_bytes is None:
        missing_hybrid.append('free disk unavailable')
    elif free_disk_bytes < 100 * GIB:
        missing_hybrid.append(f'free disk {free_disk_bytes / GIB:.1f} GiB < 100 GiB')
    if not missing_hybrid:
        return 'hybrid', f'{cores} physical cores, {ram / GIB:.1f} GiB RAM, {free_disk_bytes / GIB:.1f} GiB free meet Hybrid'

    return 'lite', 'below Hybrid: ' + '; '.join(missing_hybrid)


def network_totals() -> dict[str, int | float] | None:
    """Aggregate OS counters only; never inspect traffic, addresses or send a probe."""
    try:
        import psutil  # type: ignore[import-not-found]

        counters = psutil.net_io_counters(nowrap=False)
        if counters is None:
            return None
        return {
            'received_bytes': int(counters.bytes_recv),
            'sent_bytes': int(counters.bytes_sent),
            'sampled_at': time.monotonic(),
        }
    except (ImportError, OSError, NotImplementedError, AttributeError):
        return None


def collect(*, root: Path) -> dict[str, Any]:
    """Actual local measurements. Never writes, never contacts a network."""
    anchor = _nearest_existing(root)
    with warnings.catch_warnings():
        # find_spec on the deprecated pynvml shim emits a FutureWarning.
        warnings.simplefilter('ignore', FutureWarning)
        probes: dict[str, bool] = {'psutil': _module_available('psutil'), 'pynvml': _module_available('pynvml')}

    ram_total = ram_available = ram_percent = cpu_percent = None
    physical_cores = None
    if probes['psutil']:
        import psutil  # type: ignore[import-not-found]

        memory = psutil.virtual_memory()
        ram_total = int(memory.total)
        ram_available = int(memory.available)
        ram_percent = float(memory.percent)
        cpu_percent = float(psutil.cpu_percent(interval=0.1))
        physical_cores = psutil.cpu_count(logical=False)

    try:
        usage = shutil.disk_usage(anchor)
    except OSError:
        usage = None
    gpu = _probe_gpu()
    vram_bytes = None
    if isinstance(gpu, list) and gpu:
        vram_bytes = max(int(device['vram_total_bytes']) for device in gpu)

    profile, profile_reason = select_profile(
        physical_cores=physical_cores,
        ram_bytes=ram_total,
        free_disk_bytes=int(usage.free) if usage is not None else None,
        vram_bytes=vram_bytes,
    )

    return {
        'os': platform.system(),
        'os_release': platform.release(),
        'os_version': platform.version(),
        'machine': platform.machine(),
        'python': platform.python_version(),
        'python_executable': os.path.basename(platform.python_implementation()) and __import__('sys').executable,
        'logical_cpus': os.cpu_count() or 1,
        'physical_cores': physical_cores,
        'cpu_percent': cpu_percent,
        'ram_total_bytes': ram_total,
        'ram_available_bytes': ram_available,
        'ram_percent': ram_percent,
        'disk_anchor': str(anchor),
        'disk_total_bytes': int(usage.total) if usage is not None else None,
        'disk_free_bytes': int(usage.free) if usage is not None else None,
        'gpu': gpu,
        'vram_bytes': vram_bytes,
        'profile': profile,
        'profile_reason': profile_reason,
        'probes': probes,
        'audio': 'not_probed',
        'network': 'not_probed',
        'provider': 'mock',
        'network_requests': False,
    }
