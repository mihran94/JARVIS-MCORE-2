"""Performance profiles: conservative detection and a manual override that stays safe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jarvis.hardware import (
    PerformanceProfile,
    ProfileSettings,
    apply_pressure,
    build_hardware_manager,
    detect_profile,
    is_unavailable,
    probe_hardware,
    resolve_profile,
    under_pressure,
)

GIB = 1024**3


def stats(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        'os': 'Linux',
        'os_release': '6.1.0',
        'machine': 'x86_64',
        'python': '3.12.0',
        'logical_cpus': 8,
        'physical_cores': 8,
        'cpu_percent': 5.0,
        'ram_total_bytes': 32 * GIB,
        'ram_available_bytes': 16 * GIB,
        'ram_percent': 50.0,
        'disk_anchor': '/workspace',
        'disk_total_bytes': 500 * GIB,
        'disk_free_bytes': 200 * GIB,
        'gpu': 'none_detected',
        'vram_bytes': None,
        'probes': {'psutil': True, 'pynvml': False},
    }
    base.update(overrides)
    return base


def report_for(tmp_path: Path, **overrides: Any):
    return probe_hardware(tmp_path, collector=lambda **_: stats(**overrides))


def test_lite_machine_selects_lite(tmp_path: Path) -> None:
    report = report_for(tmp_path, physical_cores=4, ram_total_bytes=8 * GIB, disk_free_bytes=25 * GIB)

    profile, reason = detect_profile(report)

    assert profile is PerformanceProfile.LITE
    assert 'Hybrid threshold' in reason
    assert 'physical cores 4 < 8' in reason


def test_hybrid_machine_selects_hybrid(tmp_path: Path) -> None:
    report = report_for(tmp_path)

    profile, reason = detect_profile(report)

    assert profile is PerformanceProfile.HYBRID
    assert 'Hybrid threshold' in reason


def test_ultra_requires_a_real_gpu(tmp_path: Path) -> None:
    report = report_for(
        tmp_path,
        physical_cores=16,
        ram_total_bytes=64 * GIB,
        disk_free_bytes=250 * GIB,
        gpu=[{'name': 'Big GPU', 'vram_total_bytes': 24 * GIB, 'vram_free_bytes': 20 * GIB, 'driver': '1'}],
    )

    profile, _reason = detect_profile(report)

    assert profile is PerformanceProfile.ULTRA


def test_ultra_is_refused_without_enough_vram(tmp_path: Path) -> None:
    report = report_for(
        tmp_path,
        physical_cores=16,
        ram_total_bytes=64 * GIB,
        disk_free_bytes=250 * GIB,
        gpu=[{'name': 'Small GPU', 'vram_total_bytes': 8 * GIB, 'vram_free_bytes': 6 * GIB, 'driver': '1'}],
    )

    profile, reason = detect_profile(report)

    assert profile is PerformanceProfile.HYBRID
    assert 'Hybrid threshold' in reason
    assert 'Ultra' not in reason


def test_unknown_facts_select_the_conservative_profile(tmp_path: Path) -> None:
    report = report_for(tmp_path, physical_cores=None, ram_total_bytes=None)

    profile, reason = detect_profile(report)

    assert profile is PerformanceProfile.LITE
    assert 'could not be measured' in reason


def test_manual_override_to_a_lower_tier_is_honoured(tmp_path: Path) -> None:
    report = report_for(tmp_path)

    settings = resolve_profile(report, override='lite')

    assert settings.profile is PerformanceProfile.LITE
    assert settings.source == 'manual'
    assert settings.clamped_from is None


def test_manual_override_cannot_exceed_the_measured_machine(tmp_path: Path) -> None:
    report = report_for(tmp_path, physical_cores=4, ram_total_bytes=8 * GIB, disk_free_bytes=25 * GIB)

    settings = resolve_profile(report, override='ultra')

    assert settings.profile is PerformanceProfile.LITE
    assert settings.clamped_from is PerformanceProfile.ULTRA
    assert any('clamped' in note for note in settings.notes)


def test_manual_override_stays_inside_the_measured_ram(tmp_path: Path) -> None:
    report = report_for(tmp_path, ram_total_bytes=3 * GIB)

    settings = resolve_profile(report, override='lite')

    assert settings.ram_budget_bytes <= 1.5 * GIB
    assert any('RAM budget' in note for note in settings.notes)


def test_gpu_is_never_enabled_without_a_detected_device(tmp_path: Path) -> None:
    report = report_for(tmp_path, gpu='none_detected')

    settings = resolve_profile(report)

    assert settings.gpu_allowed is False
    assert any('graphics acceleration' in note for note in settings.notes)


def test_unknown_override_is_refused(tmp_path: Path) -> None:
    from jarvis.core.errors import Refused

    report = report_for(tmp_path)

    try:
        resolve_profile(report, override='insane')
    except Refused as exc:
        assert 'profile must be one of' in exc.message
    else:
        raise AssertionError('an unknown profile must be refused')


def test_lite_profile_is_the_most_conservative(tmp_path: Path) -> None:
    report = report_for(tmp_path, physical_cores=4, ram_total_bytes=8 * GIB, disk_free_bytes=25 * GIB)

    settings = resolve_profile(report)

    assert settings.max_workers == 1
    assert settings.max_concurrent_tasks == 1
    assert settings.background_concurrency == 0
    assert settings.local_models_allowed is False
    assert settings.heavy_work_allowed is False


def test_memory_pressure_pauses_heavy_work(tmp_path: Path) -> None:
    report = report_for(tmp_path, ram_percent=95.0, ram_available_bytes=256 * 1024 * 1024)

    pressured, detail = under_pressure(report)
    settings = apply_pressure(resolve_profile(report), report)

    assert pressured is True
    assert 'RAM usage' in detail
    assert settings.background_concurrency == 0
    assert settings.heavy_work_allowed is False


def test_normal_memory_pressure_keeps_the_budget(tmp_path: Path) -> None:
    report = report_for(tmp_path, ram_percent=20.0, ram_available_bytes=16 * GIB)

    pressured, _detail = under_pressure(report)
    settings = apply_pressure(resolve_profile(report), report)

    assert pressured is False
    assert settings.background_concurrency == 1


def test_the_hardware_factory_builds_a_working_manager(tmp_path: Path) -> None:
    manager = build_hardware_manager(tmp_path, collector=lambda **_: stats())

    report = manager.capability_report()

    assert report['capabilities']['hardware_detection'] == 'available'
    assert report['profile']['profile'] == 'hybrid'
    budget = manager.settings().max_workers
    for _ in range(budget):
        assert manager.try_acquire_worker() is True
    assert manager.try_acquire_worker() is False
    manager.release_worker()
    assert manager.try_acquire_worker() is True


def test_settings_are_a_frozen_typed_record(tmp_path: Path) -> None:
    report = report_for(tmp_path)

    settings = resolve_profile(report)

    assert isinstance(settings, ProfileSettings)
    assert settings.describe()['profile'] == 'hybrid'
    assert is_unavailable(report.cpu.physical_cores) is False
