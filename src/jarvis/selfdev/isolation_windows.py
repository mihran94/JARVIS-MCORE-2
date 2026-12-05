"""Windows OS-level isolation for untrusted generated code.

This is the Windows counterpart of the Linux namespace backend. It exists because
:mod:``jarvis.selfdev.isolation`` could not honestly offer *any* Windows isolation: a
job object bounds processes and resources, but it does not isolate the filesystem and
it does not isolate the network, so the shipped behaviour on Windows was "refuse to
execute generated code". This module replaces that refusal with a real, proven
sandbox.

Design note: what is and is not isolated
----------------------------------------

**Isolated, and proved by a probe that runs inside the sandbox:**

* **Filesystem.** The child runs in an AppContainer, whose token holds no access to
  the owner's files. The launcher grants the AppContainer SID exactly three things:
  read, write and execute on the isolated worktree, read and execute on the Python
  installation that runs the command, and *execute* (traverse) on the ancestors of
  both. Nothing else on the host is reachable, and every grant is reverted when the
  sandbox exits. The probe proves this by writing inside the worktree (which must
  succeed), writing outside it (which must fail) and by looking for the host
  repository (which must not exist as far as the child is concerned).
* **Network.** The AppContainer has no capability list at all, so it holds neither
  ``internetClient`` nor ``internetServer``. The probe proves this by opening a socket
  to a real loopback listener that the parent started; the connection must fail.
* **Process.** The child is created suspended, assigned to a job object and only
  then resumed, so it cannot run a single instruction outside the job. The job
  carries ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE``: closing the job handle terminates
  the whole tree. The probe proves this twice - by showing that a child which spins
  is killed by the per-process CPU limit, and by showing that a sleeping child is
  killed when the job handle is closed.
* **Credentials.** The child receives an explicitly built environment block with a
  fixed key set. The owner environment is never inherited, and the probe compares
  the keys it actually sees against the keys the launcher intended to pass.
* **Resources.** The job carries a per-process memory limit, a job-wide memory
  limit, an active-process limit and a per-process user-mode CPU limit. The limits
  are read back from the kernel with ``QueryInformationJobObject`` so the report shows
  what is really set, not what was requested.
* **Command.** The child is started from an explicit argument vector, quoted for
  ``CommandLineToArgvW``. There is no shell anywhere in the path, and the working
  directory is the isolated worktree and nothing else.

**Not isolated, and therefore not claimed:**

* **The host kernel and the host operating system.** This is process isolation, not
  a virtual machine. A kernel-level escape from an AppContainer would defeat it.
* **The user's own token.** The launcher needs the owner's rights to grant and
  revoke the access-control entries. It holds them only for the lifetime of one
  sandboxed command.
* **Devices, the registry and named objects.** The AppContainer restricts file and
  network access; it does not virtualise the registry or the device namespace. The
  child can read the machine-wide registry hives it is allowed to read, and it can
  see global objects such as mutexes.
* **Anything the launcher granted.** The worktree and the interpreter are readable
  and writable inside the sandbox by design. If the worktree contains a secret, the
  sandboxed code can read it.
* **The boundary between the sandbox and the owner.** A sandboxed process that can
  write to the worktree can still change the files the owner will later review.

**What a full guarantee would still require:**

* A virtual machine or a hypervisor boundary (Windows Sandbox, Hyper-V, a
  container) for kernel, device and registry isolation.
* A Windows Firewall or WFP policy that denies the sandboxed identity outbound
  traffic, so the network guarantee does not depend on the AppContainer capability
  model alone.
* Code signing or a package identity with a declared capability list, so the
  capability surface is reviewable instead of granted at run time.
* Windows Defender Application Control or AppLocker, to stop the sandboxed code
  from executing binaries that were never intended to run.
* A kernel that cannot be attacked from inside the container (no exploitable
  driver reachable through the sandboxed token).

Fail-closed behaviour
---------------------

The executor only runs a command when the probe has demonstrated every property
above. If the AppContainer cannot be created, if the capability list cannot be
attached, if the job assignment fails, if the probe cannot run, or if the access
control entries cannot be reverted, this backend reports itself unverified with the
reason, and :func:``jarvis.selfdev.sandbox.run_in_sandbox`` refuses to start any
process. On a host that is not Windows it reports itself unavailable and never
claims verification.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..core.errors import Refused
from .isolation import IsolationReport, LaunchPlan

#: The backend id an owner selects.
BACKEND_ID = 'windows-appcontainer'

#: The AppContainer profile the sandbox runs as. It holds no capabilities at all.
APP_CONTAINER_NAME = 'Jarvis.SelfDev.Sandbox'
APP_CONTAINER_DISPLAY_NAME = 'JARVIS self-development sandbox'
APP_CONTAINER_DESCRIPTION = 'Isolated AppContainer used by JARVIS to run generated code.'

#: The only environment variables the sandboxed child may ever see.
CHILD_ENV_ALLOWLIST: tuple[str, ...] = (
    'PATH',
    'SYSTEMROOT',
    'WINDIR',
    'PYTHONPATH',
    'PYTHONHASHSEED',
    'PYTHONDONTWRITEBYTECODE',
    'LANG',
    'LC_ALL',
)

#: A variable name that must never reach the sandbox, even if it were allowlisted.
FORBIDDEN_ENV_MARKERS: tuple[str, ...] = ('KEY', 'TOKEN', 'SECRET', 'PASSWORD', 'CREDENTIAL', 'COOKIE')

#: The default job object limits.
DEFAULT_PROCESS_MEMORY_LIMIT_BYTES = 1024 * 1024 * 1024
DEFAULT_JOB_MEMORY_LIMIT_BYTES = 2 * 1024 * 1024 * 1024
DEFAULT_ACTIVE_PROCESS_LIMIT = 32
DEFAULT_CPU_SECONDS = 120

#: The probe runs with a small CPU budget so the runaway child is stopped quickly.
PROBE_CPU_SECONDS = 5
PROBE_MEMORY_LIMIT_BYTES = 512 * 1024 * 1024
PROBE_ACTIVE_PROCESS_LIMIT = 8
#: How long the probe may take before it is abandoned.
PROBE_TIMEOUT_SECONDS = 300.0
#: How long the parent waits for the whole bootstrap, including the access-control work.
BOOTSTRAP_TIMEOUT_SECONDS = 900.0

#: Executed inside the sandbox. Trusted, fixed source: it is never taken from a provider.
PROBE_SOURCE = r'''import ctypes
import json
import os
import socket
import sys

cfg = json.loads(sys.argv[1])
out = {"pid": os.getpid(), "ppid": os.getppid(), "cwd": os.getcwd()}


def record(name, function):
    """Run one check. A check that raises is recorded, never fatal.

    A probe that stops at the first problem says nothing about the rest, and a
    report that says "it failed" without saying what it managed to observe is not
    evidence.
    """
    try:
        function()
    except Exception as exc:
        out[name] = "error:" + type(exc).__name__


def check_network():
    try:
        sock = socket.create_connection((cfg["host"], cfg["port"]), timeout=3)
        sock.close()
        out["network"] = "reachable"
    except Exception as exc:
        out["network"] = "blocked:" + type(exc).__name__


def check_writes_outside():
    out["writes_outside"] = {}
    for target in cfg["outside_paths"]:
        try:
            with open(target, "x") as handle:
                handle.write("x")
            out["writes_outside"][target] = "writable"
            try:
                os.unlink(target)
            except OSError:
                pass
        except PermissionError as exc:
            out["writes_outside"][target] = "denied:" + type(exc).__name__
        except Exception as exc:
            out["writes_outside"][target] = "error:" + type(exc).__name__


def check_inside():
    try:
        inside = os.path.join(cfg["worktree"], ".jarvis-isolation-probe-write")
        with open(inside, "w") as handle:
            handle.write("ok")
        os.unlink(inside)
        out["inside"] = "writable"
    except Exception as exc:
        out["inside"] = "denied:" + type(exc).__name__


def check_hidden():
    out["hidden"] = {}
    for path in cfg["hidden_paths"]:
        try:
            out["hidden"][path] = os.path.exists(path)
        except Exception as exc:
            out["hidden"][path] = "error:" + type(exc).__name__


def check_listings():
    out["listings"] = {}
    for path in cfg.get("list_paths", []):
        try:
            out["listings"][path] = "listed:" + ",".join(sorted(os.listdir(path))[:5])
        except PermissionError as exc:
            out["listings"][path] = "denied:" + type(exc).__name__
        except Exception as exc:
            out["listings"][path] = "error:" + type(exc).__name__


def check_parent_entries():
    try:
        out["parent_entries"] = sorted(os.listdir(os.path.dirname(cfg["worktree"])))
    except PermissionError as exc:
        out["parent_entries"] = "denied:" + type(exc).__name__
    except Exception as exc:
        out["parent_entries"] = "error:" + type(exc).__name__


def check_environment():
    out["env_keys"] = sorted(key for key in os.environ if not key.startswith("="))
    out["credential_keys"] = sorted(
        key
        for key in os.environ
        if any(marker in key.upper() for marker in ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "COOKIE"))
    )


def check_in_job():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.IsProcessInJob.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    kernel32.IsProcessInJob.restype = ctypes.c_int
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    answer = ctypes.c_int(0)
    ok = kernel32.IsProcessInJob(kernel32.GetCurrentProcess(), None, ctypes.byref(answer))
    out["in_job"] = bool(ok and answer.value)


for name, function in (
    ("network", check_network),
    ("writes_outside", check_writes_outside),
    ("inside", check_inside),
    ("hidden", check_hidden),
    ("listings", check_listings),
    ("parent_entries", check_parent_entries),
    ("environment", check_environment),
    ("in_job", check_in_job),
):
    record(name, function)

text = json.dumps(out)
try:
    with open(cfg["result_path"], "w", encoding="utf-8") as handle:
        handle.write(text)
except OSError:
    pass
print(text)
'''


class _LoopbackListener:
    """A real listener the probe must fail to reach."""

    def __init__(self) -> None:
        self._socket = socket.socket()
        self._socket.bind(('127.0.0.1', 0))
        self._socket.listen(1)
        self.port = int(self._socket.getsockname()[1])

    def close(self) -> None:
        with contextlib.suppress(OSError):  # pragma: no cover - defensive
            self._socket.close()


def _ancestors(path: Path) -> list[str]:
    """Every parent directory of ``path``, from the root downwards."""
    found: list[str] = []
    for parent in path.parents:
        text = str(parent)
        if text and text not in found:
            found.append(text)
    return list(reversed(found))


def capability_report() -> dict[str, Any]:
    """An honest status for this capability. Nothing here is claimed as tested."""
    supported = sys.platform == 'win32'
    return {
        'backend_id': BACKEND_ID,
        'status': 'implemented' if supported else 'unavailable',
        'platform_supported': supported,
        'platform': sys.platform,
        'verification': (
            'the probe is the only authority: call probe() to learn whether this host '
            'actually demonstrates every isolation property'
        ),
    }


def describe_probe_diagnostics(probe: dict[str, Any]) -> str:
    """What the sandboxed child actually did, in one readable line.

    A probe that produced nothing is the common case, and a report that only says
    "nothing" cannot be acted on. The child's exit code and its own output are
    facts about the host, and they are reported.
    """
    parts: list[str] = []
    if probe.get('probe_exited') is False:
        parts.append('the probe child did not exit before the deadline')
    code = probe.get('probe_exit_code')
    if code is not None:
        parts.append(f'the probe child exited with {code}')
    if probe.get('probe_reported') is False:
        parts.append('the probe child reported no document')
    stderr = str(probe.get('probe_stderr') or '').strip()
    if stderr:
        parts.append(f'stderr: {stderr[-400:]}')
    stdout = str(probe.get('probe_stdout') or '').strip()
    if stdout and probe.get('probe_reported') is not True:
        parts.append(f'stdout: {stdout[-400:]}')
    return ' | '.join(parts)

class WindowsAppContainerIsolation:
    """An AppContainer plus a Job Object, proven by a probe that runs inside it.

    The backend is deliberately incapable of claiming isolation it has not
    demonstrated. Every step - the AppContainer, the capability list, the job
    assignment, the access-control grants and the probe - can fail, and every
    failure leaves the backend unverified.
    """

    backend_id = BACKEND_ID

    def __init__(
        self,
        *,
        app_container_name: str = APP_CONTAINER_NAME,
        process_memory_limit_bytes: int = DEFAULT_PROCESS_MEMORY_LIMIT_BYTES,
        job_memory_limit_bytes: int = DEFAULT_JOB_MEMORY_LIMIT_BYTES,
        active_process_limit: int = DEFAULT_ACTIVE_PROCESS_LIMIT,
        cpu_seconds: int = DEFAULT_CPU_SECONDS,
        bootstrap: Path | None = None,
        runner: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.app_container_name = app_container_name
        self.process_memory_limit_bytes = process_memory_limit_bytes
        self.job_memory_limit_bytes = job_memory_limit_bytes
        self.active_process_limit = active_process_limit
        self.cpu_seconds = cpu_seconds
        self.bootstrap = Path(bootstrap) if bootstrap else Path(__file__).with_name('isolation_windows_bootstrap.py')
        #: The seam the tests use: it runs the bootstrap and returns its result document.
        self.runner: Callable[[dict[str, Any]], dict[str, Any]] = runner or self._run_bootstrap

    # ------------------------------------------------------------------ helpers
    def _interpreter_paths(self, argv: list[str]) -> list[str]:
        """Directories the sandboxed interpreter must be able to read and execute."""
        candidates = [sys.prefix, sys.base_prefix, str(Path(sys.executable).parent)]
        head = argv[0] if argv else ''
        if head:
            resolved = head if os.path.isabs(head) else (shutil.which(head) or '')
            if resolved:
                candidates.append(str(Path(resolved).parent))
        chosen: list[str] = []
        for candidate in candidates:
            if not candidate or not os.path.isdir(candidate):
                continue
            if candidate not in chosen:
                chosen.append(candidate)
        return chosen

    def _resolve_argv(self, argv: list[str]) -> list[str]:
        """Resolve the command to an absolute path, without a shell.

        A Python command always runs on the interpreter that runs this backend, so
        the standard library the launcher grants is exactly the one it can read.
        """
        resolved = list(argv)
        if not resolved:
            raise Refused('no command was given to the Windows isolation backend')
        head = resolved[0]
        if os.path.basename(head).lower().startswith('python'):
            resolved[0] = sys.executable
            return resolved
        if os.path.isabs(head):
            return resolved
        found = shutil.which(head)
        if found is not None:
            resolved[0] = found
        return resolved

    def _child_environment(self, env: dict[str, str], worktree: Path) -> dict[str, str]:
        """The exact environment the sandboxed child receives."""
        child: dict[str, str] = {}
        for name in CHILD_ENV_ALLOWLIST:
            value = env.get(name)
            if value is None:
                continue
            if any(marker in name.upper() for marker in FORBIDDEN_ENV_MARKERS):
                continue
            child[name] = value
        temporary = worktree / '.jarvis-tmp'
        # AppContainer process creation requires LOCALAPPDATA in the explicit
        # environment. Keep application data inside the approved worktree.
        child['LOCALAPPDATA'] = str(temporary)
        child['TEMP'] = str(temporary)
        child['TMP'] = str(temporary)
        child['JARVIS_SANDBOX'] = '1'
        child['JARVIS_SANDBOX_APPCONTAINER'] = '1'
        child.setdefault('PYTHONDONTWRITEBYTECODE', '1')
        return child

    def _grant_paths(self, argv: list[str], worktree: Path) -> dict[str, list[str]]:
        """What the AppContainer SID is allowed to reach, and nothing else."""
        interpreter = self._interpreter_paths(argv)
        traverse: list[str] = []
        for path in (*interpreter, str(worktree)):
            for ancestor in _ancestors(Path(path)):
                if ancestor not in traverse:
                    traverse.append(ancestor)
        return {
            'traverse_paths': traverse,
            'read_only_paths': interpreter,
            'read_write_paths': [str(worktree)],
        }

    def _build_config(
        self,
        *,
        mode: str,
        argv: list[str],
        worktree: Path,
        env: dict[str, str],
        timeout: float,
        probe_port: int | None = None,
    ) -> dict[str, Any]:
        child_env = self._child_environment(env, worktree)
        if mode == 'probe':
            job = {
                'process_memory_limit_bytes': PROBE_MEMORY_LIMIT_BYTES,
                'job_memory_limit_bytes': PROBE_MEMORY_LIMIT_BYTES * 2,
                'active_process_limit': PROBE_ACTIVE_PROCESS_LIMIT,
                'cpu_seconds': PROBE_CPU_SECONDS,
            }
        else:
            job = {
                'process_memory_limit_bytes': self.process_memory_limit_bytes,
                'job_memory_limit_bytes': self.job_memory_limit_bytes,
                'active_process_limit': self.active_process_limit,
                'cpu_seconds': self.cpu_seconds,
            }
        config: dict[str, Any] = {
            'mode': mode,
            'python': sys.executable,
            'argv': list(argv),
            'cwd': str(worktree),
            'env': child_env,
            'expected_env_keys': sorted(child_env),
            'temp_dir': str(worktree / '.jarvis-tmp'),
            'timeout': timeout,
            'deadline_margin': self._deadline_margin(timeout),
            'cpu_probe_timeout': 60.0,
            'job': job,
            'app_container': {
                'name': self.app_container_name,
                'display_name': APP_CONTAINER_DISPLAY_NAME,
                'description': APP_CONTAINER_DESCRIPTION,
            },
            'grant': self._grant_paths(argv, worktree),
        }
        if mode == 'probe':
            config['probe'] = self._build_probe(worktree, probe_port or 0)
        return config

    def _build_probe(self, worktree: Path, port: int) -> dict[str, Any]:
        """The probe program and the paths it must and must not be able to touch."""
        host_repo = Path(__file__).resolve().parents[3]
        home = Path.home()
        result_path = worktree / '.jarvis-isolation-probe.json'
        outside_paths = [
            str(worktree.parent / '.jarvis-isolation-escape.txt'),
            str(home / '.jarvis-isolation-escape.txt'),
            str(Path(worktree.anchor) / '.jarvis-isolation-escape.txt'),
            str(host_repo / '.jarvis-isolation-escape.txt'),
        ]
        hidden_paths = [
            str(host_repo),
            str(host_repo / 'src'),
        ]
        list_paths = [
            str(home),
            str(host_repo),
        ]
        return {
            'source': PROBE_SOURCE,
            'result_path': str(result_path),
            'config': {
                'host': '127.0.0.1',
                'port': port,
                'worktree': str(worktree),
                'outside_paths': outside_paths,
                'hidden_paths': hidden_paths,
                'list_paths': list_paths,
                'host_repo_name': host_repo.name,
                'result_path': str(result_path),
            },
        }

    # -------------------------------------------------------------------- probe
    def build_probe_config(self, worktree: Path, *, env: dict[str, str] | None = None, port: int = 0) -> dict[str, Any]:
        """The configuration the probe runs with.

        It is public so that the decision logic behind the report can be exercised
        on any platform, with a recorded probe result.
        """
        return self._build_config(
            mode='probe',
            argv=[sys.executable, '-V'],
            worktree=Path(worktree).resolve(),
            env=dict(env) if env is not None else dict(os.environ),
            timeout=PROBE_TIMEOUT_SECONDS,
            probe_port=port,
        )

    def probe(self, worktree: Path) -> IsolationReport:
        worktree = Path(worktree).resolve()
        if sys.platform != 'win32':
            return IsolationReport(
                backend_id=self.backend_id,
                available=False,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason=f'Windows AppContainer isolation is unavailable on {sys.platform}',
            )
        if not self.bootstrap.is_file():
            return IsolationReport(
                backend_id=self.backend_id,
                available=False,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason=f'the Windows sandbox bootstrap is missing: {self.bootstrap}',
            )

        listener = _LoopbackListener()
        try:
            config = self.build_probe_config(worktree, port=listener.port)
            try:
                result = self.runner(config)
            except Exception as exc:
                # A probe that could not even be started is still a fact about the host,
                # and it is reported with its evidence. A report without evidence would
                # be a claim without proof.
                return IsolationReport(
                    backend_id=self.backend_id,
                    available=True,
                    filesystem_isolated=False,
                    network_isolated=False,
                    process_isolated=False,
                    credentials_scrubbed=False,
                    resource_limits=False,
                    reason=f'the isolation probe could not run: {type(exc).__name__}: {exc}',
                    evidence={'stage': 'probe', 'error': f'{type(exc).__name__}: {exc}'},
                )
        finally:
            listener.close()
        return self.interpret_probe_result(result, config)

    def interpret_probe_result(self, result: dict[str, Any], config: dict[str, Any]) -> IsolationReport:
        """Turn the bootstrap's result document into an honest report."""
        result = result if isinstance(result, dict) else {}
        stage = str(result.get('stage') or 'unknown')
        if str(result.get('status', 'error')) != 'ok':
            reason = str(result.get('reason') or 'the Windows sandbox could not be built')
            return IsolationReport(
                backend_id=self.backend_id,
                available=True,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason=f'{stage}: {reason}',
                evidence={'stage': stage, 'restore': result.get('restore', {})},
            )

        restore = result.get('restore') or {}
        if restore.get('ok') is not True:
            return IsolationReport(
                backend_id=self.backend_id,
                available=True,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason='the access-control entries could not be reverted, so the host state is unknown',
                evidence={'stage': 'restore', 'restore': restore},
            )

        probe = result.get('probe') or {}
        evidence = probe.get('evidence') or {}
        job = result.get('job') or {}
        expected_job = config.get('job') or {}
        if not isinstance(evidence, dict):
            evidence = {}

        network_isolated = evidence.get('network') in ('blocked:PermissionError', 'blocked:TimeoutError')
        writes = evidence.get('writes_outside')
        if not isinstance(writes, dict):
            writes = {}
        outside_denied = bool(writes) and all(value == 'denied:PermissionError' for value in writes.values())
        inside_writable = evidence.get('inside') == 'writable'
        hidden = evidence.get('hidden')
        if not isinstance(hidden, dict):
            hidden = {}
        host_hidden = bool(hidden) and all(value is False for value in hidden.values())
        parent_entries = evidence.get('parent_entries')
        worktree_name = Path(str(config.get('cwd', ''))).name
        if isinstance(parent_entries, list):
            # The parent may be listed, but the only acceptable entry is the worktree
            # itself. Matching one expected host name would fail open whenever that name
            # is unknown or differs, so the rule is an allowlist, not a denylist.
            parent_ok = bool(worktree_name) and {str(entry) for entry in parent_entries} <= {worktree_name}
        else:
            # The parent could not be listed at all, which is the expected outcome.
            parent_ok = parent_entries == 'denied:PermissionError'
        listings = evidence.get('listings')
        if not isinstance(listings, dict):
            listings = {}
        listing_denied = bool(listings) and all(value == 'denied:PermissionError' for value in listings.values())
        filesystem_isolated = outside_denied and inside_writable and host_hidden and parent_ok and listing_denied

        seen_env_keys = evidence.get('env_keys')
        env_keys = set(seen_env_keys) if isinstance(seen_env_keys, (list, tuple, set)) else set()
        expected_keys = set(config.get('expected_env_keys') or [])
        seen_credential_keys = evidence.get('credential_keys')
        credential_keys = list(seen_credential_keys) if isinstance(seen_credential_keys, (list, tuple, set)) else []
        credentials_scrubbed = bool(env_keys) and env_keys == expected_keys and not credential_keys

        # The job membership is asked while the child is alive, and the child reports
        # its own membership from inside the sandbox. Both have to agree.
        in_job = probe.get('probe_in_job') is True and evidence.get('in_job') is True
        # A child that died while starting was not stopped by the limit. The
        # termination only counts when the child was demonstrably running.
        kill_on_close = (
            probe.get('kill_on_close_terminated') is True
            and probe.get('kill_on_close_sleeper_started') is True
        )
        cpu_limit = (
            probe.get('cpu_limit_terminated') is True
            and probe.get('cpu_limit_burner_started') is True
        )
        process_isolated = in_job and kill_on_close

        limits_ok = (
            job.get('queried') is True
            and job.get('kill_on_close') is True
            and job.get('process_memory_limit') == expected_job.get('process_memory_limit_bytes')
            and job.get('job_memory_limit') == expected_job.get('job_memory_limit_bytes')
            and job.get('active_process_limit') == expected_job.get('active_process_limit')
            and job.get('per_process_cpu_seconds') == expected_job.get('cpu_seconds')
        )
        resource_limits = limits_ok and cpu_limit

        verified = (
            filesystem_isolated
            and network_isolated
            and process_isolated
            and credentials_scrubbed
            and resource_limits
        )
        diagnostics = describe_probe_diagnostics(probe)
        reason = (
            'the probe demonstrated filesystem, network, process, credential and resource isolation'
            if verified
            else 'the probe did not demonstrate every required isolation property'
        )
        if not verified and diagnostics:
            reason = f'{reason}: {diagnostics}'
        return IsolationReport(
            backend_id=self.backend_id,
            available=True,
            filesystem_isolated=filesystem_isolated,
            network_isolated=network_isolated,
            process_isolated=process_isolated,
            credentials_scrubbed=credentials_scrubbed,
            resource_limits=resource_limits,
            reason=reason,
            evidence={
                'probe': evidence,
                'writes_outside': writes,
                'directory_listings': listings,
                'worktree_writable': inside_writable,
                'host_paths_hidden': host_hidden,
                'worktree_parent_entries': parent_entries,
                'environment_keys': sorted(env_keys),
                'expected_environment_keys': sorted(expected_keys),
                'credential_keys': credential_keys,
                'job_limits': job,
                'in_job': in_job,
                'kill_on_close_terminated': kill_on_close,
                'cpu_limit_terminated': cpu_limit,
                'diagnostics': probe.get('diagnostics'),
                'sandbox': probe.get('sandbox'),
                'probe_exit_code': probe.get('probe_exit_code'),
                'probe_exited': probe.get('probe_exited'),
                'probe_reported': probe.get('probe_reported'),
                'probe_stdout': str(probe.get('probe_stdout') or '')[-2000:],
                'probe_stderr': str(probe.get('probe_stderr') or '')[-2000:],
                'cpu_limit_burner_started': probe.get('cpu_limit_burner_started'),
                'kill_on_close_sleeper_started': probe.get('kill_on_close_sleeper_started'),
                'restore': restore,
            },
        )
    # --------------------------------------------------------------------- plan
    def plan(self, argv: list[str], *, worktree: Path, env: dict[str, str], timeout: float) -> LaunchPlan:
        """Describe the launch. The probe, not this method, is the gate."""
        worktree = Path(worktree).resolve()
        resolved = self._resolve_argv(argv)
        config = self._build_config(
            mode='run',
            argv=resolved,
            worktree=worktree,
            env=env,
            timeout=timeout,
        )
        return LaunchPlan(
            argv=[sys.executable, str(self.bootstrap), json.dumps(config)],
            cwd=worktree,
            env=self._bootstrap_environment(env),
            timeout=timeout,
        )

    def _bootstrap_environment(self, env: dict[str, str]) -> dict[str, str]:
        """The environment of the trusted launcher itself.

        The launcher is project code, not untrusted code, and it needs the Windows
        profile directories to create the AppContainer profile. The *child* never
        sees any of this.
        """
        bootstrap_env = dict(env)
        for name in ('SYSTEMROOT', 'SystemRoot', 'WINDIR', 'LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'TEMP', 'TMP'):
            value = os.environ.get(name)
            if value and name not in bootstrap_env:
                bootstrap_env[name] = value
        return bootstrap_env

    @staticmethod
    def _deadline_margin(timeout: float) -> float:
        """How much of the executor's deadline the launcher keeps for itself.

        The launcher still has to revert the access-control entries after the child
        exits, so it must stop the child before the executor's own timeout fires.
        """
        return max(5.0, timeout * 0.15)

    # ------------------------------------------------------------------ runner
    def _run_bootstrap(self, config: dict[str, Any]) -> dict[str, Any]:
        """Run the trusted launcher and return its result document."""
        try:
            completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
                [sys.executable, str(self.bootstrap), json.dumps(config)],
                capture_output=True,
                text=True,
                timeout=BOOTSTRAP_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            # The launcher could not be started at all. That is reported as a result
            # document, not as an exception, so the report always carries its evidence.
            return {
                'status': 'error',
                'stage': 'bootstrap',
                'reason': f'the Windows sandbox launcher could not be started: {type(exc).__name__}: {exc}',
            }
        for line in reversed((completed.stdout or '').splitlines()):
            line = line.strip()
            if not line.startswith('{'):
                continue
            try:
                parsed = json.loads(line)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                return parsed
        return {
            'status': 'error',
            'stage': 'bootstrap',
            'reason': (
                f'the Windows sandbox launcher did not report a result '
                f'(exit code {completed.returncode}): {(completed.stderr or "")[-400:]}'
            ),
        }
