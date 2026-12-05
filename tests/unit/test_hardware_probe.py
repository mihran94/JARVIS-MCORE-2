"""Hardware detection: every unknown fact must surface as Unavailable, never as 0."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jarvis.hardware import (
    UNAVAILABLE,
    AudioInfo,
    GpuInfo,
    NetworkInfo,
    is_unavailable,
    probe_hardware,
)


def stats(**overrides: Any) -> dict[str, Any]:
    """A deterministic stand-in for the read-only system statistics collector."""
    base: dict[str, Any] = {
        'os': 'Linux',
        'os_release': '6.1.0',
        'machine': 'x86_64',
        'python': '3.12.0',
        'logical_cpus': 8,
        'physical_cores': 8,
        'cpu_percent': 12.5,
        'ram_total_bytes': 32 * 1024**3,
        'ram_available_bytes': 16 * 1024**3,
        'ram_percent': 50.0,
        'disk_anchor': '/workspace',
        'disk_total_bytes': 500 * 1024**3,
        'disk_free_bytes': 200 * 1024**3,
        'gpu': 'not_probed',
        'vram_bytes': None,
        'probes': {'psutil': True, 'pynvml': False},
    }
    base.update(overrides)
    return base


def test_probe_reports_every_measured_fact(tmp_path: Path) -> None:
    report = probe_hardware(tmp_path, collector=lambda **_: stats())

    assert report.os_name == 'Linux'
    assert report.cpu.logical_cores == 8
    assert report.cpu.physical_cores == 8
    assert report.cpu.load_percent == 12.5
    assert report.memory.total_bytes == 32 * 1024**3
    assert report.memory.available_bytes == 16 * 1024**3
    assert report.disk.free_bytes == 200 * 1024**3
    assert report.disk.used_percent == 60.0
    assert report.probes['collector.psutil'] == 'available'
    assert report.probes['collector.pynvml'] == 'unavailable'


def test_unmeasurable_fact_is_unavailable_and_never_zero(tmp_path: Path) -> None:
    report = probe_hardware(tmp_path, collector=lambda **_: stats(physical_cores=None, ram_total_bytes=None))

    assert is_unavailable(report.cpu.physical_cores)
    assert report.cpu.physical_cores is UNAVAILABLE
    assert report.cpu.physical_cores != 0
    assert is_unavailable(report.memory.total_bytes)
    assert report.memory.total_bytes != 0
    assert report.probes['cpu.physical_cores'].startswith('unavailable')
    assert report.probes['memory.total'].startswith('unavailable')


def test_json_report_marks_unknown_facts_as_unavailable(tmp_path: Path) -> None:
    report = probe_hardware(tmp_path, collector=lambda **_: stats(physical_cores=None))
    dumped = report.model_dump(mode='json')

    assert dumped['cpu']['physical_cores'] == 'unavailable'
    assert dumped['cpu']['physical_cores'] != 0


def test_detected_gpu_is_listed_with_its_memory(tmp_path: Path) -> None:
    gpu = [
        {'name': 'Test GPU', 'vram_total_bytes': 24 * 1024**3, 'vram_free_bytes': 20 * 1024**3, 'driver': '550.00'},
    ]
    report = probe_hardware(tmp_path, collector=lambda **_: stats(gpu=gpu))

    assert report.gpu.status == 'detected'
    assert len(report.gpu.devices) == 1
    assert report.gpu.devices[0].name == 'Test GPU'
    assert report.gpu.devices[0].vram_total_bytes == 24 * 1024**3
    assert report.gpu.devices[0].driver == '550.00'


def test_absent_gpu_is_reported_as_none_detected(tmp_path: Path) -> None:
    report = probe_hardware(tmp_path, collector=lambda **_: stats(gpu='none_detected'))

    assert report.gpu.status == 'none_detected'
    assert report.gpu.devices == ()


def test_failed_probe_reports_unavailable_everywhere(tmp_path: Path) -> None:
    def broken(**_: Any) -> dict[str, Any]:
        raise OSError('the disk could not be read')

    report = probe_hardware(tmp_path, collector=broken)

    assert is_unavailable(report.cpu.physical_cores)
    assert is_unavailable(report.memory.total_bytes)
    assert is_unavailable(report.disk.free_bytes)
    assert is_unavailable(report.audio.output_devices)
    assert is_unavailable(report.network.interface_count)
    assert 'collector' in report.probes


def test_audio_probe_reports_the_real_count(tmp_path: Path) -> None:
    audio = AudioInfo(
        status='detected',
        detail='injected',
        input_devices=2,
        output_devices=3,
    )
    report = probe_hardware(tmp_path, collector=lambda **_: stats(), audio_probe=lambda: audio)

    assert report.audio.status == 'detected'
    assert report.audio.output_devices == 3
    assert report.probes['audio.enumeration'] == 'detected'


def test_audio_probe_without_backend_is_unavailable(tmp_path: Path) -> None:
    audio = AudioInfo(
        status='not_probed',
        detail='no backend',
        input_devices=UNAVAILABLE,
        output_devices=UNAVAILABLE,
    )
    report = probe_hardware(tmp_path, collector=lambda **_: stats(), audio_probe=lambda: audio)

    assert is_unavailable(report.audio.output_devices)
    assert report.audio.output_devices != 0


def test_network_probe_never_claims_connectivity(tmp_path: Path) -> None:
    network = NetworkInfo(
        status='interfaces_only',
        detail='local interface inventory only',
        interface_count=3,
    )
    report = probe_hardware(tmp_path, collector=lambda **_: stats(), network_probe=lambda: network)

    assert report.network.interface_count == 3
    assert report.network.connectivity_tested is False
    assert report.network.status == 'interfaces_only'


def test_gpu_status_is_never_claimed_when_the_probe_cannot_run(tmp_path: Path) -> None:
    report = probe_hardware(tmp_path, collector=lambda **_: stats(gpu='not_probed'))

    assert report.gpu.status == 'not_probed'
    assert report.gpu.devices == ()


def test_gpu_info_requires_a_detail() -> None:
    gpu = GpuInfo(status='none_detected', detail='no device')
    assert gpu.detail
