"""Trusted in-sandbox launcher for the Linux namespace isolation backend.

This module runs **inside** the new user, mount, PID and network namespaces created by
``unshare``. It is trusted code written by this project: it is never handed to a
provider, never generated, and never derived from untrusted input. Its only job is to
build a minimal filesystem view, apply resource limits, and ``exec`` the allowlisted
command.

What the resulting sandbox guarantees (each one is probed at run time, not assumed):

* **Filesystem** — ``pivot_root`` into a fresh tmpfs that contains only read-only binds
  of the system directories the interpreter needs, a private ``/tmp`` tmpfs, and one
  read-write bind of the isolated worktree at its original absolute path. The host
  filesystem is not reachable, and the worktree's ``.git`` file points at a path that
  does not exist inside the sandbox, so the real repository cannot be touched.
* **Network** — a new network namespace with no interface but a down loopback.
* **Process** — a new PID namespace in which the command is PID 1; the caller kills the
  whole process group on timeout.
* **Credentials** — the environment is replaced with an explicitly scrubbed mapping.
* **Resources** — ``RLIMIT_AS``, ``RLIMIT_CPU``, ``RLIMIT_FSIZE`` and ``RLIMIT_NPROC``
  are applied before ``exec``.

A fresh ``proc`` mount is attempted and reported. It is deliberately **not** replaced by
a bind of the host ``/proc``: a host ``/proc`` would expose ``/proc/<pid>/root`` and
therefore the host filesystem, which would defeat the sandbox. When the kernel refuses a
fresh procfs (common inside containers with masked ``/proc`` paths) the sandbox runs
without ``/proc`` rather than with an unsafe one.
"""

from __future__ import annotations

import ctypes
import json
import os
import resource
import sys

MS_RDONLY = 1
MS_NOSUID = 2
MS_NODEV = 4
MS_NOEXEC = 8
MS_REMOUNT = 32
MS_BIND = 4096
MS_REC = 16384
MS_PRIVATE = 1 << 18
MNT_DETACH = 2

NEWROOT = '/tmp/.jarvis-sandbox-root'


def _libc() -> ctypes.CDLL:
    libc = ctypes.CDLL('libc.so.6', use_errno=True)
    libc.mount.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.c_void_p,
    ]
    libc.pivot_root.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    libc.umount2.argtypes = [ctypes.c_char_p, ctypes.c_int]
    return libc


def _mount(libc: ctypes.CDLL, source: str | None, target: str, fstype: str | None, flags: int, data: str | None = None) -> None:
    rc = libc.mount(
        source.encode() if source else None,
        target.encode(),
        fstype.encode() if fstype else None,
        flags,
        data.encode() if data else None,
    )
    if rc != 0:
        err = ctypes.get_errno()
        raise OSError(err, f'mount({source} -> {target}) failed: {os.strerror(err)}')


def _apply_rlimits(rlimits: dict[str, int]) -> list[str]:
    applied: list[str] = []
    for name, value in rlimits.items():
        limit = getattr(resource, name, None)
        if limit is None:
            continue
        resource.setrlimit(limit, (value, value))
        applied.append(name)
    return applied


def main() -> int:
    if len(sys.argv) != 2:
        print('usage: isolation_bootstrap <json-config>', file=sys.stderr)
        return 64
    cfg = json.loads(sys.argv[1])
    libc = _libc()

    applied = _apply_rlimits(cfg.get('rlimits', {}))

    _mount(libc, None, '/', None, MS_REC | MS_PRIVATE)
    os.makedirs(NEWROOT, exist_ok=True)
    _mount(libc, 'tmpfs', NEWROOT, 'tmpfs', MS_NOSUID | MS_NODEV, 'size=16m')

    for src in cfg['readonly_paths']:
        if not os.path.exists(src):
            continue
        dst = NEWROOT + src
        os.makedirs(dst, exist_ok=True)
        _mount(libc, src, dst, None, MS_BIND | MS_REC)
        _mount(libc, None, dst, None, MS_BIND | MS_REC | MS_REMOUNT | MS_RDONLY)

    # A minimal /dev: individual device nodes only. A recursive read-only remount of the
    # host /dev is refused by the kernel inside a user namespace, and binding the whole
    # host /dev would expose /dev/shm and friends.
    os.makedirs(NEWROOT + '/dev', exist_ok=True)
    for name in ('null', 'zero', 'full', 'random', 'urandom', 'tty'):
        host = '/dev/' + name
        if not os.path.exists(host):
            continue
        target = NEWROOT + '/dev/' + name
        with open(target, 'w'):
            pass
        _mount(libc, host, target, None, MS_BIND)

    proc_mounted = False
    os.makedirs(NEWROOT + '/proc', exist_ok=True)
    try:
        _mount(libc, 'proc', NEWROOT + '/proc', 'proc', MS_NOSUID | MS_NODEV | MS_NOEXEC)
        proc_mounted = True
    except OSError:
        # Never fall back to a bind of the host /proc: /proc/<pid>/root would re-open the
        # host filesystem. An empty /proc directory is the safe outcome.
        proc_mounted = False

    os.makedirs(NEWROOT + '/tmp', exist_ok=True)
    _mount(libc, 'tmpfs', NEWROOT + '/tmp', 'tmpfs', MS_NOSUID | MS_NODEV, 'size=256m')

    worktree = cfg['worktree']
    dst = NEWROOT + worktree
    os.makedirs(dst, exist_ok=True)
    _mount(libc, worktree, dst, None, MS_BIND | MS_REC)

    os.makedirs(NEWROOT + '/oldroot', exist_ok=True)
    if libc.pivot_root(NEWROOT.encode(), (NEWROOT + '/oldroot').encode()) != 0:
        err = ctypes.get_errno()
        raise OSError(err, f'pivot_root failed: {os.strerror(err)}')
    os.chdir('/')
    if libc.umount2(b'/oldroot', MNT_DETACH) != 0:
        err = ctypes.get_errno()
        raise OSError(err, f'umount2 failed: {os.strerror(err)}')
    os.rmdir('/oldroot')

    os.environ.clear()
    os.environ.update({str(k): str(v) for k, v in cfg.get('env', {}).items()})
    os.environ['JARVIS_SANDBOX'] = '1'
    os.environ['JARVIS_SANDBOX_PROC'] = '1' if proc_mounted else '0'
    os.environ['JARVIS_SANDBOX_RLIMITS'] = ','.join(applied)

    os.chdir(worktree)
    argv = cfg['argv']
    os.execv(argv[0], argv)
    return 0  # pragma: no cover - execv does not return


if __name__ == '__main__':
    raise SystemExit(main())
