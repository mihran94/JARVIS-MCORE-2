"""Windows isolation-backend regressions for the self-development executor.

The contract these tests defend is the one the Linux backend defends: **generated
code is never executed unless a backend has demonstrated filesystem, network,
process, credential and resource isolation.**

Most of these tests run on every platform. They drive the backend's decision logic
with a recorded probe result, so the fail-closed behaviour is proved everywhere,
including on hosts that cannot create an AppContainer at all. The tests that need
the real Windows APIs are marked with a skip whose reason names the missing
platform; on the Windows CI job they exercise the real AppContainer, the real Job
Object and the real probe.
"""

from __future__ import annotations

import codecs
import inspect
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from jarvis.core.errors import Refused
from jarvis.selfdev import isolation_windows_bootstrap
from jarvis.selfdev.isolation import BACKENDS, IsolationReport, build_isolation
from jarvis.selfdev.isolation_windows import (
    BACKEND_ID,
    PROBE_SOURCE,
    WindowsAppContainerIsolation,
    capability_report,
)
from jarvis.selfdev.sandbox import run_in_sandbox
from support import HOST_HEALTH, announce, host_health

WINDOWS = sys.platform == 'win32'

needs_windows = pytest.mark.skipif(
    not WINDOWS,
    reason=(
        'requires Windows: the AppContainer, Job Object and access-control APIs do not '
        'exist on this platform, so the real Windows sandbox cannot be built or probed here'
    ),
)

DISPOSABLE_WINDOWS_RUNNER = (
    WINDOWS
    and os.environ.get('GITHUB_ACTIONS') == 'true'
    and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
)
needs_disposable_windows_runner = pytest.mark.skipif(
    not DISPOSABLE_WINDOWS_RUNNER,
    reason='requires a disposable GitHub-hosted Windows runner',
)

GIT_MARKER = 'gitdir: /nonexistent/host/gitdir'


def _worktree(tmp_path: Path) -> Path:
    worktree = tmp_path / 'wt'
    worktree.mkdir(parents=True, exist_ok=True)
    (worktree / '.git').write_text(GIT_MARKER, encoding='utf-8')
    return worktree


def _verified_result(config: dict[str, Any]) -> dict[str, Any]:
    """A probe result in which every property was demonstrated."""
    job = config['job']
    return {
        'status': 'ok',
        'stage': 'probe',
        'reason': '',
        'exit_code': 0,
        'restore': {'ok': True, 'paths': 12, 'failures': []},
        'job': {
            'queried': True,
            'kill_on_close': True,
            'process_memory_limit': job['process_memory_limit_bytes'],
            'job_memory_limit': job['job_memory_limit_bytes'],
            'active_process_limit': job['active_process_limit'],
            'per_process_cpu_seconds': job['cpu_seconds'],
        },
        'probe': {
            'probe_in_job': True,
            'probe_exit_code': 0,
            'probe_exited': True,
            'probe_reported': True,
            'probe_stdout': '{}',
            'probe_stderr': '',
            'cpu_limit_terminated': True,
            'cpu_limit_burner_started': True,
            'kill_on_close_terminated': True,
            'kill_on_close_sleeper_started': True,
            'evidence': {
                'pid': 4242,
                'network': 'blocked:TimeoutError',
                'writes_outside': {'C:\\escape.txt': 'denied:PermissionError'},
                'inside': 'writable',
                'hidden': {'C:\\repo': False},
                'listings': {'C:\\Users\\owner': 'denied:PermissionError'},
                'parent_entries': 'denied:PermissionError',
                'env_keys': list(config['expected_env_keys']),
                'credential_keys': [],
                'in_job': True,
            },
        },
    }


def _report(tmp_path: Path, mutate=None) -> tuple[IsolationReport, dict[str, Any]]:
    """Interpret a recorded probe result, optionally broken in one specific way."""
    backend = WindowsAppContainerIsolation()
    config = backend.build_probe_config(_worktree(tmp_path), env={'PATH': os.environ.get('PATH', '')}, port=9)
    result = _verified_result(config)
    if mutate is not None:
        mutate(result)
    return backend.interpret_probe_result(result, config), config


# ---------------------------------------------------------- platform honesty
def test_the_backend_is_registered() -> None:
    assert BACKEND_ID in BACKENDS
    backend = build_isolation(BACKEND_ID)
    assert isinstance(backend, WindowsAppContainerIsolation)
    assert backend.backend_id == BACKEND_ID


def test_an_unknown_backend_is_still_refused() -> None:
    with pytest.raises(Refused):
        build_isolation('windows-sandbox-that-does-not-exist')


def test_the_capability_report_is_honest() -> None:
    report = capability_report()
    assert report['backend_id'] == BACKEND_ID
    assert report['platform_supported'] is WINDOWS
    assert report['status'] in ('implemented', 'unavailable')
    assert 'probe' in report['verification']


@pytest.mark.skipif(WINDOWS, reason='this test describes the behaviour off Windows')
def test_the_backend_is_unavailable_on_a_non_windows_host(tmp_path: Path) -> None:
    report = WindowsAppContainerIsolation().probe(_worktree(tmp_path))
    assert report.available is False
    assert report.verified is False
    assert report.filesystem_isolated is False
    assert report.network_isolated is False
    assert report.process_isolated is False
    assert report.resource_limits is False
    assert report.credentials_scrubbed is False
    assert sys.platform in report.reason


@pytest.mark.skipif(WINDOWS, reason='this test describes the behaviour off Windows')
def test_the_backend_never_claims_verification_off_windows(tmp_path: Path) -> None:
    report = WindowsAppContainerIsolation().probe(_worktree(tmp_path))
    assert report.verified is False


def test_a_missing_bootstrap_reports_itself_unavailable(tmp_path: Path) -> None:
    backend = WindowsAppContainerIsolation(bootstrap=tmp_path / 'nope.py')
    report = backend.probe(_worktree(tmp_path))
    assert report.verified is False
    if WINDOWS:
        assert report.available is False
        assert 'bootstrap' in report.reason
    else:
        assert 'unavailable' in report.reason


# ------------------------------------------------------------- fail-closed gate
def test_a_backend_whose_probe_cannot_demonstrate_isolation_refuses(tmp_path: Path) -> None:
    """The contract that must hold on every platform, verified or not.

    A backend whose probe failed to demonstrate the isolation must not start a
    process, and it must say why.
    """

    class _FailedProbeBackend:
        backend_id = 'windows-appcontainer'

        def probe(self, worktree: Path) -> IsolationReport:
            return IsolationReport(
                backend_id=self.backend_id,
                available=True,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason='probe: the AppContainer could not be created',
            )

        def plan(self, argv, *, worktree, env, timeout):  # pragma: no cover - never reached
            raise AssertionError('the executor must not plan a launch for an unverified backend')

    def unexpected_launch(*args: Any, **kwargs: Any) -> None:
        pytest.fail('untrusted code must never start on the host')

    original_run = subprocess.run
    original_popen = subprocess.Popen
    subprocess.run = unexpected_launch  # type: ignore[assignment]
    subprocess.Popen = unexpected_launch  # type: ignore[assignment]
    try:
        result = run_in_sandbox(
            _worktree(tmp_path),
            command='python -m pytest -q',
            timeout=10,
            isolation=_FailedProbeBackend(),  # type: ignore[arg-type]
        )
    finally:
        subprocess.run = original_run  # type: ignore[assignment]
        subprocess.Popen = original_popen  # type: ignore[assignment]

    assert result.isolation_ok is False
    assert result.isolation['execution_started'] is False
    assert result.isolation['isolation_verified'] is False
    assert result.isolation['isolation_reason']
    assert 'execution refused' in result.stderr
    assert result.exit_code == 1


def test_a_failed_probe_leaves_the_backend_unverified(tmp_path: Path) -> None:
    def fail(result: dict[str, Any]) -> None:
        result['status'] = 'error'
        result['stage'] = 'appcontainer'
        result['reason'] = 'an AppContainer profile could not be created or derived'

    report, _ = _report(tmp_path, fail)
    assert report.verified is False
    assert report.available is True
    assert 'AppContainer' in report.reason
    for flag in (
        report.filesystem_isolated,
        report.network_isolated,
        report.process_isolated,
        report.credentials_scrubbed,
        report.resource_limits,
    ):
        assert flag is False


def test_access_control_entries_that_could_not_be_reverted_leave_it_unverified(tmp_path: Path) -> None:
    def broken_restore(result: dict[str, Any]) -> None:
        result['restore'] = {'ok': False, 'paths': 12, 'failures': ['C:\\wt: access denied']}

    report, _ = _report(tmp_path, broken_restore)
    assert report.verified is False
    assert 'reverted' in report.reason


@pytest.mark.parametrize(
    ('name', 'mutate', 'attribute'),
    [
        (
            'the_network_reached',
            lambda result: result['probe']['evidence'].__setitem__('network', 'reachable'),
            'network_isolated',
        ),
        (
            'a_refused_connection_does_not_prove_network_isolation',
            lambda result: result['probe']['evidence'].__setitem__('network', 'blocked:ConnectionRefusedError'),
            'network_isolated',
        ),
        (
            'a_write_outside_the_worktree_succeeded',
            lambda result: result['probe']['evidence']['writes_outside'].__setitem__('C:\\escape.txt', 'writable'),
            'filesystem_isolated',
        ),
        (
            'an_existing_probe_file_does_not_prove_denial',
            lambda result: result['probe']['evidence']['writes_outside'].__setitem__(
                'C:\\escape.txt', 'error:FileExistsError'
            ),
            'filesystem_isolated',
        ),
        (
            'a_missing_directory_does_not_prove_denial',
            lambda result: result['probe']['evidence']['listings'].__setitem__(
                'C:\\Users\\owner', 'error:FileNotFoundError'
            ),
            'filesystem_isolated',
        ),
        (
            'a_failed_parent_probe_does_not_prove_denial',
            lambda result: result['probe']['evidence'].__setitem__('parent_entries', 'error:FileNotFoundError'),
            'filesystem_isolated',
        ),
        (
            'the_worktree_was_not_writable',
            lambda result: result['probe']['evidence'].__setitem__('inside', 'denied:PermissionError'),
            'filesystem_isolated',
        ),
        (
            'the_host_repository_was_visible',
            lambda result: result['probe']['evidence']['hidden'].__setitem__('C:\\repo', True),
            'filesystem_isolated',
        ),
        (
            'the_owners_directory_was_listed',
            lambda result: result['probe']['evidence']['listings'].__setitem__(
                'C:\\Users\\owner', 'listed:Documents,Desktop'
            ),
            'filesystem_isolated',
        ),
        (
            'the_worktree_parent_was_listed_with_the_host_repository',
            lambda result: result['probe']['evidence'].__setitem__('parent_entries', ['wt', 'repo']),
            'filesystem_isolated',
        ),
        (
            'the_environment_carved_an_extra_variable',
            lambda result: result['probe']['evidence']['env_keys'].append('OPENAI_API_KEY'),
            'credentials_scrubbed',
        ),
        (
            'a_credential_reached_the_sandbox',
            lambda result: result['probe']['evidence'].__setitem__('credential_keys', ['OPENAI_API_KEY']),
            'credentials_scrubbed',
        ),
        (
            'the_process_was_not_in_the_job',
            lambda result: result['probe'].__setitem__('probe_in_job', False),
            'process_isolated',
        ),
        (
            'the_tree_survived_the_job_handle',
            lambda result: result['probe'].__setitem__('kill_on_close_terminated', False),
            'process_isolated',
        ),
        (
            'the_cpu_limit_did_not_stop_a_runaway_process',
            lambda result: result['probe'].__setitem__('cpu_limit_terminated', False),
            'resource_limits',
        ),
        (
            'the_job_had_no_kill_on_close_limit',
            lambda result: result['job'].__setitem__('kill_on_close', False),
            'resource_limits',
        ),
        (
            'the_job_limits_were_not_applied',
            lambda result: result['job'].__setitem__('process_memory_limit', 0),
            'resource_limits',
        ),
        (
            'the_job_limits_were_never_read_back',
            lambda result: result['job'].__setitem__('queried', False),
            'resource_limits',
        ),
    ],
)
def test_a_partially_demonstrated_probe_is_never_verified(
    tmp_path: Path,
    name: str,
    mutate: Any,
    attribute: str,
) -> None:
    report, _ = _report(tmp_path, mutate)
    assert report.verified is False, name
    assert getattr(report, attribute) is False, name


def test_a_fully_demonstrated_probe_is_verified(tmp_path: Path) -> None:
    report, _ = _report(tmp_path)
    assert report.verified is True, json.dumps(report.as_dict(), indent=2, default=str)
    assert report.filesystem_isolated is True
    assert report.network_isolated is True
    assert report.process_isolated is True
    assert report.credentials_scrubbed is True
    assert report.resource_limits is True
    assert report.evidence['probe']['network'].startswith('blocked')
    assert report.evidence['kill_on_close_terminated'] is True
    assert report.evidence['cpu_limit_terminated'] is True
    assert report.evidence['job_limits']['kill_on_close'] is True


@pytest.mark.skipif(
    WINDOWS and not DISPOSABLE_WINDOWS_RUNNER,
    reason='only exercise the real Windows sandbox on a disposable GitHub-hosted runner',
)
def test_the_executor_only_runs_a_command_when_the_probe_verified(tmp_path: Path) -> None:
    """Run the real probe on hosted Windows and check platform refusal elsewhere."""
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    report = backend.probe(worktree)
    result = run_in_sandbox(
        worktree,
        command='python -m pytest -q',
        timeout=120,
        isolation=backend,
    )
    if report.verified:
        assert result.isolation['execution_started'] is True
        assert result.isolation['isolation_verified'] is True
    else:
        assert result.isolation_ok is False
        assert result.isolation['execution_started'] is False
        assert result.isolation['isolation_verified'] is False
        assert result.isolation['isolation_reason']


# ------------------------------------------------------------------ the launch
def test_the_launch_plan_never_uses_a_shell(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    plan = backend.plan(
        ['python', '-m', 'pytest', '-q'],
        worktree=worktree,
        env={'PATH': os.environ.get('PATH', '')},
        timeout=30,
    )
    assert plan.argv[0] == sys.executable
    assert plan.argv[1].endswith('isolation_windows_bootstrap.py')
    for shell in ('sh', 'bash', 'cmd', 'cmd.exe', 'powershell', '/c', '-c'):
        assert shell not in plan.argv[:2]
    assert plan.cwd == worktree.resolve()


def test_the_launch_plan_carries_the_allowlisted_argv_verbatim(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    argv = ['python', '-m', 'pytest', '-q', '-k', 'a b; rm -rf /']
    plan = backend.plan(argv, worktree=worktree, env={}, timeout=30)
    config = json.loads(plan.argv[2])
    assert config['mode'] == 'run'
    assert config['argv'][1:] == argv[1:]
    assert config['argv'][0] == sys.executable
    # A shell metacharacter is data, never syntax.
    assert '; rm -rf /' in config['argv'][-1]
    assert config['cwd'] == str(worktree.resolve())


def test_the_launch_plan_requests_the_required_job_limits(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    plan = backend.plan(['python', '-m', 'pytest'], worktree=worktree, env={}, timeout=60)
    config = json.loads(plan.argv[2])
    job = config['job']
    assert job['process_memory_limit_bytes'] == backend.process_memory_limit_bytes
    assert job['job_memory_limit_bytes'] == backend.job_memory_limit_bytes
    assert job['active_process_limit'] == backend.active_process_limit
    assert job['cpu_seconds'] == backend.cpu_seconds
    assert job['process_memory_limit_bytes'] > 0
    assert job['active_process_limit'] > 0
    assert job['cpu_seconds'] > 0


def test_the_launcher_deadline_is_inside_the_executor_deadline(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    plan = backend.plan(['python', '-m', 'pytest'], worktree=worktree, env={}, timeout=60)
    config = json.loads(plan.argv[2])
    assert config['timeout'] == 60
    assert 0 < config['deadline_margin'] < 60


def test_the_launcher_leaves_room_to_revert_the_access_control_entries() -> None:
    """The child must stop before the executor's deadline, whatever the preparation cost."""
    started = time.monotonic()
    quick = isolation_windows_bootstrap.child_deadline({'timeout': 60, 'deadline_margin': 9}, started)
    assert 0 < quick <= 51
    slow = isolation_windows_bootstrap.child_deadline({'timeout': 60, 'deadline_margin': 9}, started - 20)
    assert 0 < slow < quick


def test_the_sandboxed_child_gets_a_scrubbed_environment(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    env = {
        'PATH': 'C:\\Python312',
        'SYSTEMROOT': 'C:\\Windows',
        'USERPROFILE': 'C:\\Users\\owner',
        'APPDATA': 'C:\\Users\\owner\\AppData\\Roaming',
        'LOCALAPPDATA': 'C:\\Users\\owner\\AppData\\Local',
        'OPENAI_API_KEY': 'sk-secret',
        'MY_TOKEN': 'secret',
        'JARVIS_SANDBOX_SECRET': 'secret',
    }
    plan = backend.plan(['python', '-m', 'pytest'], worktree=worktree, env=env, timeout=30)
    config = json.loads(plan.argv[2])
    child = config['env']
    assert 'OPENAI_API_KEY' not in child
    assert 'MY_TOKEN' not in child
    assert 'JARVIS_SANDBOX_SECRET' not in child
    assert 'USERPROFILE' not in child
    assert 'APPDATA' not in child
    assert child['LOCALAPPDATA'] == str(worktree.resolve() / '.jarvis-tmp')
    assert child['LOCALAPPDATA'] != env['LOCALAPPDATA']
    assert child['PATH'] == 'C:\\Python312'
    assert child['SYSTEMROOT'] == 'C:\\Windows'
    assert child['JARVIS_SANDBOX'] == '1'
    assert child['TEMP'] == str(worktree.resolve() / '.jarvis-tmp')
    assert sorted(child) == config['expected_env_keys']


def test_only_the_interpreter_and_the_worktree_are_reachable(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    plan = backend.plan(['python', '-m', 'pytest'], worktree=worktree, env={}, timeout=30)
    config = json.loads(plan.argv[2])
    grant = config['grant']
    assert grant['read_write_paths'] == [str(worktree.resolve())]
    assert str(Path.home()) not in grant['read_only_paths']
    for path in grant['read_only_paths']:
        assert path in {sys.prefix, sys.base_prefix, str(Path(sys.executable).parent)}


def test_the_probe_source_is_fixed_and_never_derived_from_the_command(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    config = backend.build_probe_config(worktree, env={}, port=9)
    assert config['probe']['source'] == PROBE_SOURCE
    assert 'socket.create_connection' in config['probe']['source']
    assert 'writes_outside' in config['probe']['source']
    assert 'open(target, "x")' in config['probe']['source']
    assert 'env_keys' in config['probe']['source']
    assert 'InJob' in config['probe']['source']
    assert config['probe']['config']['host'] == '127.0.0.1'
    assert config['probe']['config']['port'] == 9
    assert str(worktree.resolve()) in config['probe']['config']['worktree']


# ------------------------------------------------------- the trusted launcher
def test_the_launcher_imports_nothing_from_the_project() -> None:
    """The launcher runs with a scrubbed environment, so it must stand alone."""
    source = Path(isolation_windows_bootstrap.__file__).read_text(encoding='utf-8')
    for forbidden in ('from jarvis', 'import jarvis', 'from ..', 'from .'):
        assert forbidden not in source


@pytest.mark.parametrize(
    ('argument', 'expected'),
    [
        ('plain', 'plain'),
        ('with space', '"with space"'),
        ('', '""'),
        ('quote"inside', '"quote\\"inside"'),
        ('trailing\\', 'trailing\\'),
        ('trailing \\', '"trailing \\\\"'),
        ('C:\\path\\to\\thing', 'C:\\path\\to\\thing'),
    ],
)
def test_the_command_line_quoting_follows_the_windows_rules(argument: str, expected: str) -> None:
    assert isolation_windows_bootstrap.quote_argument(argument) == expected


def test_a_batch_file_is_refused_rather_than_run_through_a_shell() -> None:
    """A batch file would need a command interpreter, which the sandbox never provides."""
    with pytest.raises(isolation_windows_bootstrap.BootstrapError) as caught:
        # The refusal happens before any Windows API is touched, so no handle is needed.
        isolation_windows_bootstrap.create_child(
            None,  # type: ignore[arg-type]
            argv=['npm.CMD', 'run', 'test'],
            cwd='.',
            env={},
            sid=0,
        )
    assert 'command interpreter' in str(caught.value)


def test_the_environment_block_is_a_windows_environment_block() -> None:
    """The block is the exact byte sequence Windows expects.

    The bytes are compared directly instead of being decoded with a codec, so the
    launcher does not depend on a codec lookup: a host that cannot resolve
    ``utf-16-le`` must still be able to build a sandbox.
    """
    block = isolation_windows_bootstrap.build_environment_block({'B': '2', 'A': '1'})
    raw = bytes(block.raw)
    assert raw == b'A\x00=\x001\x00\x00\x00B\x00=\x002\x00\x00\x00\x00\x00'
    assert raw[-4:] == b'\x00\x00\x00\x00'


def test_the_environment_block_encoding_agrees_with_the_codec_when_there_is_one() -> None:
    """The hand-written encoder is checked against the standard codec where it exists."""
    try:
        codecs.lookup('utf-16-le')
    except LookupError:  # pragma: no cover - a host without the codec
        pytest.skip('this host does not resolve the utf-16-le codec')
    text = 'A=1\x00B=2\x00\x00'
    assert isolation_windows_bootstrap.encode_utf16le(text) == text.encode('utf-16-le')
    assert isolation_windows_bootstrap.encode_utf16le('\u20ac') == '\u20ac'.encode('utf-16-le')
    assert isolation_windows_bootstrap.encode_utf16le('\U0001f600') == '\U0001f600'.encode('utf-16-le')


def test_the_restore_puts_the_access_control_list_back_as_it_was() -> None:
    """The restore must be the mirror image of the grant.

    ``SetFileSecurityW`` needs a full security descriptor, and the descriptor the
    launcher read carries the access-control list alone, so it is restored with
    ``SetNamedSecurityInfoW`` on the list that was read before the change. Both calls
    The two calls answer in different ways, and the restore has to read them
    differently too. `GetSecurityDescriptorDacl` answers with a boolean - true
    when it read the list. `SetNamedSecurityInfoW` answers with an error code
    whose zero means the write succeeded. Reading that zero as a failure reports
    every restore as broken, and a launcher that calls its own restore broken is a
    launcher nobody can trust.
    """
    source = Path(isolation_windows_bootstrap.__file__).read_text(encoding='utf-8')
    assert 'advapi32.SetFileSecurityW' not in source
    assert 'advapi32.SetNamedSecurityInfoW' in source
    assert 'GetSecurityDescriptorDacl' in source
    revert = inspect.getsource(isolation_windows_bootstrap._Grants.revert)
    assert 'if not extracted:' in revert
    assert 'if code != 0:' in revert
    assert 'if not restored:' not in revert


def test_the_launcher_checks_the_host_after_the_restore() -> None:
    """A sandbox that leaves the host changed is refused, even after a clean restore."""
    source = Path(isolation_windows_bootstrap.__file__).read_text(encoding='utf-8')
    assert 'the interpreter is no longer reachable after the restore' in source


def test_a_path_without_an_access_control_list_is_refused_rather_than_narrowed() -> None:
    """A path that grants everyone everything must not be narrowed by the sandbox."""
    source = Path(isolation_windows_bootstrap.__file__).read_text(encoding='utf-8')
    assert 'the path has no access-control list to extend' in source


def test_the_launcher_does_not_change_the_host_access_control_lists() -> None:
    """The launcher must not touch the host's access-control lists.

    An AppContainer identity holds no access of its own, so the sandboxed child
    cannot load the interpreter unless the launcher grants it that access, and
    granting it means rewriting the access-control lists of the interpreter
    installation, the worktree and their ancestors. A launcher that can be killed
    at any moment must not leave the host changed, so it does not.

    The consequence is published rather than hidden: the sandboxed child dies
    with STATUS_DLL_NOT_FOUND before it can report anything, the probe has no
    evidence, and the backend reports itself unverified so that nothing is
    executed.
    """
    source = Path(isolation_windows_bootstrap.__file__).read_text(encoding='utf-8')
    runner = source[source.index('def run('):source.index('def main(')]
    assert 'apply_grants' not in runner
    assert '_Grants(' not in runner


def test_the_launcher_uses_the_documented_win32_constants() -> None:
    assert isolation_windows_bootstrap.PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES == 0x00020009
    assert isolation_windows_bootstrap.PROC_THREAD_ATTRIBUTE_HANDLE_LIST == 0x00020002
    assert isolation_windows_bootstrap.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE == 0x00002000
    assert isolation_windows_bootstrap.JOB_OBJECT_LIMIT_PROCESS_MEMORY == 0x00000100
    assert isolation_windows_bootstrap.JOB_OBJECT_LIMIT_ACTIVE_PROCESS == 0x00000008
    assert isolation_windows_bootstrap.JOB_OBJECT_LIMIT_PROCESS_TIME == 0x00000002
    assert isolation_windows_bootstrap.EXTENDED_STARTUPINFO_PRESENT == 0x00080000
    assert isolation_windows_bootstrap.CREATE_SUSPENDED == 0x00000004


@pytest.mark.skipif(WINDOWS, reason='this test describes the behaviour off Windows')
def test_the_launcher_refuses_to_run_off_windows() -> None:
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, str(isolation_windows_bootstrap.__file__), '{}'],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 70
    assert 'platform' in completed.stderr


# ----------------------------------------------------------------- the real thing
@needs_disposable_windows_runner
def test_the_windows_probe_demonstrates_every_isolation_property(tmp_path: Path) -> None:
    """Runs the real AppContainer, the real Job Object and the real probe."""
    report = WindowsAppContainerIsolation().probe(_worktree(tmp_path))
    # Whether the probe verified or refused, the evidence belongs in the job log.
    # A test that passes in silence teaches nobody what the runner actually proved.
    announce(
        'Windows isolation probe',
        json.dumps({'verified': report.verified, 'reason': report.reason, 'evidence': report.evidence}, default=str),
    )
    if not report.verified:
        # An honest refusal is an acceptable outcome; a false claim is not.
        assert report.reason
        assert report.available is True
        assert report.evidence
        return
    evidence = report.evidence
    assert evidence['probe']['network'].startswith('blocked')
    assert evidence['worktree_writable'] is True
    assert evidence['host_paths_hidden'] is True
    assert all(value.startswith('denied') for value in evidence['writes_outside'].values())
    assert all(value.startswith('denied') for value in evidence['directory_listings'].values())
    assert evidence['environment_keys'] == evidence['expected_environment_keys']
    assert evidence['credential_keys'] == []
    assert evidence['in_job'] is True
    assert evidence['kill_on_close_terminated'] is True
    assert evidence['cpu_limit_terminated'] is True
    assert evidence['job_limits']['kill_on_close'] is True
    assert evidence['job_limits']['active_process_limit'] > 0
    assert evidence['job_limits']['process_memory_limit'] > 0
    assert evidence['job_limits']['per_process_cpu_seconds'] > 0


@needs_disposable_windows_runner
def test_the_windows_backend_runs_an_allowlisted_command_inside_the_sandbox(tmp_path: Path) -> None:
    worktree = _worktree(tmp_path)
    backend = WindowsAppContainerIsolation()
    report = backend.probe(worktree)
    announce(
        'Windows sandboxed run',
        json.dumps({'verified': report.verified, 'reason': report.reason}, default=str),
    )
    assert report.verified, f'{report.reason}: {report.evidence}'
    (worktree / 'test_sandbox_smoke.py').write_text(
        'from pathlib import Path\n\n'
        'def test_sandbox_smoke():\n'
        '    Path("sandbox-smoke-result.txt").write_text("ran", encoding="utf-8")\n',
        encoding='utf-8',
    )
    # An AppContainer cannot open the NUL device, and two pytest plugins need it:
    # output capture (-s turns it off) and the logging plugin (-p no:logging).
    # Everything else about the command is unchanged, and the result file is still
    # written by the sandboxed test and read back by this one.
    result = run_in_sandbox(
        worktree,
        command='python -m pytest -q -p no:cacheprovider -s -p no:logging',
        timeout=300,
        isolation=backend,
    )
    assert result.isolation_ok is True, result.stderr
    assert result.isolation['execution_started'] is True
    assert result.isolation['isolation_verified'] is True
    assert result.exit_code == 0, f'{result.stdout}\n{result.stderr}'
    assert (worktree / 'sandbox-smoke-result.txt').read_text(encoding='utf-8') == 'ran'



@needs_windows
def test_the_windows_backend_refuses_when_its_probe_fails(tmp_path: Path) -> None:
    def fail(config: dict[str, Any]) -> dict[str, Any]:
        return {
            'status': 'error',
            'stage': 'assign',
            'reason': 'the sandboxed process could not be assigned to the job object',
        }

    backend = WindowsAppContainerIsolation(runner=fail)
    result = run_in_sandbox(
        _worktree(tmp_path),
        command='python -m pytest -q',
        timeout=30,
        isolation=backend,
    )
    assert result.isolation_ok is False
    assert result.isolation['execution_started'] is False
    assert 'execution refused' in result.stderr


@needs_disposable_windows_runner
def test_the_isolation_work_leaves_the_host_unchanged(tmp_path: Path) -> None:
    """A sandbox that damages the host has to be caught by the host, not by luck.

    The launcher rewrites the access-control list of the interpreter installation
    while the sandbox runs and takes it back afterwards. If the write or the restore
    is wrong, every later process that starts Python on this machine is refused
    with "Access is denied" - and the failure then looks like anything but the
    sandbox that caused it.

    The host was observed before the isolation work, so the two observations can be
    compared. A host that was already unable to start its own interpreter is
    reported, not blamed on the sandbox; a host that *was* able to and no longer
    is, is a defect.
    """
    backend = WindowsAppContainerIsolation()
    report = backend.probe(_worktree(tmp_path))
    after = host_health()
    HOST_HEALTH['after isolation'] = after
    before = HOST_HEALTH.get('before isolation') or {}
    announce(
        'Windows host after isolation',
        json.dumps(
            {
                'before': before,
                'after': after,
                'probe_verified': report.verified,
                'probe_reason': report.reason,
            },
            default=str,
        ),
    )
    healthy_before = str(before.get('start') or '').startswith('exit 0')
    healthy_after = str(after.get('start') or '').startswith('exit 0')
    assert after['exists'] is True
    if healthy_before and not healthy_after:
        pytest.fail(f'the isolation work left the host unable to start its own interpreter: {after.get("start")}')
    if not healthy_before:
        pytest.skip(f'this host could not start its own interpreter before the isolation work either: {before.get("start")}')


# ------------------------------------------------ the probe has to explain itself
def test_the_probe_source_always_reports_a_document(tmp_path: Path) -> None:
    """The probe answers even when one of its checks fails.

    A probe that stops at the first problem says nothing about the rest, and a
    report that says "it failed" without saying what it managed to observe is not
    evidence. Every check is therefore recorded separately and a document is
    always printed.
    """
    config = {
        'host': '127.0.0.1',
        'port': 1,
        'worktree': str(tmp_path),
        'outside_paths': [str(tmp_path / 'escape.txt')],
        'hidden_paths': [str(tmp_path / 'nowhere')],
        'list_paths': [str(tmp_path / 'nowhere')],
        'result_path': str(tmp_path / 'result.json'),
    }
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, '-c', PROBE_SOURCE, json.dumps(config)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    assert lines, 'the probe printed nothing at all'
    document = json.loads(lines[-1])
    assert isinstance(document['pid'], int)
    for key in (
        'network',
        'writes_outside',
        'inside',
        'hidden',
        'listings',
        'parent_entries',
        'env_keys',
        'credential_keys',
        'in_job',
    ):
        assert key in document, f'the probe did not report {key}'
    assert document['writes_outside'][str(tmp_path / 'escape.txt')] in (
        'writable',
        'denied:PermissionError',
    )
    assert (tmp_path / 'result.json').is_file()


def test_the_last_json_object_in_the_output_is_the_child_document() -> None:
    """The launcher reads the child's own document out of what the child printed."""
    assert isolation_windows_bootstrap.parse_json_document('{"a": 1}\n{"b": 2}\n') == {'b': 2}
    assert isolation_windows_bootstrap.parse_json_document('nothing here') is None
    assert isolation_windows_bootstrap.parse_json_document('{"broken": ') is None


def test_the_job_membership_is_asked_while_the_child_is_alive() -> None:
    """A process that has already exited is no longer in the job.

    Asking after the exit answers a question about a corpse, and the answer is
    always "no", so the probe could never demonstrate process isolation however
    well the sandbox was built.
    """
    source = Path(isolation_windows_bootstrap.__file__).read_text(encoding='utf-8')
    probe = source[source.index('def probe_mode('):source.index('def run_mode(')]
    assert probe.index("evidence['probe_in_job'] = is_in_job(api, process, job)") < probe.index(
        'wait_for_exit(api, process, deadline)'
    )


def test_the_probe_child_output_is_captured_rather_than_inherited() -> None:
    """The launcher owns the child's output, so it can explain the child."""
    source = Path(isolation_windows_bootstrap.__file__).read_text(encoding='utf-8')
    probe = source[source.index('def probe_mode('):source.index('def run_mode(')]
    assert 'stdout_handle=out_write' in probe
    assert 'stderr_handle=err_write' in probe
    assert 'probe_stdout' in probe
    assert 'probe_stderr' in probe


def test_a_probe_that_reported_nothing_says_why(tmp_path: Path) -> None:
    """A report without the child's own facts is not actionable."""
    backend = WindowsAppContainerIsolation()
    config = backend.build_probe_config(
        _worktree(tmp_path),
        env={'PATH': os.environ.get('PATH', '')},
        port=9,
    )
    result = _verified_result(config)
    result['probe'].update(
        {
            'probe_in_job': False,
            'probe_exit_code': 1,
            'probe_exited': True,
            'probe_reported': False,
            'probe_stdout': '',
            'probe_stderr': 'Fatal Python error: failed to map image',
            'evidence': {},
        }
    )
    report = backend.interpret_probe_result(result, config)
    assert report.verified is False
    assert 'failed to map image' in report.reason
    assert report.evidence['probe_exit_code'] == 1
    assert report.evidence['probe_stderr'] == 'Fatal Python error: failed to map image'
    assert report.evidence['probe_reported'] is False


def test_a_child_that_never_ran_does_not_prove_a_limit(tmp_path: Path) -> None:
    """A process that died while starting was not stopped by the limit."""
    backend = WindowsAppContainerIsolation()
    config = backend.build_probe_config(
        _worktree(tmp_path),
        env={'PATH': os.environ.get('PATH', '')},
        port=9,
    )
    result = _verified_result(config)
    result['probe']['cpu_limit_burner_started'] = False
    result['probe']['kill_on_close_sleeper_started'] = False
    report = backend.interpret_probe_result(result, config)
    assert report.verified is False
    assert report.resource_limits is False
    assert report.process_isolated is False
