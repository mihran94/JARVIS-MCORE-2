"""Verified operating-system isolation backends for untrusted generated code.

A linked Git worktree is not a sandbox. This module supplies the isolation layer the
self-development executor requires, and — crucially — it **proves** the isolation at run
time instead of assuming it.

Four backends exist:

``null``
    The default. Nothing is isolated, so nothing is executed. This preserves the
    fail-closed behaviour that shipped before this module existed.

``linux-namespace``
    ``unshare`` user + mount + PID + network namespaces, then ``pivot_root`` into a
    minimal tmpfs (see :mod:`jarvis.selfdev.isolation_bootstrap`). A probe runs inside
    the sandbox and must demonstrate that the network is unreachable, that writes
    outside the worktree fail, that the worktree itself is writable, that the command is
    PID 1, and that resource limits are applied. Only then is the backend *verified*.

``windows-appcontainer``
    An AppContainer with no capabilities at all -- no network access, no access to the
    owner's files -- plus a Job Object carrying a kill-on-close limit, a memory limit,
    an active-process limit and a per-process CPU limit. It runs the same kind of
    probe as the Linux backend: the network must be unreachable, writes outside the
    worktree must fail, the host repository must be invisible, the limits must be
    applied and the environment must be scrubbed. Only then is it *verified*. See
    :mod:`jarvis.selfdev.isolation_windows`.

``windows-job``
    The older, weaker Windows backend. A job object bounds memory, active processes
    and the lifetime of the tree, but it does **not** isolate the filesystem or the
    network, so it never reports itself verified and generated-code execution stays
    blocked when it is selected. It is kept so the difference between bounding a
    process and isolating it stays visible.

``IsolationReport.verified`` is the single gate the executor consults. Anything that is
not verified keeps execution blocked.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..core.errors import Refused

#: Directories the interpreter needs inside the sandbox. Everything else is invisible.
SYSTEM_READONLY_PATHS: tuple[str, ...] = ('/usr', '/lib', '/lib64', '/bin', '/sbin', '/etc')

DEFAULT_RLIMITS: dict[str, int] = {
    'RLIMIT_AS': 4 * 1024**3,
    'RLIMIT_CPU': 120,
    'RLIMIT_FSIZE': 64 * 1024**2,
    'RLIMIT_NPROC': 512,
}

#: Executed inside the sandbox. Trusted, fixed source: it is never taken from a provider.
PROBE_SOURCE = r'''
import json, os, resource, socket, sys
cfg = json.loads(sys.argv[1])
out = {"pid": os.getpid(), "ppid": os.getppid()}
try:
    s = socket.create_connection((cfg["host"], cfg["port"]), timeout=2)
    s.close()
    out["network"] = "reachable"
except Exception as exc:
    out["network"] = "blocked:" + type(exc).__name__
out["readonly"] = {}
for target in cfg["readonly_paths"]:
    try:
        with open(target, "w") as fh:
            fh.write("x")
        out["readonly"][target] = "writable"
    except Exception as exc:
        out["readonly"][target] = "denied:" + type(exc).__name__
try:
    probe_file = os.path.join(cfg["worktree"], ".jarvis-isolation-probe")
    with open(probe_file, "w") as fh:
        fh.write("ok")
    os.unlink(probe_file)
    out["inside"] = "writable"
except Exception as exc:
    out["inside"] = "denied:" + type(exc).__name__
out["rlimits"] = {}
for name in ("RLIMIT_AS", "RLIMIT_CPU", "RLIMIT_FSIZE", "RLIMIT_NPROC"):
    try:
        soft, _hard = resource.getrlimit(getattr(resource, name))
        out["rlimits"][name] = soft
    except Exception as exc:
        out["rlimits"][name] = "error:" + type(exc).__name__
out["hidden"] = {path: os.path.exists(path) for path in cfg.get("must_be_hidden", [])}
parent = os.path.dirname(cfg["worktree"])
out["parent_entries"] = sorted(os.listdir(parent)) if os.path.isdir(parent) else []
out["env_keys"] = sorted(os.environ)
print(json.dumps(out))
'''


@dataclass(frozen=True)
class IsolationReport:
    """The result of probing one backend. ``verified`` is the only gate that matters."""

    backend_id: str
    available: bool
    filesystem_isolated: bool
    network_isolated: bool
    process_isolated: bool
    credentials_scrubbed: bool
    resource_limits: bool
    reason: str
    evidence: dict[str, Any] = field(default_factory=dict)

    @property
    def verified(self) -> bool:
        return (
            self.available
            and self.filesystem_isolated
            and self.network_isolated
            and self.process_isolated
            and self.credentials_scrubbed
            and self.resource_limits
        )

    def as_dict(self) -> dict[str, Any]:
        data = {
            'backend_id': self.backend_id,
            'available': self.available,
            'filesystem_isolated': self.filesystem_isolated,
            'network_isolated': self.network_isolated,
            'process_isolated': self.process_isolated,
            'credentials_scrubbed': self.credentials_scrubbed,
            'resource_limits': self.resource_limits,
            'verified': self.verified,
            'reason': self.reason,
        }
        data.update(self.evidence)
        return data


@dataclass(frozen=True)
class LaunchPlan:
    """Everything needed to start one isolated process."""

    argv: list[str]
    cwd: Path
    env: dict[str, str]
    timeout: float


class IsolationBackend(Protocol):
    backend_id: str

    def probe(self, worktree: Path) -> IsolationReport: ...

    def plan(self, argv: list[str], *, worktree: Path, env: dict[str, str], timeout: float) -> LaunchPlan: ...


class NullIsolation:
    """No isolation. Reports itself unverified, so nothing is ever executed through it."""

    backend_id = 'null'

    def probe(self, worktree: Path) -> IsolationReport:
        return IsolationReport(
            backend_id=self.backend_id,
            available=False,
            filesystem_isolated=False,
            network_isolated=False,
            process_isolated=False,
            credentials_scrubbed=False,
            resource_limits=False,
            reason='no isolation backend is configured',
        )

    def plan(self, argv: list[str], *, worktree: Path, env: dict[str, str], timeout: float) -> LaunchPlan:
        raise Refused('the null isolation backend can never launch a process')


class LinuxNamespaceIsolation:
    """``unshare`` namespaces plus ``pivot_root`` into a minimal tmpfs.

    The probe is the proof: the backend only reports itself verified when a real process
    inside the sandbox failed to reach the network, failed to write outside the worktree,
    succeeded in writing inside it, ran as PID 1, and had resource limits applied.
    """

    backend_id = 'linux-namespace'

    def __init__(
        self,
        *,
        unshare: str = 'unshare',
        readonly_paths: tuple[str, ...] = SYSTEM_READONLY_PATHS,
        rlimits: dict[str, int] | None = None,
        bootstrap: Path | None = None,
    ) -> None:
        self.unshare = unshare
        self.readonly_paths = readonly_paths
        self.rlimits = dict(rlimits or DEFAULT_RLIMITS)
        self.bootstrap = Path(bootstrap) if bootstrap else Path(__file__).with_name('isolation_bootstrap.py')

    # ------------------------------------------------------------------ helpers
    def _interpreter_paths(self, argv: list[str]) -> list[str]:
        """Directories that must be visible so the interpreter and the command exist."""
        candidates = [sys.prefix, sys.base_prefix, str(Path(sys.executable).parent)]
        resolved = shutil.which(argv[0]) if argv and not os.path.isabs(argv[0]) else (argv[0] if argv else None)
        if resolved:
            candidates.append(str(Path(resolved).parent))
        return [path for path in candidates if path and path != '/']

    def _bind_paths(self, argv: list[str]) -> list[str]:
        chosen: list[str] = []
        for path in (*self.readonly_paths, *self._interpreter_paths(argv)):
            if not os.path.exists(path):
                continue
            if any(path == existing or path.startswith(existing.rstrip('/') + '/') for existing in chosen):
                continue
            chosen = [existing for existing in chosen if not existing.startswith(path.rstrip('/') + '/')]
            chosen.append(path)
        return sorted(chosen)

    def _config(self, argv: list[str], *, worktree: Path, env: dict[str, str]) -> dict[str, Any]:
        return {
            'worktree': str(worktree),
            'readonly_paths': self._bind_paths(argv),
            'rlimits': self.rlimits,
            'env': env,
            'argv': argv,
        }

    def _unshare_argv(self, config: dict[str, Any]) -> list[str]:
        return [
            self.unshare,
            '--user',
            '--map-root-user',
            '--net',
            '--mount',
            '--pid',
            '--fork',
            '--propagation',
            'private',
            '--',
            sys.executable,
            str(self.bootstrap),
            json.dumps(config),
        ]

    # -------------------------------------------------------------------- probe
    def probe(self, worktree: Path) -> IsolationReport:
        worktree = Path(worktree).resolve()
        if not sys.platform.startswith('linux'):
            return IsolationReport(
                backend_id=self.backend_id,
                available=False,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason=f'linux namespaces are unavailable on {sys.platform}',
            )
        if shutil.which(self.unshare) is None:
            return IsolationReport(
                backend_id=self.backend_id,
                available=False,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason=f'{self.unshare!r} is not installed',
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
                reason=f'the sandbox bootstrap is missing: {self.bootstrap}',
            )

        listener = _LoopbackListener()
        try:
            host_root = str(Path(__file__).resolve().parents[3])
            probe_argv = [sys.executable, '-c', PROBE_SOURCE, json.dumps(
                {
                    'host': '127.0.0.1',
                    'port': listener.port,
                    'worktree': str(worktree),
                    # Bound system directories must refuse writes.
                    'readonly_paths': ['/etc/jarvis-isolation-escape', '/usr/jarvis-isolation-escape'],
                    # Host locations must not exist at all inside the sandbox.
                    'must_be_hidden': [host_root, '/root', '/home'],
                }
            )]
            config = self._config(probe_argv, worktree=worktree, env={'PATH': os.environ.get('PATH', '/usr/bin:/bin')})
            try:
                completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
                    self._unshare_argv(config),
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
            except (subprocess.TimeoutExpired, OSError) as exc:
                return IsolationReport(
                    backend_id=self.backend_id,
                    available=True,
                    filesystem_isolated=False,
                    network_isolated=False,
                    process_isolated=False,
                    credentials_scrubbed=False,
                    resource_limits=False,
                    reason=f'the isolation probe could not run: {exc}',
                )
        finally:
            listener.close()

        try:
            evidence = json.loads(completed.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return IsolationReport(
                backend_id=self.backend_id,
                available=True,
                filesystem_isolated=False,
                network_isolated=False,
                process_isolated=False,
                credentials_scrubbed=False,
                resource_limits=False,
                reason='the isolation probe produced no parsable result',
                evidence={'exit_code': completed.returncode, 'stderr': completed.stderr[-800:]},
            )

        network_isolated = str(evidence.get('network', '')).startswith('blocked')
        readonly = evidence.get('readonly', {})
        readonly_denied = bool(readonly) and all(
            str(value).startswith('denied') for value in readonly.values()
        )
        inside_writable = evidence.get('inside') == 'writable'
        hidden = evidence.get('hidden', {})
        # The worktree's parent exists inside the sandbox only as an empty mount-point
        # chain, so the real test is that no host sibling is visible through it.
        parent_entries = set(evidence.get('parent_entries') or [])
        parent_ok = parent_entries <= {worktree.name}
        hidden_ok = bool(hidden) and all(value is False for value in hidden.values()) and parent_ok
        process_isolated = evidence.get('pid') == 1
        rlimits = evidence.get('rlimits', {})
        resource_limits = bool(rlimits) and all(
            isinstance(value, int) and value > 0 for value in rlimits.values()
        )
        # Credential isolation is demonstrated, not assumed: the environment inside the
        # sandbox must contain nothing beyond the keys the launcher itself set.
        # LC_CTYPE is added by CPython's locale coercion, not by the host environment.
        launcher_keys = {
            'PATH',
            'LANG',
            'LC_ALL',
            'LC_CTYPE',
            'JARVIS_SANDBOX',
            'JARVIS_SANDBOX_PROC',
            'JARVIS_SANDBOX_RLIMITS',
        }
        env_keys = set(evidence.get('env_keys') or [])
        credentials_scrubbed = bool(env_keys) and env_keys <= launcher_keys and not any(
            marker in key.upper() for key in env_keys for marker in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD', 'COOKIE')
        )

        verified = (
            network_isolated
            and readonly_denied
            and inside_writable
            and hidden_ok
            and process_isolated
            and resource_limits
            and credentials_scrubbed
        )
        reason = (
            'probe demonstrated filesystem, network, process and resource isolation'
            if verified
            else 'the probe did not demonstrate every required isolation property'
        )
        return IsolationReport(
            backend_id=self.backend_id,
            available=True,
            filesystem_isolated=readonly_denied and inside_writable and hidden_ok,
            network_isolated=network_isolated,
            process_isolated=process_isolated,
            credentials_scrubbed=credentials_scrubbed,
            resource_limits=resource_limits,
            reason=reason,
            evidence={
                'probe': evidence,
                'readonly_writes': readonly,
                'worktree_writable': inside_writable,
                'host_paths_hidden': hidden_ok,
                'worktree_parent_entries': sorted(parent_entries),
                'environment_keys': evidence.get('env_keys', []),
            },
        )

    # --------------------------------------------------------------------- plan
    def plan(self, argv: list[str], *, worktree: Path, env: dict[str, str], timeout: float) -> LaunchPlan:
        if shutil.which(self.unshare) is None:
            raise Refused(f'{self.unshare!r} is not installed')
        resolved = list(argv)
        if resolved and not os.path.isabs(resolved[0]):
            found = shutil.which(resolved[0])
            if found is None:
                raise Refused(f'command not found: {resolved[0]!r}')
            resolved[0] = found
        config = self._config(resolved, worktree=Path(worktree).resolve(), env=env)
        return LaunchPlan(
            argv=self._unshare_argv(config),
            cwd=Path(worktree).resolve(),
            env=env,
            timeout=timeout,
        )


class WindowsJobIsolation:
    """Windows Job Object limits.

    A job object bounds memory, the number of active processes and the lifetime of the
    tree, and it kills the whole tree when the handle closes. It does **not** isolate the
    filesystem or the network, so this backend never reports itself verified and the
    executor keeps refusing to run generated code on Windows.
    """

    backend_id = 'windows-job'

    def probe(self, worktree: Path) -> IsolationReport:
        available = sys.platform == 'win32'
        return IsolationReport(
            backend_id=self.backend_id,
            available=available,
            filesystem_isolated=False,
            network_isolated=False,
            process_isolated=available,
            credentials_scrubbed=True,
            resource_limits=available,
            reason=(
                'a Windows job object bounds processes and resources but does not isolate '
                'the filesystem or the network; generated-code execution stays blocked'
            ),
            evidence={'job_object': available},
        )

    def plan(self, argv: list[str], *, worktree: Path, env: dict[str, str], timeout: float) -> LaunchPlan:
        raise Refused('the Windows job backend cannot provide verified isolation, so it never launches')


class _LoopbackListener:
    """A real listener the probe must fail to reach."""

    def __init__(self) -> None:
        import socket

        self._socket = socket.socket()
        self._socket.bind(('127.0.0.1', 0))
        self._socket.listen(1)
        self.port = int(self._socket.getsockname()[1])

    def close(self) -> None:
        with contextlib.suppress(OSError):  # pragma: no cover - defensive
            self._socket.close()


BACKENDS: tuple[str, ...] = ('null', 'linux-namespace', 'windows-job', 'windows-appcontainer')


def build_isolation(backend_id: str = 'null') -> IsolationBackend:
    """Return a backend by id. ``null`` is the default and never executes anything."""
    if backend_id == 'null':
        return NullIsolation()
    if backend_id == 'linux-namespace':
        return LinuxNamespaceIsolation()
    if backend_id == 'windows-job':
        return WindowsJobIsolation()
    if backend_id == 'windows-appcontainer':
        # Imported lazily: the Windows backend needs the records defined above, and
        # this module must stay importable on a host without the Windows APIs.
        from .isolation_windows import WindowsAppContainerIsolation

        return WindowsAppContainerIsolation()
    raise Refused(f'unknown isolation backend {backend_id!r}; known: {", ".join(BACKENDS)}')
