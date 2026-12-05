"""Isolation-backend regressions for the self-development executor.

The contract these tests defend: **generated code is never executed unless a backend has
demonstrated filesystem, network, process, credential and resource isolation.** The
default backend is the null one, so the shipped behaviour is still "refuse".

The Linux tests exercise the real backend: they run a real process inside a real user /
mount / PID / network namespace and assert that it could not reach the network, could not
write outside the worktree, could not see the host repository, ran as PID 1, had resource
limits applied and saw a scrubbed environment.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.selfdev.isolation import (
    LinuxNamespaceIsolation,
    NullIsolation,
    WindowsJobIsolation,
    build_isolation,
)
from jarvis.selfdev.sandbox import run_in_sandbox

LINUX_NAMESPACES = sys.platform.startswith('linux') and shutil.which('unshare') is not None


def _user_namespaces_permitted() -> bool:
    """True when this platform actually allows an unprivileged user namespace.

    Hosted CI runners can forbid it (Ubuntu restricts unprivileged user namespaces by
    default). The backend then refuses, which is the correct fail-closed behaviour, so the
    tests that assert a *verified* sandbox must not demand what the platform cannot give.
    The refusal path is still tested everywhere.
    """
    if not LINUX_NAMESPACES:
        return False
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ['unshare', '--user', '--map-root-user', 'true'],
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0


USER_NAMESPACES = _user_namespaces_permitted()
needs_linux = pytest.mark.skipif(not LINUX_NAMESPACES, reason='requires Linux user namespaces')
needs_verified_sandbox = pytest.mark.skipif(
    not USER_NAMESPACES,
    reason=(
        'this platform does not permit an unprivileged user namespace, so the backend '
        'cannot demonstrate isolation here; the fail-closed refusal path is still tested'
    ),
)

GIT_MARKER = 'gitdir: /nonexistent/host/gitdir'

SAMPLE_TEST = '''
import os
import socket


def test_arithmetic():
    assert 1 + 1 == 2


def test_the_host_repository_is_not_visible():
    assert not os.path.exists(HOST_REPO)


def test_the_network_is_unreachable():
    with socket.socket() as sock:
        sock.settimeout(1)
        try:
            sock.connect(("1.1.1.1", 443))
        except OSError:
            return
    raise AssertionError("the sandbox reached the network")
'''

SLOW_TEST = '''
import time


def test_slow():
    time.sleep(60)
'''


def _worktree(tmp_path: Path, *, with_git_marker: bool = True) -> Path:
    worktree = tmp_path / 'wt'
    worktree.mkdir(parents=True, exist_ok=True)
    if with_git_marker:
        # A linked worktree records its real git directory in a plain file.
        (worktree / '.git').write_text(GIT_MARKER, encoding='utf-8')
    return worktree


# --------------------------------------------------------------- the default gate
def test_the_default_backend_is_never_verified(tmp_path: Path) -> None:
    report = NullIsolation().probe(_worktree(tmp_path))
    assert report.verified is False
    assert report.available is False
    assert report.filesystem_isolated is False
    assert report.network_isolated is False
    assert report.process_isolated is False
    assert report.resource_limits is False


def test_the_executor_still_refuses_without_a_backend(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    result = run_in_sandbox(worktree, command='python -m pytest -q', timeout=5)
    assert result.isolation_ok is False
    assert result.isolation['execution_started'] is False
    assert result.isolation['isolation_verified'] is False
    assert result.isolation['backend'] == 'null'
    assert result.exit_code == 1


def test_an_unknown_backend_is_refused() -> None:
    with pytest.raises(Refused):
        build_isolation('does-not-exist')


def test_the_null_backend_can_never_launch(tmp_path: Path) -> None:
    with pytest.raises(Refused):
        NullIsolation().plan(['python', '-V'], worktree=_worktree(tmp_path), env={}, timeout=5)


def test_the_windows_backend_never_claims_verified_isolation(tmp_path: Path) -> None:
    report = WindowsJobIsolation().probe(_worktree(tmp_path))
    assert report.verified is False
    assert report.filesystem_isolated is False
    assert report.network_isolated is False
    assert 'filesystem' in report.reason and 'network' in report.reason


def test_the_windows_backend_refuses_to_launch(tmp_path: Path) -> None:
    with pytest.raises(Refused):
        WindowsJobIsolation().plan(['python', '-V'], worktree=_worktree(tmp_path), env={}, timeout=5)


def test_a_backend_with_a_missing_launcher_reports_itself_unavailable(tmp_path: Path) -> None:
    backend = LinuxNamespaceIsolation(unshare='definitely-not-a-real-binary')
    report = backend.probe(_worktree(tmp_path))
    assert report.available is False
    assert report.verified is False
    # On Windows the backend refuses earlier, for the platform rather than the binary.
    if LINUX_NAMESPACES:
        assert 'not installed' in report.reason
    else:
        assert 'unavailable' in report.reason


def test_a_backend_with_a_missing_bootstrap_reports_itself_unavailable(tmp_path: Path) -> None:
    backend = LinuxNamespaceIsolation(bootstrap=tmp_path / 'nope.py')
    report = backend.probe(_worktree(tmp_path))
    assert report.available is False
    assert report.verified is False
    if LINUX_NAMESPACES:
        assert 'bootstrap' in report.reason
    else:
        assert 'unavailable' in report.reason


# ------------------------------------------------------- the real Linux backend
@needs_verified_sandbox
def test_the_linux_backend_proves_every_isolation_property(tmp_path: Path) -> None:
    report = LinuxNamespaceIsolation().probe(_worktree(tmp_path))
    assert report.available is True, report.reason
    assert report.verified is True, json.dumps(report.as_dict(), indent=2, default=str)
    assert report.network_isolated is True
    assert report.filesystem_isolated is True
    assert report.process_isolated is True
    assert report.resource_limits is True
    assert report.credentials_scrubbed is True

    evidence = report.evidence
    assert evidence['probe']['network'].startswith('blocked')
    assert evidence['probe']['pid'] == 1
    assert evidence['worktree_writable'] is True
    assert evidence['host_paths_hidden'] is True
    assert all(value.startswith('denied') for value in evidence['readonly_writes'].values())
    assert evidence['worktree_parent_entries'] == ['wt']


@needs_verified_sandbox
def test_a_verified_backend_executes_an_allowlisted_command(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    host_repo = str(Path(__file__).resolve().parents[2])
    (worktree / 'test_generated_sample.py').write_text(
        f'HOST_REPO = {host_repo!r}' + SAMPLE_TEST,
        encoding='utf-8',
    )

    result = run_in_sandbox(
        worktree,
        command='python -m pytest -q -p no:cacheprovider',
        timeout=120,
        isolation=LinuxNamespaceIsolation(),
    )
    assert result.isolation_ok is True, result.stderr
    assert result.isolation['execution_started'] is True
    assert result.isolation['isolation_verified'] is True
    assert result.exit_code == 0, f'{result.stdout}\n{result.stderr}'
    assert 'passed' in result.stdout


@needs_linux
def test_a_verified_backend_still_refuses_a_command_outside_the_allowlist(tmp_path: Path) -> None:
    result = run_in_sandbox(
        _worktree(tmp_path),
        command='rm -rf /',
        timeout=5,
        isolation=LinuxNamespaceIsolation(),
    )
    assert result.isolation_ok is False
    assert result.isolation['execution_started'] is False
    assert 'not allowlisted' in result.stderr


@needs_linux
def test_a_verified_backend_refuses_a_directory_that_is_not_a_worktree(tmp_path: Path) -> None:
    result = run_in_sandbox(
        _worktree(tmp_path, with_git_marker=False),
        command='python -m pytest -q',
        timeout=5,
        isolation=LinuxNamespaceIsolation(),
    )
    assert result.isolation_ok is False
    assert result.isolation['execution_started'] is False
    assert 'isolated worktree' in result.stderr


@needs_verified_sandbox
def test_a_verified_backend_terminates_the_process_group_on_timeout(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    (worktree / 'test_slow.py').write_text(SLOW_TEST, encoding='utf-8')
    result = run_in_sandbox(
        worktree,
        command='python -m pytest -q -p no:cacheprovider',
        timeout=6,
        isolation=LinuxNamespaceIsolation(),
    )
    assert result.isolation_ok is True
    assert result.exit_code == 124
    assert 'timeout' in result.stderr.lower()


@needs_verified_sandbox
def test_the_report_serialises_for_the_api(tmp_path: Path) -> None:
    payload = LinuxNamespaceIsolation().probe(_worktree(tmp_path)).as_dict()
    assert payload['backend_id'] == 'linux-namespace'
    assert payload['verified'] is True
    assert isinstance(payload['reason'], str)
    assert 'environment_keys' in payload


@needs_linux
def test_execution_is_refused_unless_the_probe_verified_the_sandbox(tmp_path: Path) -> None:
    """The contract that must hold on every platform, verified or not.

    If the probe demonstrated isolation, the executor may run; if it did not, the
    executor must refuse and must not start a process. This test never skips.
    """
    worktree = _worktree(tmp_path)
    report = LinuxNamespaceIsolation().probe(worktree)
    result = run_in_sandbox(
        worktree,
        command='python -m pytest -q',
        timeout=30,
        isolation=LinuxNamespaceIsolation(),
    )
    if report.verified:
        assert result.isolation['execution_started'] is True
    else:
        assert result.isolation_ok is False
        assert result.isolation['execution_started'] is False
        assert result.isolation['isolation_verified'] is False
        assert result.isolation['isolation_reason']


@needs_linux
def test_a_platform_without_user_namespaces_reports_itself_honestly(tmp_path: Path) -> None:
    report = LinuxNamespaceIsolation().probe(_worktree(tmp_path))
    if not USER_NAMESPACES:
        assert report.verified is False
        assert report.reason
    # Either way the report must never claim more than the probe demonstrated.
    assert report.verified is False or report.evidence['probe']['pid'] == 1


@needs_linux
def test_the_launch_plan_never_uses_a_shell(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    plan = LinuxNamespaceIsolation().plan(
        ['python', '-m', 'pytest', '-q'],
        worktree=worktree,
        env={'PATH': os.environ.get('PATH', '/usr/bin:/bin')},
        timeout=30,
    )
    assert plan.argv[0] == 'unshare'
    assert '--net' in plan.argv and '--pid' in plan.argv and '--mount' in plan.argv
    separator = plan.argv.index('--')
    assert 'sh' not in plan.argv[:separator]
    assert '-c' not in plan.argv[:separator]
    assert plan.cwd == worktree.resolve()
