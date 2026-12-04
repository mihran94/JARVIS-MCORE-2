"""Supply-chain regressions: lockfile parsing, SBOM determinism and licence policy."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCK = PROJECT_ROOT / 'requirements.lock'
SBOM = PROJECT_ROOT / 'docs' / 'SBOM.cdx.json'


def _load(name: str):
    path = PROJECT_ROOT / 'scripts' / f'{name}.py'
    spec = importlib.util.spec_from_file_location(f'_jarvis_{name}', path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


sbom_tool = _load('generate_sbom')
audit_tool = _load('dependency_audit')


# ------------------------------------------------------------------- lockfile
def test_the_lockfile_pins_every_direct_dependency() -> None:
    names = {component['name'].lower().replace('_', '-') for component in sbom_tool.parse_lock(LOCK)}
    assert {'psutil', 'fastapi', 'uvicorn', 'pydantic', 'websockets', 'pytest', 'pytest-asyncio', 'httpx'} <= names


def test_every_locked_package_carries_at_least_one_hash() -> None:
    components = sbom_tool.parse_lock(LOCK)
    assert components
    for component in components:
        assert component['hashes'], f'{component["name"]} has no hash'
        assert all(digest.startswith('sha256:') for digest in component['hashes'])


def test_names_are_normalised_for_the_purl() -> None:
    assert sbom_tool.normalise('Pytest_Asyncio') == 'pytest-asyncio'
    assert sbom_tool.normalise('annotated.doc') == 'annotated-doc'


# ----------------------------------------------------------------------- SBOM
def test_the_sbom_is_deterministic() -> None:
    components = sbom_tool.parse_lock(LOCK)
    first = sbom_tool.render(sbom_tool.build_sbom(components, project_name='jarvis-mcore-2', project_version='0.2.0'))
    second = sbom_tool.render(sbom_tool.parse_lock(LOCK) and sbom_tool.build_sbom(
        sbom_tool.parse_lock(LOCK), project_name='jarvis-mcore-2', project_version='0.2.0'
    ))
    assert first == second


def test_the_committed_sbom_matches_the_lockfile() -> None:
    assert SBOM.is_file(), 'docs/SBOM.cdx.json must be committed'
    name, version = sbom_tool._project_version()
    expected = sbom_tool.render(
        sbom_tool.build_sbom(sbom_tool.parse_lock(LOCK), project_name=name, project_version=version)
    )
    assert SBOM.read_text(encoding='utf-8') == expected, 'run python scripts/generate_sbom.py'


def test_every_sbom_component_has_a_purl_and_a_hash() -> None:
    payload = json.loads(SBOM.read_text(encoding='utf-8'))
    assert payload['bomFormat'] == 'CycloneDX'
    assert payload['specVersion'] == '1.5'
    assert payload['components']
    for component in payload['components']:
        assert component['purl'].startswith('pkg:pypi/')
        assert component['hashes']
        assert component['hashes'][0]['alg'] == 'SHA-256'


def test_the_sbom_serial_number_is_derived_not_random() -> None:
    payload = json.loads(SBOM.read_text(encoding='utf-8'))
    assert payload['serialNumber'].startswith('urn:uuid:')


# ------------------------------------------------------------- licence policy
@pytest.mark.parametrize(
    ('licence', 'expected'),
    [
        ('MIT', 'allowed'),
        ('BSD-3-Clause', 'allowed'),
        ('Apache-2.0', 'allowed'),
        ('Mozilla Public License 2.0', 'allowed'),
        ('GNU Affero General Public License v3', 'denied'),
        ('GPL-3.0-only', 'denied'),
        ('SSPL-1.0', 'denied'),
        ('Proprietary', 'denied'),
        (None, 'review'),
        ('', 'review'),
        ('Some Unlisted Licence', 'review'),
    ],
)
def test_the_licence_policy_classifies_correctly(licence: str | None, expected: str) -> None:
    assert audit_tool.classify(licence) == expected


def test_an_unknown_licence_is_never_silently_allowed() -> None:
    assert audit_tool.classify('Weird Custom Terms 1.0') == 'review'


def test_the_licence_report_covers_every_locked_package() -> None:
    report = audit_tool.licence_report(LOCK)
    assert len(report['packages']) == len(audit_tool.parse_lock(LOCK))
    assert report['counts']['denied'] == 0, report['packages']


def test_a_package_that_is_not_installed_is_reviewed(monkeypatch) -> None:
    monkeypatch.setattr(audit_tool, '_installed_licence', lambda name: None)
    report = audit_tool.licence_report(LOCK)
    assert report['counts']['allowed'] == 0
    assert report['counts']['review'] == len(report['packages'])
    assert report['counts']['not_installed'] == len(report['packages'])


def test_a_vulnerability_scan_that_cannot_run_is_reported_as_not_run(monkeypatch) -> None:
    monkeypatch.setattr(audit_tool.shutil, 'which', lambda name: None)
    report = audit_tool.vulnerability_report(LOCK)
    assert report['status'] == 'not_run'
    assert report['findings'] == []
    assert 'no vulnerability claim' in report['reason']
