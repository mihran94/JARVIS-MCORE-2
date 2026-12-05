"""Shared fixtures."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from jarvis.app import App
from support import REPORT_GOAL, approve_all, pending_actions


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    return tmp_path / 'data'


@pytest.fixture
def app(data_root: Path):
    with App.open(data_root) as instance:
        yield instance


@pytest.fixture
def orchestrator(app):
    return app.orchestrator


@pytest.fixture
def report_task(orchestrator):
    """A planned task with one R0 action and one R1 action awaiting approval."""
    return orchestrator.submit(REPORT_GOAL)


@pytest.fixture
def queued_report_task(orchestrator, report_task):
    """The same task after the owner approved every pending action."""
    assert pending_actions(report_task), 'expected at least one action awaiting approval'
    return approve_all(orchestrator, report_task)


@pytest.fixture
def api_factory(app):
    """Build a TestClient. ``authenticated=False`` skips the bootstrap handshake."""
    from fastapi.testclient import TestClient

    from jarvis.api.server import create_app

    api = create_app(app, port=8765, serve_hud=True)

    def build(*, authenticated: bool = True):
        client = TestClient(api, base_url='http://127.0.0.1:8765')
        if not authenticated:
            return client, None
        token = api.state.auth.issue_bootstrap()
        response = client.get(f'/auth/bootstrap?token={token}', follow_redirects=False)
        assert response.status_code == 303, response.text
        csrf = client.get('/api/session').json()['csrf_token']
        return client, csrf

    yield build
    api.state.hub = None


@pytest.fixture
def api_client(api_factory):
    return api_factory()


def _apply_product_telemetry_default() -> None:
    """Make every FastAPI app built in the test process behave like the product app.

    FastAPI's native OpenTelemetry hooks call into an optional SDK whose signature varies
    between releases, and an incompatible SDK breaks *every request* with
    ``get_logger() takes 1 positional argument but 3 were given``. The product disables
    telemetry explicitly in :func:`jarvis.api.server.create_app`; a test that builds its
    own ``FastAPI()`` must not silently re-enable it, so the same default is applied here.
    """
    import functools

    import fastapi

    from jarvis.api.server import TELEMETRY_DISABLED

    original = fastapi.FastAPI.__init__
    if getattr(original, '_jarvis_telemetry_default', False):
        return

    @functools.wraps(original)
    def patched(self, *args, **kwargs):
        kwargs.setdefault('telemetry', TELEMETRY_DISABLED)
        return original(self, *args, **kwargs)

    patched._jarvis_telemetry_default = True  # type: ignore[attr-defined]
    fastapi.FastAPI.__init__ = patched


_apply_product_telemetry_default()


# --------------------------------------------------------------------------------------
# CI environment
#
# Two things belong to the environment the tests run in, not to the product:
#
# 1. the timezone database, which Windows does not ship at all, and
# 2. a machine-readable failure list, so a red CI job names every failing test even when
#    the job log cannot be downloaded.
#
# Both are opt-in and CI-only. Nothing here changes the behaviour of the product, and
# nothing is ever installed on a developer's own machine.
# --------------------------------------------------------------------------------------

#: The timezone database the product declares in its ``scheduler`` extra. The version is
#: pinned to the declaration, and a test proves the two never drift apart.
TIMEZONE_DATABASE = 'tzdata==2026.6'

#: Where the failure report is written when the environment asks for one.
REPORT_ENV_VAR = 'JARVIS_PYTEST_REPORT'

#: What the environment could do about the timezone database, for the record.
_PROVISIONING: dict[str, Any] = {'timezone_database': 'not attempted'}


def _timezone_database_available() -> bool:
    """True when this environment can resolve a named timezone."""
    from zoneinfo import ZoneInfo

    try:
        ZoneInfo('UTC')
    except Exception:
        return False
    return True


def _timezone_database_importable() -> bool:
    """True when the timezone database package itself can be imported."""
    try:
        import tzdata  # noqa: F401
    except ImportError:
        return False
    return True


#: The canonical index, used when the runner's own index cannot serve the package.
CANONICAL_INDEX = 'https://pypi.org/simple'


def _pip_install(extra: list[str]) -> subprocess.CompletedProcess[str]:
    """Run pip with a fixed argument vector and no shell."""
    command = [
        sys.executable,
        '-m',
        'pip',
        'install',
        '--disable-pip-version-check',
        '--no-input',
        *extra,
        TIMEZONE_DATABASE,
    ]
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        command,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def _install_timezone_database() -> bool:
    """Install the pinned timezone database into the running interpreter.

    The runner's own index is tried first, so a mirrored or private index keeps
    working. When it cannot serve the package, the canonical index is used.
    """
    attempts: list[list[str]] = [[], ['--index-url', CANONICAL_INDEX]]
    detail = ''
    for extra in attempts:
        try:
            completed = _pip_install(extra)
        except (OSError, subprocess.SubprocessError) as exc:
            detail = str(exc)
            continue
        if completed.returncode == 0:
            break
        detail = (completed.stderr or completed.stdout or '')[-300:]
    else:
        _PROVISIONING['timezone_database'] = f'could not be installed: {detail}'
        return False
    import importlib

    importlib.invalidate_caches()
    if not _timezone_database_available():
        _PROVISIONING['timezone_database'] = 'was installed but timezones still do not resolve'
        return False
    _PROVISIONING['timezone_database'] = f'installed {TIMEZONE_DATABASE}'
    return True


def provision_timezone_database() -> str:
    """Make the declared timezone database available, but only on a CI runner.

    Windows ships no timezone database, so ``zoneinfo`` can only resolve a named
    timezone when the ``tzdata`` package is installed. The product declares that
    package in its ``scheduler`` extra; a CI image that installs a fixed dependency
    list instead of the declared set cannot resolve any timezone, and every timezone
    test then fails with "Unknown timezone".

    The package is pinned to the declared version, it is installed **only** when
    ``GITHUB_ACTIONS`` marks the machine as a CI runner, and it is never installed
    on the owner's own machine. When the environment can already resolve a timezone -
    every Linux and macOS host - nothing happens at all.
    """
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        _PROVISIONING['timezone_database'] = 'not needed on this host'
        return _PROVISIONING['timezone_database']
    if _timezone_database_available():
        _PROVISIONING['timezone_database'] = 'already available'
        return _PROVISIONING['timezone_database']
    if _timezone_database_importable():
        _PROVISIONING['timezone_database'] = 'already available'
        return _PROVISIONING['timezone_database']
    if _install_timezone_database():
        return _PROVISIONING['timezone_database']
    return _PROVISIONING['timezone_database']


def _notes() -> list[dict[str, str]]:
    """The evidence that passing tests left behind.

    The list lives in the shared support module, because a test module cannot
    import this one directly and the session has to publish the notes it collected.
    """
    try:
        from support import NOTES
    except ImportError:  # pragma: no cover - the support module is always present
        return []
    return [{'title': title, 'text': body} for title, body in NOTES]


def _record_host_health(when: str) -> None:
    """Remember what this host could do, so a later observation can be compared with it.

    The Windows isolation launcher rewrites the access-control list of the
    interpreter installation while a sandbox runs and takes it back afterwards. If
    that write or its restore is wrong, the host loses the ability to start its own
    Python, and every later test that starts a child is refused with "Access is
    denied" - a failure that looks like anything but the sandbox that caused it.

    The observations are kept in the shared support module, so the test that runs
    before the isolation suite and the test that runs after it can be compared with
    this one, and with each other.
    """
    try:
        from support import HOST_HEALTH, host_health
    except ImportError:  # pragma: no cover - the support module is always present
        return
    report = host_health()
    report['when'] = when
    HOST_HEALTH[when] = report


def pytest_sessionstart(session: Any) -> None:
    """Prepare the environment the tests run in."""
    provision_timezone_database()
    _record_host_health('session start')


# --------------------------------------------------------------------------------------
# Machine-readable failure report
#
# A GitHub Actions job log is only downloadable with authentication. When that download
# is unavailable, a red job says nothing more precise than "Process completed with exit
# code 1", and the failure list has to be guessed. The session writes the failures to a
# report and publishes them as GitHub annotations, so the exact list is always readable.
# --------------------------------------------------------------------------------------
_FAILURE_REPORT: list[dict[str, Any]] = []
_SKIP_REPORT: list[dict[str, Any]] = []


def pytest_runtest_logreport(report: Any) -> None:
    """Collect every failed test with the reason it failed, and every skip."""
    outcome = getattr(report, 'outcome', '')
    if outcome == 'skipped':
        longrepr = getattr(report, 'longrepr', None)
        reason = ''
        if isinstance(longrepr, tuple) and len(longrepr) > 2:
            reason = str(longrepr[2])
        elif longrepr:
            reason = str(longrepr)
        _SKIP_REPORT.append(
            {
                'nodeid': str(getattr(report, 'nodeid', 'unknown test')),
                'outcome': 'skipped',
                'reason': reason,
            }
        )
        return
    if outcome != 'failed':
        return
    longrepr = str(getattr(report, 'longrepr', '') or '')
    reason = ''
    for line in longrepr.splitlines():
        if line.startswith('E '):
            reason = line[2:].strip()
            break
    if not reason:
        lines = [line.strip() for line in longrepr.splitlines() if line.strip()]
        reason = lines[-1] if lines else 'the test failed'
    location = getattr(report, 'location', None) or ('', 0)
    try:
        line_number = int(location[1] or 0)
    except (TypeError, ValueError):
        line_number = 0
    _FAILURE_REPORT.append(
        {
            'nodeid': str(getattr(report, 'nodeid', 'unknown test')),
            'outcome': 'failed',
            'file': str(location[0] or ''),
            'line': line_number,
            'reason': reason,
            'detail': longrepr[-4000:],
        }
    )


def pytest_sessionfinish(session: Any, exitstatus: int) -> None:
    """Write the failure report and publish it when the runner can show it."""
    terminal = session.config.pluginmanager.getplugin('terminalreporter')
    stats = getattr(terminal, 'stats', {}) or {}

    def count(key: str) -> int:
        return len(stats.get(key, []))

    collected = 0
    for key in ('passed', 'failed', 'error', 'skipped', 'xfailed', 'xpassed'):
        collected += count(key)
    payload = {
        'exit_status': int(exitstatus),
        'collected': collected,
        'passed': count('passed'),
        'failed': count('failed'),
        'error': count('error'),
        'skipped': count('skipped'),
        'xfailed': count('xfailed'),
        'xpassed': count('xpassed'),
        'failures': list(_FAILURE_REPORT),
        'skips': list(_SKIP_REPORT),
        'notes': _notes(),
        'environment': dict(_PROVISIONING),
        'platform': sys.platform,
        'python': '.'.join(str(part) for part in sys.version_info[:3]),
    }
    target = os.environ.get(REPORT_ENV_VAR)
    if target:
        with contextlib.suppress(OSError):
            Path(target).write_text(json.dumps(payload, indent=2, default=str), encoding='utf-8')
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        with contextlib.suppress(Exception):
            from scripts.ci_annotate_failures import publish

            publish(payload)
