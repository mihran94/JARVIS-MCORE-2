"""Read-only hardware detection.

Everything in this module is *observation only*: no writes, no process control, no
network requests. The machine is measured through
jarvis.diagnostics.system_stats.collect (imported read-only) plus two small local
probes for audio devices and network interfaces.

Every fact that cannot be established is reported as UNAVAILABLE. A missing
measurement is never reported as zero.
"""

from __future__ import annotations

import os
import platform
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from .sentinel import UNAVAILABLE, Unavailable

#: collect() returns this instead of a device list when NVML could not be probed.
GPU_NOT_PROBED = 'not_probed'
GPU_NONE_DETECTED = 'none_detected'


class CpuInfo(BaseModel):
    """CPU facts. Unknown values are Unavailable, never 0."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    logical_cores: int | Unavailable
    physical_cores: int | Unavailable
    load_percent: float | Unavailable
    model_name: str | Unavailable


class MemoryInfo(BaseModel):
    """Physical memory facts."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    total_bytes: int | Unavailable
    available_bytes: int | Unavailable
    used_percent: float | Unavailable


class DiskInfo(BaseModel):
    """Free and total space of the anchor directory."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    anchor: str
    total_bytes: int | Unavailable
    free_bytes: int | Unavailable
    used_percent: float | Unavailable


class GpuDevice(BaseModel):
    """One graphics device."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    name: str
    vram_total_bytes: int | Unavailable
    vram_free_bytes: int | Unavailable
    driver: str | Unavailable


class GpuInfo(BaseModel):
    """Graphics devices, or an honest reason why they could not be enumerated."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    status: str
    detail: str
    devices: tuple[GpuDevice, ...] = ()


class AudioInfo(BaseModel):
    """Audio devices. The count is Unavailable when no enumeration backend exists."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    status: str
    detail: str
    input_devices: int | Unavailable
    output_devices: int | Unavailable


class NetworkInfo(BaseModel):
    """Network health.

    JARVIS performs no connectivity probe, so this reports the local interface
    inventory only. A reported interface count is not a claim that the internet is
    reachable.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    status: str
    detail: str
    interface_count: int | Unavailable
    connectivity_tested: bool = False


class HardwareReport(BaseModel):
    """The complete read-only measurement of the machine."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    observed_at: float
    os_name: str
    os_release: str
    machine: str
    python_version: str
    cpu: CpuInfo
    memory: MemoryInfo
    disk: DiskInfo
    gpu: GpuInfo
    audio: AudioInfo
    network: NetworkInfo
    probes: dict[str, str] = Field(default_factory=dict)


def _int_or_unavailable(value: Any) -> int | Unavailable:
    if isinstance(value, bool) or not isinstance(value, int):
        return UNAVAILABLE
    return value


def _float_or_unavailable(value: Any) -> float | Unavailable:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return UNAVAILABLE
    return float(value)


def _cpu_model_name() -> str | Unavailable:
    """Best-effort CPU model string. Never invents one."""
    try:
        cpuinfo = Path('/proc/cpuinfo')
        if cpuinfo.is_file():
            for line in cpuinfo.read_text(encoding='utf-8', errors='replace').splitlines():
                key, _, value = line.partition(':')
                if key.strip().lower() in {'model name', 'hardware'} and value.strip():
                    return value.strip()
    except OSError:
        pass
    processor = platform.processor().strip()
    if processor:
        return processor
    return UNAVAILABLE


def _disk_info(anchor: Path, total_bytes: Any, free_bytes: Any) -> DiskInfo:
    total = _int_or_unavailable(total_bytes)
    free = _int_or_unavailable(free_bytes)
    if isinstance(total, Unavailable) or isinstance(free, Unavailable) or total <= 0:
        used_percent: float | Unavailable = UNAVAILABLE
    else:
        used_percent = round((total - free) / total * 100.0, 2)
    return DiskInfo(
        anchor=str(anchor),
        total_bytes=total,
        free_bytes=free,
        used_percent=used_percent,
    )


def _gpu_info(gpu: Any) -> GpuInfo:
    if isinstance(gpu, list):
        devices = []
        for item in gpu:
            if not isinstance(item, dict):
                continue
            driver = item.get('driver')
            devices.append(
                GpuDevice(
                    name=str(item.get('name', 'unknown')),
                    vram_total_bytes=_int_or_unavailable(item.get('vram_total_bytes')),
                    vram_free_bytes=_int_or_unavailable(item.get('vram_free_bytes')),
                    driver=str(driver) if driver else UNAVAILABLE,
                )
            )
        if devices:
            return GpuInfo(
                status='detected',
                detail=f'{len(devices)} graphics device(s) detected',
                devices=tuple(devices),
            )
        return GpuInfo(status='none_detected', detail='no discrete graphics device was reported')
    if gpu == GPU_NONE_DETECTED:
        return GpuInfo(status='none_detected', detail='no discrete graphics device was reported')
    return GpuInfo(status=GPU_NOT_PROBED, detail='the graphics probe could not run on this machine')


def _probe_audio() -> AudioInfo:
    """Count audio devices using the platform multimedia API.

    On Windows the WinMM device counters are used, which is a local API call. On
    every other platform there is no standard-library enumeration backend, so the
    count is reported as Unavailable rather than guessed.
    """
    if os.name == 'nt':
        try:
            import ctypes

            winmm = ctypes.WinDLL('winmm')  # type: ignore[attr-defined]
            outputs = int(winmm.waveOutGetNumDevs())
            inputs = int(winmm.waveInGetNumDevs())
        except Exception as exc:  # noqa: BLE001 - any platform failure means unknown
            return AudioInfo(
                status='not_probed',
                detail=f'the audio device probe failed: {type(exc).__name__}',
                input_devices=UNAVAILABLE,
                output_devices=UNAVAILABLE,
            )
        return AudioInfo(
            status='detected',
            detail='WinMM device counters',
            input_devices=inputs,
            output_devices=outputs,
        )
    return AudioInfo(
        status='not_probed',
        detail='no standard-library audio enumeration backend exists for this platform',
        input_devices=UNAVAILABLE,
        output_devices=UNAVAILABLE,
    )


def _probe_network() -> NetworkInfo:
    """Inventory the local network interfaces without contacting anything.

    No connection, no DNS lookup and no reachability test is performed: JARVIS
    makes no network requests, so it never claims the internet is reachable.
    """
    try:
        import socket

        interfaces = socket.if_nameindex()
    except Exception as exc:  # noqa: BLE001 - any failure means unknown
        return NetworkInfo(
            status='not_probed',
            detail=f'the interface inventory failed: {type(exc).__name__}',
            interface_count=UNAVAILABLE,
        )
    return NetworkInfo(
        status='interfaces_only',
        detail='local interface inventory only; no connectivity probe is performed',
        interface_count=len(interfaces),
    )


def probe_hardware(
    root: Path | str,
    *,
    collector: Callable[..., dict[str, Any]] | None = None,
    audio_probe: Callable[[], AudioInfo] | None = None,
    network_probe: Callable[[], NetworkInfo] | None = None,
) -> HardwareReport:
    """Measure the machine, read-only.

    The collector defaults to jarvis.diagnostics.system_stats.collect and can be
    replaced in tests with a deterministic stub. The audio and network probes exist
    for the same reason.

    Never raises for a missing capability: an unreadable fact becomes UNAVAILABLE
    and is explained in the probes map.
    """
    if collector is None:
        from ..diagnostics.system_stats import collect as collector  # noqa: PLC0415

    anchor = Path(root)
    try:
        stats = collector(root=anchor)
    except Exception as exc:  # noqa: BLE001 - a failed probe must not crash the caller
        return _empty_report(anchor, f'the system statistics probe failed: {type(exc).__name__}: {exc}')

    probes: dict[str, str] = {}
    for name, value in dict(stats.get('probes') or {}).items():
        probes[f'collector.{name}'] = 'available' if value else 'unavailable'

    cpu = CpuInfo(
        logical_cores=_int_or_unavailable(stats.get('logical_cpus')),
        physical_cores=_int_or_unavailable(stats.get('physical_cores')),
        load_percent=_float_or_unavailable(stats.get('cpu_percent')),
        model_name=_cpu_model_name(),
    )
    if isinstance(cpu.physical_cores, Unavailable):
        probes['cpu.physical_cores'] = 'unavailable: the physical processor count was not measurable'
    else:
        probes['cpu.physical_cores'] = 'available'

    memory = MemoryInfo(
        total_bytes=_int_or_unavailable(stats.get('ram_total_bytes')),
        available_bytes=_int_or_unavailable(stats.get('ram_available_bytes')),
        used_percent=_float_or_unavailable(stats.get('ram_percent')),
    )
    if isinstance(memory.total_bytes, Unavailable):
        probes['memory.total'] = 'unavailable: psutil is not installed'

    disk = _disk_info(
        Path(str(stats.get('disk_anchor', anchor))),
        stats.get('disk_total_bytes'),
        stats.get('disk_free_bytes'),
    )
    probes['disk.usage'] = 'available' if not isinstance(disk.total_bytes, Unavailable) else 'unavailable'

    gpu = _gpu_info(stats.get('gpu'))
    probes['gpu.enumeration'] = gpu.status

    audio = (audio_probe or _probe_audio)()
    probes['audio.enumeration'] = audio.status

    network = (network_probe or _probe_network)()
    probes['network.interfaces'] = network.status

    return HardwareReport(
        observed_at=now(),
        os_name=str(stats.get('os') or platform.system()),
        os_release=str(stats.get('os_release') or platform.release()),
        machine=str(stats.get('machine') or platform.machine()),
        python_version=str(stats.get('python') or platform.python_version()),
        cpu=cpu,
        memory=memory,
        disk=disk,
        gpu=gpu,
        audio=audio,
        network=network,
        probes=probes,
    )


def _empty_report(anchor: Path, reason: str) -> HardwareReport:
    """A report where nothing could be measured. Nothing is reported as zero."""
    return HardwareReport(
        observed_at=now(),
        os_name=platform.system(),
        os_release=platform.release(),
        machine=platform.machine(),
        python_version=platform.python_version(),
        cpu=CpuInfo(
            logical_cores=UNAVAILABLE,
            physical_cores=UNAVAILABLE,
            load_percent=UNAVAILABLE,
            model_name=UNAVAILABLE,
        ),
        memory=MemoryInfo(
            total_bytes=UNAVAILABLE,
            available_bytes=UNAVAILABLE,
            used_percent=UNAVAILABLE,
        ),
        disk=DiskInfo(
            anchor=str(anchor),
            total_bytes=UNAVAILABLE,
            free_bytes=UNAVAILABLE,
            used_percent=UNAVAILABLE,
        ),
        gpu=GpuInfo(status=GPU_NOT_PROBED, detail=reason),
        audio=AudioInfo(
            status='not_probed',
            detail=reason,
            input_devices=UNAVAILABLE,
            output_devices=UNAVAILABLE,
        ),
        network=NetworkInfo(status='not_probed', detail=reason, interface_count=UNAVAILABLE),
        probes={'collector': f'unavailable: {reason}'},
    )


def disk_free_bytes(path: Path | str) -> int | Unavailable:
    """Free bytes on the volume holding the path, or Unavailable."""
    try:
        usage = shutil.disk_usage(Path(path))
    except OSError:
        return UNAVAILABLE
    return int(usage.free)


__all__ = [
    'AudioInfo',
    'CpuInfo',
    'DiskInfo',
    'GpuDevice',
    'GpuInfo',
    'HardwareReport',
    'MemoryInfo',
    'NetworkInfo',
    'disk_free_bytes',
    'probe_hardware',
]
