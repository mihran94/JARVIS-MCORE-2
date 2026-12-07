"""The CI environment helpers must stay pinned, CI-only and honest."""

from __future__ import annotations

import subprocess
import sys
import tomllib
import zoneinfo
from pathlib import Path

import conftest as test_conftest

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_the_pinned_timezone_database_matches_the_product_declaration() -> None:
    """The declared dependency and the CI provisioning must never drift apart."""
    pyproject = tomllib.loads((REPO_ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    declared = pyproject['project']['optional-dependencies']['scheduler']
    assert test_conftest.TIMEZONE_DATABASE in declared
    assert test_conftest.TIMEZONE_DATABASE in pyproject['project']['optional-dependencies']['test']
    lock = (REPO_ROOT / 'requirements.lock').read_text(encoding='utf-8')
    assert test_conftest.TIMEZONE_DATABASE.split('==')[0] in lock


def test_nothing_is_installed_off_a_ci_runner(monkeypatch) -> None:
    monkeypatch.delenv('GITHUB_ACTIONS', raising=False)

    def refuse(*args, **kwargs):
        raise AssertionError('nothing may be installed on a developer machine')

    monkeypatch.setattr(subprocess, 'run', refuse)
    monkeypatch.setattr(zoneinfo, 'ZoneInfo', _raising_zoneinfo)
    assert test_conftest.provision_timezone_database() == 'not needed on this host'


def test_a_host_that_can_already_resolve_a_timezone_is_left_alone(monkeypatch) -> None:
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    # Model the premise; the test host may have no timezone database itself.
    monkeypatch.setattr(test_conftest, '_timezone_database_available', lambda: True)

    def refuse(*args, **kwargs):
        raise AssertionError('an environment that resolves timezones needs no package')

    monkeypatch.setattr(subprocess, 'run', refuse)
    assert test_conftest.provision_timezone_database() == 'already available'


def test_the_ci_runner_installs_the_pinned_database_when_none_is_available(monkeypatch) -> None:
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.setattr(zoneinfo, 'ZoneInfo', _raising_zoneinfo)
    commands: list[list[str]] = []
    installed = False

    def fake_run(command, **kwargs):
        nonlocal installed
        commands.append(list(command))
        installed = True
        return subprocess.CompletedProcess(command, 0, '', '')

    monkeypatch.setattr(subprocess, 'run', fake_run)
    # The host cannot resolve a timezone until the package has been installed.
    monkeypatch.setattr(test_conftest, '_timezone_database_available', lambda: installed)
    monkeypatch.setattr(test_conftest, '_timezone_database_importable', lambda: False)
    assert test_conftest.provision_timezone_database() == 'installed tzdata==2026.6'
    assert commands == [[sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', 'tzdata==2026.6']]


def test_a_failed_install_is_reported_and_never_claimed_as_success(monkeypatch) -> None:
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.setattr(zoneinfo, 'ZoneInfo', _raising_zoneinfo)

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, '', 'no matching distribution')

    monkeypatch.setattr(subprocess, 'run', fake_run)
    monkeypatch.setattr(test_conftest, '_timezone_database_importable', lambda: False)
    outcome = test_conftest.provision_timezone_database()
    assert outcome.startswith('could not be installed')
    assert 'no matching distribution' in outcome


def _raising_zoneinfo(key):
    raise zoneinfo.ZoneInfoNotFoundError(key)
