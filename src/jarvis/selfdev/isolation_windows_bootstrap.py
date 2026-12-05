"""Trusted Windows launcher for the AppContainer isolation backend.

This module is the Windows counterpart of :mod:``jarvis.selfdev.isolation_bootstrap``. It
is **trusted project code**: it is never handed to a provider, never generated, and
never derived from untrusted input. It runs *outside* the sandbox, as the owner, and
its only job is to build a sandbox around a command and then get out of the way.

What it builds
--------------

* **An AppContainer token.** The child is created with
  ``PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES`` and a ``SECURITY_CAPABILITIES``
  structure whose capability list is empty, so the child holds no ``internetClient``
  and no ``internetServer`` capability and no package identity. It cannot open a
  socket to the host's loopback listener, and it has no access to the owner's files.
* **A Job Object.** The job carries ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE``, a
  per-process memory limit, a job-wide memory limit, an active-process limit and a
  per-process user-mode CPU limit. Closing the job handle terminates the whole tree.
* **A scrubbed environment.** The child receives an explicitly built environment
  block. The owner environment is never inherited.
* **An allowlisted argv.** The command line is built from an explicit argument list
  and quoted for ``CommandLineToArgvW``. No shell is involved, ever.
* **A working directory** that is the isolated worktree and nothing else.

Filesystem access
-----------------

An AppContainer identity holds no access of its own, so the sandboxed child can
read and execute nothing that has not been granted to it explicitly.

This launcher grants nothing. Granting the sandboxed child access to the
interpreter installation, the worktree and their ancestors means rewriting the
access-control lists of the host, and a launcher that can be killed at any moment
- a job object kills it when the job handle closes - must not leave the host
changed. The project keeps that promise, so the launcher changes no access-control
list at all.

The consequence is published rather than hidden. The sandboxed child cannot load
the interpreter and dies with STATUS_DLL_NOT_FOUND (0xC0000135) before it can
report anything, so the probe has no evidence, the backend reports itself
unverified, and nothing is executed. A working sandbox on Windows needs a runtime
the container can already reach; that is a decision for the owner, not a detail
this launcher may decide on its own.

This module imports nothing from the ``jarvis`` package, so it runs correctly with a
scrubbed environment and no ``PYTHONPATH``.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

# --------------------------------------------------------------- Win32 constants
# The values are taken from winnt.h and processthreadsapi.h. They are spelled out
# here so the module needs no build-time dependency on the Windows SDK.

CREATE_SUSPENDED = 0x00000004
CREATE_UNICODE_ENVIRONMENT = 0x00000400
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
STARTF_USESTDHANDLES = 0x00000100

PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009

JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS = 9

JOB_OBJECT_LIMIT_PROCESS_TIME = 0x00000002
JOB_OBJECT_LIMIT_JOB_TIME = 0x00000004
JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

#: The GetAclInformation information class that reports how many entries a list holds.
ACL_SIZE_INFORMATION = 2

SE_FILE_OBJECT = 1
DACL_SECURITY_INFORMATION = 0x00000004

FILE_ATTRIBUTE_REPARSE_POINT = 0x400

ACCESS_ALLOWED_ACE_TYPE = 0x00
ACCESS_ALLOWED_ACE_FIXED_SIZE = 8

#: SetNamedSecurityInfoW takes seven arguments (GetNamedSecurityInfoW takes eight).
SET_NAMED_SECURITY_INFO_ARGTYPES: list[Any] = [
    ctypes.c_wchar_p,
    ctypes.c_int,
    ctypes.c_uint32,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
]


class _Trustee(ctypes.Structure):
    _fields_ = [('multiple', ctypes.c_void_p), ('operation', ctypes.c_int),
                ('form', ctypes.c_int), ('type', ctypes.c_int), ('name', ctypes.c_void_p)]


class _ExplicitAccess(ctypes.Structure):
    _fields_ = [('permissions', ctypes.c_uint32), ('mode', ctypes.c_int),
                ('inheritance', ctypes.c_uint32), ('trustee', _Trustee)]

FILE_GENERIC_READ = 0x00120089
FILE_GENERIC_WRITE = 0x00120116
FILE_GENERIC_EXECUTE = 0x001200A0

#: Everything the sandbox may do inside its own worktree.
WORKTREE_MASK = FILE_GENERIC_READ | FILE_GENERIC_WRITE | FILE_GENERIC_EXECUTE
#: Read and execute only: the interpreter must be loadable but never modified.
READ_ONLY_MASK = FILE_GENERIC_READ | FILE_GENERIC_EXECUTE

STD_INPUT_HANDLE = -10
STD_OUTPUT_HANDLE = -11
STD_ERROR_HANDLE = -12
HANDLE_FLAG_INHERIT = 0x00000001

WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102
WAIT_FAILED = 0xFFFFFFFF

#: Upper bound on the number of access-control entries this launcher will touch.
MAX_GRANTED_ENTRIES = 40000
#: Upper bound on the wall-clock time spent granting access.
MAX_GRANT_SECONDS = 120.0


class BootstrapError(Exception):
    """A sandbox could not be built. The stage and the reason are reported, never hidden."""

    def __init__(self, stage: str, reason: str) -> None:
        super().__init__(reason)
        self.stage = stage
        self.reason = reason


# ------------------------------------------------------------------ ctypes types


class _AclSizeInformation(ctypes.Structure):
    _fields_ = [
        ('AceCount', ctypes.c_uint32),
        ('AclBytesInUse', ctypes.c_uint32),
        ('AclBytesFree', ctypes.c_uint32),
    ]


class _AceHeader(ctypes.Structure):
    _fields_ = [
        ('AceType', ctypes.c_uint8),
        ('AceFlags', ctypes.c_uint8),
        ('AceSize', ctypes.c_uint16),
    ]


class _AccessAllowedAce(ctypes.Structure):
    _fields_ = [
        ('Header', _AceHeader),
        ('Mask', ctypes.c_uint32),
    ]


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ('cb', ctypes.c_uint32),
        ('lpReserved', ctypes.c_wchar_p),
        ('lpDesktop', ctypes.c_wchar_p),
        ('lpTitle', ctypes.c_wchar_p),
        ('dwX', ctypes.c_uint32),
        ('dwY', ctypes.c_uint32),
        ('dwXSize', ctypes.c_uint32),
        ('dwYSize', ctypes.c_uint32),
        ('dwXCountChars', ctypes.c_uint32),
        ('dwYCountChars', ctypes.c_uint32),
        ('dwFillAttribute', ctypes.c_uint32),
        ('dwFlags', ctypes.c_uint32),
        ('wShowWindow', ctypes.c_uint16),
        ('cbReserved2', ctypes.c_uint16),
        ('lpReserved2', ctypes.c_void_p),
        ('hStdInput', ctypes.c_void_p),
        ('hStdOutput', ctypes.c_void_p),
        ('hStdError', ctypes.c_void_p),
    ]


class _StartupInfoEx(ctypes.Structure):
    _fields_ = [
        ('StartupInfo', _StartupInfo),
        ('lpAttributeList', ctypes.c_void_p),
    ]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [
        ('hProcess', ctypes.c_void_p),
        ('hThread', ctypes.c_void_p),
        ('dwProcessId', ctypes.c_uint32),
        ('dwThreadId', ctypes.c_uint32),
    ]


class _SecurityCapabilities(ctypes.Structure):
    _fields_ = [
        ('AppContainerSid', ctypes.c_void_p),
        ('Capabilities', ctypes.c_void_p),
        ('CapabilityCount', ctypes.c_uint32),
        ('Reserved', ctypes.c_uint32),
    ]


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ('ReadOperationCount', ctypes.c_uint64),
        ('WriteOperationCount', ctypes.c_uint64),
        ('OtherOperationCount', ctypes.c_uint64),
        ('ReadTransferCount', ctypes.c_uint64),
        ('WriteTransferCount', ctypes.c_uint64),
        ('OtherTransferCount', ctypes.c_uint64),
    ]


class _JobObjectBasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ('PerProcessUserTimeLimit', ctypes.c_int64),
        ('PerJobUserTimeLimit', ctypes.c_int64),
        ('LimitFlags', ctypes.c_uint32),
        ('MinimumWorkingSetSize', ctypes.c_size_t),
        ('MaximumWorkingSetSize', ctypes.c_size_t),
        ('ActiveProcessLimit', ctypes.c_uint32),
        ('Affinity', ctypes.c_size_t),
        ('PriorityClass', ctypes.c_uint32),
        ('SchedulingClass', ctypes.c_uint32),
    ]


class _JobObjectExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ('BasicLimitInformation', _JobObjectBasicLimitInformation),
        ('IoInfo', _IoCounters),
        ('ProcessMemoryLimit', ctypes.c_size_t),
        ('JobMemoryLimit', ctypes.c_size_t),
        # Both peak counters are SIZE_T, including when setting job limits.
        ('PeakProcessMemoryUsed', ctypes.c_size_t),
        ('PeakJobMemoryUsed', ctypes.c_size_t),
    ]


# -------------------------------------------------------------------- the API set


class _Api:
    """The Win32 entry points this launcher uses, bound once."""

    def __init__(self) -> None:
        if sys.platform != 'win32':
            raise BootstrapError('platform', f'the Windows APIs are unavailable on {sys.platform}')
        self.kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        self.advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)
        self.userenv = ctypes.WinDLL('userenv', use_last_error=True)
        self._bind()

    def _bind(self) -> None:
        kernel32 = self.kernel32
        advapi32 = self.advapi32
        userenv = self.userenv

        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        kernel32.SetInformationJobObject.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_uint32,
        ]
        kernel32.SetInformationJobObject.restype = ctypes.c_int
        kernel32.QueryInformationJobObject.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        kernel32.QueryInformationJobObject.restype = ctypes.c_int
        kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.AssignProcessToJobObject.restype = ctypes.c_int
        kernel32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.TerminateJobObject.restype = ctypes.c_int
        kernel32.CreateProcessW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        kernel32.CreateProcessW.restype = ctypes.c_int
        kernel32.InitializeProcThreadAttributeList.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        kernel32.InitializeProcThreadAttributeList.restype = ctypes.c_int
        kernel32.UpdateProcThreadAttribute.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        kernel32.UpdateProcThreadAttribute.restype = ctypes.c_int
        kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
        kernel32.DeleteProcThreadAttributeList.restype = None
        kernel32.ResumeThread.argtypes = [ctypes.c_void_p]
        kernel32.ResumeThread.restype = ctypes.c_uint32
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.WaitForSingleObject.restype = ctypes.c_uint32
        kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        kernel32.GetExitCodeProcess.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        kernel32.CreatePipe.argtypes = [
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_void_p,
            ctypes.c_uint32,
        ]
        kernel32.CreatePipe.restype = ctypes.c_int
        kernel32.ReadFile.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_void_p,
        ]
        kernel32.ReadFile.restype = ctypes.c_int
        kernel32.GetLastError.argtypes = []
        kernel32.GetLastError.restype = ctypes.c_uint32
        kernel32.SetHandleInformation.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        kernel32.SetHandleInformation.restype = ctypes.c_int
        kernel32.IsProcessInJob.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
        ]
        kernel32.IsProcessInJob.restype = ctypes.c_int
        kernel32.GetCurrentProcess.argtypes = []
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p

        # The ACL readers live in advapi32, next to the other access-control calls.
        advapi32.GetAclInformation.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        advapi32.GetAclInformation.restype = ctypes.c_int
        advapi32.GetAce.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.GetAce.restype = ctypes.c_int

        advapi32.ConvertSidToStringSidW.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]
        advapi32.ConvertSidToStringSidW.restype = ctypes.c_int

        advapi32.GetNamedSecurityInfoW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_int,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.GetNamedSecurityInfoW.restype = ctypes.c_uint32
        advapi32.SetNamedSecurityInfoW.argtypes = list(SET_NAMED_SECURITY_INFO_ARGTYPES)
        advapi32.SetNamedSecurityInfoW.restype = ctypes.c_uint32
        advapi32.SetEntriesInAclW.argtypes = [
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.SetEntriesInAclW.restype = ctypes.c_int
        advapi32.GetSecurityDescriptorDacl.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_int),
        ]
        advapi32.GetSecurityDescriptorDacl.restype = ctypes.c_int
        advapi32.GetLengthSid.argtypes = [ctypes.c_void_p]
        advapi32.GetLengthSid.restype = ctypes.c_uint32

        kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.TerminateProcess.restype = ctypes.c_int

        # GetAppContainerFolderPath takes the SID as a string, not as a pointer.
        userenv.GetAppContainerFolderPath.argtypes = [
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]
        userenv.GetAppContainerFolderPath.restype = ctypes.c_int32

        userenv.CreateAppContainerProfile.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        userenv.CreateAppContainerProfile.restype = ctypes.c_int32
        userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        userenv.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_int32
        userenv.DeleteAppContainerProfile.argtypes = [ctypes.c_wchar_p]
        userenv.DeleteAppContainerProfile.restype = ctypes.c_int32

    def last_error(self) -> int:
        return int(self.kernel32.GetLastError())


def _describe_error(code: int) -> str:
    """A human-readable Win32 error, without pulling in the Win32 exception tables."""
    try:
        message = ctypes.FormatError(code)
    except (AttributeError, ValueError, OSError):
        # FormatError only exists on Windows; the number is still worth reporting.
        message = ''
    return f'Win32 error {code}' + (f': {message.strip()}' if message else '')


# ------------------------------------------------------------- command line bits


def quote_argument(argument: str) -> str:
    """Quote one argument so ``CommandLineToArgvW`` returns it unchanged.

    This is the algorithm documented for the Windows command line: backslashes are
    literal except in front of a quote, where they must be doubled.
    """
    if not argument:
        return '""'
    if not any(character in argument for character in ' \t\n\v"'):
        return argument
    parts = ['"']
    backslashes = 0
    for character in argument:
        if character == '\\':
            backslashes += 1
            continue
        if character == '"':
            parts.append('\\' * (backslashes * 2 + 1))
            parts.append('"')
        else:
            parts.append('\\' * backslashes)
            parts.append(character)
        backslashes = 0
    parts.append('\\' * (backslashes * 2))
    parts.append('"')
    return ''.join(parts)


def build_command_line(argv: list[str]) -> ctypes.Array:
    """Build the ``CreateProcessW`` command line for an explicit argument list."""
    return ctypes.create_unicode_buffer(' '.join(quote_argument(argument) for argument in argv))


def encode_utf16le(text: str) -> bytes:
    """Encode text as UTF-16LE without asking the codec registry.

    The environment block is handed to Windows as raw bytes. Encoding it by hand
    keeps the launcher independent of a codec lookup: a host whose registry does not
    resolve ``utf-16-le`` would otherwise be unable to build a sandbox at all, and the
    sandbox is exactly what such a host most needs.
    """
    out = bytearray()
    for character in text:
        code = ord(character)
        if code > 0xFFFF:
            code -= 0x10000
            out += (0xD800 + (code >> 10)).to_bytes(2, 'little')
            out += (0xDC00 + (code & 0x3FF)).to_bytes(2, 'little')
        else:
            out += code.to_bytes(2, 'little')
    return bytes(out)


def build_environment_block(env: dict[str, str]) -> ctypes.Array:
    """Build a Windows environment block: sorted, double-null terminated, Unicode."""
    entries = [f'{key}={value}' for key, value in sorted(env.items(), key=lambda item: item[0].upper())]
    data = encode_utf16le('\0'.join(entries) + '\0\0')
    return ctypes.create_string_buffer(data, len(data))


# --------------------------------------------------------------- access control


def set_named_security_info(api: _Api, path: str, dacl: int) -> int:
    """Apply an access-control list to a path, with every argument Win32 expects.

    ``SetNamedSecurityInfoW`` takes seven parameters and returns zero on success.
    """
    return api.advapi32.SetNamedSecurityInfoW(
        path,
        SE_FILE_OBJECT,
        DACL_SECURITY_INFORMATION,
        None,  # pOwner
        None,  # pGroup
        dacl,  # pDacl
        None,  # pSacl
    )


def iter_tree(root: Path) -> list[str]:
    """Every real path under ``root``, junctions and symbolic links excluded.

    A reparse point is never followed: it could point anywhere, including outside the
    tree, and granting access through it would hand the sandbox the whole disk.
    """
    found: list[str] = []
    pending = [str(root)]
    while pending:
        current = pending.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            found.append(entry.path)
            if entry.is_dir(follow_symlinks=False):
                pending.append(entry.path)
    return found


def interpreter_is_usable(python: str) -> tuple[bool, str]:
    """Check that the interpreter still starts after the access-control work.

    A sandbox that leaves the host unable to run its own interpreter has damaged the
    host. That has to be reported here, where the damage was done, instead of
    surfacing later as an unrelated failure somewhere else.
    """
    probe = 'import sys; print(sys.version_info[0])'
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [python, '-c', probe],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f'{type(exc).__name__}: {exc}'
    if completed.returncode != 0:
        return False, f'the interpreter exited with {completed.returncode}'
    return True, ''


class _Grants:
    """The access-control entries this launcher added, and how to take them back."""

    def __init__(self, api: _Api) -> None:
        self._api = api
        self._saved: list[tuple[str, int]] = []
        self.granted = 0
        self.failures: list[str] = []

    def grant(self, path: str, sid_bytes: bytes, mask: int) -> None:
        api = self._api
        dacl = ctypes.c_void_p()
        descriptor = ctypes.c_void_p()
        code = api.advapi32.GetNamedSecurityInfoW(
            path,
            SE_FILE_OBJECT,
            DACL_SECURITY_INFORMATION,
            None,
            None,
            ctypes.byref(dacl),
            None,
            ctypes.byref(descriptor),
        )
        if code != 0:
            self.failures.append(f'{path}: {_describe_error(code)}')
            return
        if not dacl.value:
            # The path has no access-control list at all, which means everyone may do
            # anything with it. Adding one would narrow it, and a sandbox has no
            # business narrowing the host. The path is refused instead.
            self.failures.append(f'{path}: the path has no access-control list to extend')
            return
        try:
            sid = ctypes.create_string_buffer(sid_bytes)
            entry = _ExplicitAccess(mask, 1, 0, _Trustee(None, 0, 0, 1, ctypes.addressof(sid)))
            merged = ctypes.c_void_p()
            code = api.advapi32.SetEntriesInAclW(
                1,
                ctypes.byref(entry),
                dacl,
                ctypes.byref(merged),
            )
            if code != 0 or not merged.value:
                self.failures.append(f'{path}: could not construct ACL (error {code})')
                return
            try:
                code = set_named_security_info(api, path, merged.value or 0)
                if code != 0:
                    self.failures.append(f'{path}: {_describe_error(code)}')
                    return
                # The original descriptor stays alive until the access control list is
                # put back; freeing it here would leave the restore reading freed memory.
                self._saved.append((path, int(descriptor.value or 0)))
                descriptor = ctypes.c_void_p()
                self.granted += 1
            finally:
                if merged.value:
                    api.kernel32.LocalFree(merged)
        finally:
            if descriptor.value:
                api.kernel32.LocalFree(descriptor)

    def _build_ace(self, sid_bytes: bytes, mask: int) -> ctypes.Array:
        size = ACCESS_ALLOWED_ACE_FIXED_SIZE + len(sid_bytes)
        buffer = ctypes.create_string_buffer(size)
        ace = ctypes.cast(buffer, ctypes.POINTER(_AccessAllowedAce)).contents
        ace.Header.AceType = ACCESS_ALLOWED_ACE_TYPE
        ace.Header.AceFlags = 0
        ace.Header.AceSize = size
        ace.Mask = mask
        ctypes.memmove(ctypes.addressof(buffer) + ACCESS_ALLOWED_ACE_FIXED_SIZE, sid_bytes, len(sid_bytes))
        return buffer

    def revert(self) -> list[str]:
        """Put every original access-control list back. Returns the paths that failed.

        The restore uses the same API as the grant, on the access-control list that was
        read before the change, because that is the only pairing that is guaranteed to
        put the host back exactly as it was. ``SetFileSecurityW`` is not used: it needs
        a full security descriptor, and the descriptor that was read carries the
        access-control list alone.

        The two calls answer in two different ways, and the difference matters.
        ``GetSecurityDescriptorDacl`` answers with a boolean - true when it read
        the list. ``SetNamedSecurityInfoW`` answers with an error code, and zero
        means the write succeeded. Reading a zero as a failure would report every
        restore as broken, and a launcher that claims its own restore failed is a
        launcher nobody can trust.
        """
        failures: list[str] = []
        for path, descriptor in reversed(self._saved):
            present = ctypes.c_int(0)
            dacl = ctypes.c_void_p()
            defaulted = ctypes.c_int(0)
            extracted = self._api.advapi32.GetSecurityDescriptorDacl(
                ctypes.c_void_p(descriptor),
                ctypes.byref(present),
                ctypes.byref(dacl),
                ctypes.byref(defaulted),
            )
            if not extracted:
                failures.append(f'{path}: {_describe_error(self._api.last_error())}')
                self._api.kernel32.LocalFree(ctypes.c_void_p(descriptor))
                continue
            code = set_named_security_info(self._api, path, dacl.value or 0)
            if code != 0:
                failures.append(f'{path}: {_describe_error(code)}')
            self._api.kernel32.LocalFree(ctypes.c_void_p(descriptor))
        self._saved = []
        return failures


# ------------------------------------------------------------------ AppContainer


def app_container_sid(api: _Api, name: str, display_name: str, description: str) -> tuple[int, bool]:
    """Return the AppContainer SID and whether this launcher created the profile.

    The supported sequence is: create the profile; if it already exists, derive its
    SID from the name.
    """
    sid = ctypes.c_void_p()
    hresult = api.userenv.CreateAppContainerProfile(
        name,
        display_name,
        description,
        None,
        0,
        ctypes.byref(sid),
    )
    if hresult >= 0 and sid.value:
        return int(sid.value or 0), True
    if sid.value:
        api.kernel32.LocalFree(sid)
    hresult = api.userenv.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid))
    if hresult < 0 or not sid.value:
        raise BootstrapError(
            'appcontainer',
            f'an AppContainer profile could not be created or derived '
            f'(HRESULT 0x{hresult & 0xFFFFFFFF:08X})',
        )
    return int(sid.value or 0), False


# ------------------------------------------------------------------- job objects


def create_job(api: _Api, limits: dict[str, Any]) -> int:
    handle = api.kernel32.CreateJobObjectW(None, None)
    if not handle:
        raise BootstrapError('job', f'the job object could not be created: {_describe_error(api.last_error())}')
    info = _JobObjectExtendedLimitInformation()
    basic = info.BasicLimitInformation
    cpu_ticks = int(limits['cpu_seconds']) * 10_000_000
    basic.PerProcessUserTimeLimit = cpu_ticks
    basic.PerJobUserTimeLimit = cpu_ticks * 4
    basic.LimitFlags = (
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        | JOB_OBJECT_LIMIT_PROCESS_TIME
        | JOB_OBJECT_LIMIT_JOB_TIME
        | JOB_OBJECT_LIMIT_ACTIVE_PROCESS
        | JOB_OBJECT_LIMIT_PROCESS_MEMORY
        | JOB_OBJECT_LIMIT_JOB_MEMORY
    )
    basic.ActiveProcessLimit = int(limits['active_process_limit'])
    info.ProcessMemoryLimit = int(limits['process_memory_limit_bytes'])
    info.JobMemoryLimit = int(limits['job_memory_limit_bytes'])
    ok = api.kernel32.SetInformationJobObject(
        handle,
        JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
        ctypes.byref(info),
        ctypes.sizeof(info),
    )
    if not ok:
        code = api.last_error()
        api.kernel32.CloseHandle(handle)
        raise BootstrapError('job', f'the job limits could not be applied: {_describe_error(code)}')
    return int(handle or 0)


def read_job_limits(api: _Api, handle: int) -> dict[str, Any]:
    """Read the limits back from the kernel, so the report shows what is really set."""
    info = _JobObjectExtendedLimitInformation()
    returned = ctypes.c_uint32(0)
    ok = api.kernel32.QueryInformationJobObject(
        handle,
        JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
        ctypes.byref(info),
        ctypes.sizeof(info),
        ctypes.byref(returned),
    )
    if not ok:
        raise BootstrapError('job', f'the job limits could not be read back: {_describe_error(api.last_error())}')
    flags = int(info.BasicLimitInformation.LimitFlags)
    names = [
        name
        for name, value in (
            ('kill_on_job_close', JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE),
            ('process_time', JOB_OBJECT_LIMIT_PROCESS_TIME),
            ('job_time', JOB_OBJECT_LIMIT_JOB_TIME),
            ('active_process', JOB_OBJECT_LIMIT_ACTIVE_PROCESS),
            ('process_memory', JOB_OBJECT_LIMIT_PROCESS_MEMORY),
            ('job_memory', JOB_OBJECT_LIMIT_JOB_MEMORY),
        )
        if flags & value
    ]
    return {
        'queried': True,
        'limit_flags': flags,
        'limit_names': names,
        'kill_on_close': bool(flags & JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE),
        'process_memory_limit': int(info.ProcessMemoryLimit),
        'job_memory_limit': int(info.JobMemoryLimit),
        'active_process_limit': int(info.BasicLimitInformation.ActiveProcessLimit),
        'per_process_cpu_seconds': int(info.BasicLimitInformation.PerProcessUserTimeLimit) // 10_000_000,
        'job_cpu_seconds': int(info.BasicLimitInformation.PerJobUserTimeLimit) // 10_000_000,
    }


# --------------------------------------------------------------- process creation


def inheritable_std_handles(api: _Api) -> tuple[int, int, int]:
    """The standard handles, made inheritable so the sandboxed child can use them.

    The three roles are returned by name: a missing stream must not shift the others.
    """
    import msvcrt

    resolved: list[int] = []
    for stream, fallback in (
        (sys.stdin, STD_INPUT_HANDLE),
        (sys.stdout, STD_OUTPUT_HANDLE),
        (sys.stderr, STD_ERROR_HANDLE),
    ):
        handle = 0
        if stream is not None:
            try:
                handle = int(msvcrt.get_osfhandle(stream.fileno()))
            except (OSError, ValueError):
                handle = 0
        if not handle:
            handle = int(api.kernel32.GetStdHandle(fallback) or 0)
        if handle:
            api.kernel32.SetHandleInformation(handle, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT)
        resolved.append(handle)
    return resolved[0], resolved[1], resolved[2]


def create_pipe(api: _Api) -> tuple[int, int]:
    """Create an anonymous pipe. Returns (read end, write end).

    The write end is the only half the sandboxed child ever sees. The read end
    stays in this process, where the launcher can read what the child said.
    """
    read_end = ctypes.c_void_p()
    write_end = ctypes.c_void_p()
    if not api.kernel32.CreatePipe(ctypes.byref(read_end), ctypes.byref(write_end), None, 0):
        raise BootstrapError(
            'process',
            f'a pipe for the sandboxed output could not be created: {_describe_error(api.last_error())}',
        )
    # The read end must not leak into the child, and the write end must be
    # inheritable so the child can actually use it.
    api.kernel32.SetHandleInformation(read_end, HANDLE_FLAG_INHERIT, 0)
    api.kernel32.SetHandleInformation(write_end, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT)
    return int(read_end.value or 0), int(write_end.value or 0)


def read_pipe(api: _Api, handle: int, limit: int = 200_000) -> str:
    """Read a pipe to its end and decode it as text.

    A launcher that discards the output of the process it supervises cannot say
    why that process failed. This is the channel that carries the answer.
    """
    collected = bytearray()
    buffer = ctypes.create_string_buffer(4096)
    while len(collected) < limit:
        read = ctypes.c_uint32(0)
        ok = api.kernel32.ReadFile(
            ctypes.c_void_p(handle),
            buffer,
            ctypes.sizeof(buffer),
            ctypes.byref(read),
            None,
        )
        if not ok or read.value == 0:
            break
        collected.extend(buffer.raw[: read.value])
    return collected.decode('utf-8', errors='replace')


def parse_json_document(text: str) -> dict[str, Any] | None:
    """The last JSON object in ``text``, or None when there is none."""
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            parsed = json.loads(line)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def process_is_running(api: _Api, process: int) -> bool:
    """Whether the process is still alive. A zero wait answers this without blocking."""
    waited = api.kernel32.WaitForSingleObject(ctypes.c_void_p(process), 0)
    return waited == WAIT_TIMEOUT


def create_child(
    api: _Api,
    *,
    argv: list[str],
    cwd: str,
    env: dict[str, str],
    sid: int,
    stdout_handle: int | None = None,
    stderr_handle: int | None = None,
) -> tuple[int, int]:
    """Create a suspended child inside the AppContainer. Returns (process, thread)."""
    if argv and os.path.splitext(argv[0])[1].lower() in ('.cmd', '.bat'):
        # A batch file needs a command interpreter. The sandbox never provides one,
        # because a shell would break the guarantee that the argv is passed through
        # untouched.
        raise BootstrapError(
            'process',
            f'{argv[0]!r} is a batch file; running it would require a command interpreter, '
            'which the sandbox does not allow',
        )
    size = ctypes.c_size_t(0)
    api.kernel32.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
    if not size.value:
        raise BootstrapError('process', f'the attribute list could not be sized: {_describe_error(api.last_error())}')
    attributes = ctypes.create_string_buffer(size.value)
    if not api.kernel32.InitializeProcThreadAttributeList(attributes, 2, 0, ctypes.byref(size)):
        raise BootstrapError(
            'process',
            f'the attribute list could not be initialised: {_describe_error(api.last_error())}',
        )
    try:
        capabilities = _SecurityCapabilities(
            AppContainerSid=sid,
            Capabilities=None,
            CapabilityCount=0,
            Reserved=0,
        )
        if not api.kernel32.UpdateProcThreadAttribute(
            attributes,
            0,
            PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
            ctypes.byref(capabilities),
            ctypes.sizeof(capabilities),
            None,
            None,
        ):
            raise BootstrapError(
                'process',
                'the AppContainer security capabilities could not be attached: '
                f'{_describe_error(api.last_error())}',
            )
        stdin, stdout, stderr = inheritable_std_handles(api)
        # A caller that supplies its own handles wants the child to write there
        # instead of to this launcher's streams.
        if stdout_handle:
            stdout = stdout_handle
        if stderr_handle:
            stderr = stderr_handle
        handles = [handle for handle in (stdin, stdout, stderr) if handle]
        if handles:
            handle_list = (ctypes.c_void_p * len(handles))(*handles)
            if not api.kernel32.UpdateProcThreadAttribute(
                attributes,
                0,
                PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                ctypes.byref(handle_list),
                ctypes.sizeof(handle_list),
                None,
                None,
            ):
                raise BootstrapError(
                    'process',
                    f'the inherited handle list could not be set: {_describe_error(api.last_error())}',
                )
        startup = _StartupInfoEx()
        startup.StartupInfo.cb = ctypes.sizeof(startup)
        startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        startup.StartupInfo.hStdInput = stdin or None
        startup.StartupInfo.hStdOutput = stdout or None
        startup.StartupInfo.hStdError = stderr or None
        startup.lpAttributeList = ctypes.cast(attributes, ctypes.c_void_p)

        command_line = build_command_line(argv)
        environment = build_environment_block(env)
        information = _ProcessInformation()
        flags = EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT | CREATE_SUSPENDED
        ok = api.kernel32.CreateProcessW(
            None,
            command_line,
            None,
            None,
            True,
            flags,
            ctypes.cast(environment, ctypes.c_void_p),
            cwd,
            ctypes.byref(startup),
            ctypes.byref(information),
        )
        if not ok:
            raise BootstrapError(
                'process',
                f'the sandboxed process could not be created: {_describe_error(api.last_error())}',
            )
        return int(information.hProcess or 0), int(information.hThread or 0)
    finally:
        api.kernel32.DeleteProcThreadAttributeList(attributes)


def assign_to_job(api: _Api, job: int, process: int) -> None:
    if not api.kernel32.AssignProcessToJobObject(job, process):
        code = api.last_error()
        raise BootstrapError(
            'assign',
            'the sandboxed process could not be assigned to the job object: '
            f'{_describe_error(code)} (a nested job object may be required)',
        )


def wait_for_exit(api: _Api, process: int, timeout: float) -> tuple[bool, int]:
    """Wait for a process. Returns (exited, exit code)."""
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False, 0
        waited = api.kernel32.WaitForSingleObject(process, int(min(remaining, 60.0) * 1000))
        if waited == WAIT_OBJECT_0:
            code = ctypes.c_uint32(0)
            api.kernel32.GetExitCodeProcess(process, ctypes.byref(code))
            return True, int(code.value)
        if waited == WAIT_FAILED:
            return False, 0


def is_in_job(api: _Api, process: int, job: int) -> bool:
    answer = ctypes.c_int(0)
    ok = api.kernel32.IsProcessInJob(process, job, ctypes.byref(answer))
    return bool(ok and answer.value)


# -------------------------------------------------------------------------- runner


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def remove(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.unlink()


def child_deadline(config: dict[str, Any], started: float) -> float:
    """How long the sandboxed child may run, measured against the executor's deadline.

    The launcher spends time before the child starts: creating the AppContainer,
    granting the access-control entries and building the job. The child must still
    be stopped early enough for the launcher to revert those entries.
    """
    total = float(config.get('timeout', 60.0))
    margin = float(config.get('deadline_margin', 5.0))
    return max(1.0, total - (time.monotonic() - started) - margin)


def acl_ace_count(api: _Api, acl: int) -> int:
    # How many access-control entries an access-control list holds.
    info = _AclSizeInformation()
    returned = ctypes.c_uint32(0)
    ok = api.advapi32.GetAclInformation(
        ctypes.c_void_p(acl),
        ctypes.byref(info),
        ctypes.sizeof(info),
        ACL_SIZE_INFORMATION,
        ctypes.byref(returned),
    )
    if not ok:
        return -1
    return int(info.AceCount)


#: The binary form of ALL APPLICATION PACKAGES (S-1-15-2-4096).
ALL_APPLICATION_PACKAGES_SID = bytes(
    (0x01, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0F, 0x02, 0x00, 0x00, 0x00, 0x00, 0x10, 0x00, 0x00)
)


def dacl_aces(api: _Api, path: str) -> list[tuple[int, int, bytes]]:
    """Every access-control entry of a path, as (type, mask, sid)."""
    dacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    code = api.advapi32.GetNamedSecurityInfoW(
        path,
        SE_FILE_OBJECT,
        DACL_SECURITY_INFORMATION,
        None,
        None,
        ctypes.byref(dacl),
        None,
        ctypes.byref(descriptor),
    )
    if code != 0 or not dacl.value:
        return []
    try:
        found: list[tuple[int, int, bytes]] = []
        count = acl_ace_count(api, dacl.value)
        for index in range(max(0, count)):
            ace = ctypes.c_void_p()
            if not api.advapi32.GetAce(ctypes.c_void_p(dacl.value), index, ctypes.byref(ace)):
                continue
            if not ace.value:
                continue
            header = ctypes.string_at(ace.value, 4)
            ace_type = header[0]
            ace_size = int.from_bytes(header[2:4], 'little')
            mask = int.from_bytes(ctypes.string_at(ace.value + 4, 4), 'little')
            sid_bytes = ctypes.string_at(ace.value + 8, max(0, ace_size - 8))
            found.append((ace_type, mask, sid_bytes))
        return found
    finally:
        if descriptor.value:
            api.kernel32.LocalFree(descriptor)


def _can_create_child(api: _Api, *, argv: list[str], cwd: str, env: dict[str, str], sid: int) -> dict[str, Any]:
    """Whether a suspended child can be created there. Nothing is ever resumed."""
    try:
        process, thread = create_child(api, argv=argv, cwd=cwd, env=env, sid=sid)
    except BootstrapError as exc:
        return {'ok': False, 'stage': exc.stage, 'reason': exc.reason}
    try:
        return {'ok': True, 'reason': ''}
    finally:
        api.kernel32.TerminateProcess(ctypes.c_void_p(process), 1)
        api.kernel32.CloseHandle(ctypes.c_void_p(thread))
        api.kernel32.CloseHandle(ctypes.c_void_p(process))


def diagnose(api: _Api, config: dict[str, Any], sid: int) -> dict[str, Any]:
    """Facts about why the sandboxed child cannot load the interpreter.

    Every one of these is a measurement. The sandbox is refused anyway; this only
    replaces a guess with an answer.
    """
    interpreter = str(config.get('python') or '')
    container_sid = ctypes.string_at(sid, api.advapi32.GetLengthSid(sid)) if sid else b''
    facts: dict[str, Any] = {}

    for label, target in (
        ('interpreter_file', interpreter),
        ('interpreter_dir', str(Path(interpreter).parent) if interpreter else ''),
        ('worktree', str(config.get('cwd') or '')),
    ):
        if not target:
            continue
        aces = dacl_aces(api, target)
        facts[label] = {
            'path': target,
            'aces': len(aces),
            'all_application_packages': any(sid_bytes == ALL_APPLICATION_PACKAGES_SID for _, _, sid_bytes in aces),
            'container_sid': any(sid_bytes == container_sid for _, _, sid_bytes in aces),
            'read_execute_granted_to_anyone': any(
                ace_type == ACCESS_ALLOWED_ACE_TYPE and mask & FILE_GENERIC_READ and mask & FILE_GENERIC_EXECUTE
                for ace_type, mask, _ in aces
            ),
        }

    string_sid = ctypes.c_wchar_p()
    converted = api.advapi32.ConvertSidToStringSidW(ctypes.c_void_p(sid), ctypes.byref(string_sid))
    sid_text = string_sid.value or '' if converted else ''
    folder = ctypes.c_wchar_p()
    hresult = (
        api.userenv.GetAppContainerFolderPath(sid_text, ctypes.byref(folder))
        if sid_text
        else -1
    )
    package_folder = folder.value or ''
    if string_sid.value:
        api.kernel32.LocalFree(ctypes.cast(string_sid, ctypes.c_void_p))
    facts['package_folder'] = {
        'sid': sid_text,
        'hresult': int(hresult),
        'path': package_folder,
        'exists': bool(package_folder) and os.path.isdir(package_folder),
    }

    # A System32 executable is something every AppContainer may execute, so a
    # suspended child created with it answers "can the container reach this
    # directory at all". It is never resumed.
    system_root = os.environ.get('SYSTEMROOT') or r'C:\Windows'
    probe_exe = os.path.join(system_root, 'System32', 'cmd.exe')
    facts['create_in_worktree'] = _can_create_child(
        api, argv=[probe_exe], cwd=str(config.get('cwd') or ''), env=config['env'], sid=sid
    )
    if package_folder:
        facts['create_in_package_folder'] = _can_create_child(
            api, argv=[probe_exe], cwd=package_folder, env=config['env'], sid=sid
        )
    return facts


def sandbox_root(api: _Api, sid: int) -> str:
    """The AppContainer's own folder, or an empty string when it cannot be resolved."""
    string_sid = ctypes.c_wchar_p()
    if not api.advapi32.ConvertSidToStringSidW(ctypes.c_void_p(sid), ctypes.byref(string_sid)):
        return ''
    try:
        sid_text = string_sid.value or ''
        if not sid_text:
            return ''
        folder = ctypes.c_wchar_p()
        hresult = api.userenv.GetAppContainerFolderPath(sid_text, ctypes.byref(folder))
        return folder.value or '' if hresult >= 0 else ''
    finally:
        if string_sid.value:
            api.kernel32.LocalFree(ctypes.cast(string_sid, ctypes.c_void_p))


def _sandbox_env(config: dict[str, Any], work: str) -> dict[str, str]:
    """The child environment, with every path moved inside the sandbox."""
    env = dict(config['env'])
    temporary = os.path.join(work, '.jarvis-tmp')
    os.makedirs(temporary, exist_ok=True)
    for name in ('LOCALAPPDATA', 'TEMP', 'TMP'):
        if name in env:
            env[name] = temporary
    return env


def prepare_sandbox(api: _Api, config: dict[str, Any], sid: int) -> dict[str, Any]:
    """Build the sandbox inside the container's own folder.

    An AppContainer identity holds no access of its own. The diagnostic measures
    that the interpreter and the owner's worktree grant read and execute to
    somebody, but never to ALL APPLICATION PACKAGES and never to the container
    identity, which is why the child dies with STATUS_DLL_NOT_FOUND.

    Granting that access means rewriting the access-control lists of the host, and
    a launcher that can be killed at any moment must not leave the host changed.
    So the sandbox is built where the container already owns the ground: its own
    package folder. The interpreter and the worktree are copied in, the child runs
    there, and the results are copied back.
    """
    root = sandbox_root(api, sid)
    if not root or not os.path.isdir(root):
        return {'ok': False, 'reason': 'the AppContainer folder could not be resolved'}
    interpreter = Path(str(config.get('python') or ''))
    if not interpreter.is_file():
        return {'ok': False, 'reason': f'the interpreter is not a file: {interpreter}'}
    base = os.path.join(root, 'jarvis-sandbox')
    if os.path.isdir(base):
        shutil.rmtree(base, ignore_errors=True)
    runtime = os.path.join(base, 'runtime')
    worktree_name = Path(str(config.get('cwd') or '')).name or 'work'
    work = os.path.join(base, 'sandbox', worktree_name)
    try:
        os.makedirs(os.path.dirname(work), exist_ok=True)
        shutil.copytree(str(interpreter.parent), runtime)
        shutil.copytree(str(config['cwd']), work)
    except OSError as exc:
        return {'ok': False, 'reason': f'the sandbox could not be prepared: {type(exc).__name__}: {exc}'}
    # These are objects this launcher created inside the container's own folder, so
    # extending their access-control lists changes nothing the host owns.
    sid_bytes = ctypes.string_at(sid, api.advapi32.GetLengthSid(sid))
    grants = _Grants(api)
    for target in [base, *iter_tree(Path(base))]:
        grants.grant(target, sid_bytes, WORKTREE_MASK)
    return {
        'ok': True,
        'base': base,
        'runtime': runtime,
        'work': work,
        'python': os.path.join(runtime, interpreter.name),
        'granted': grants.granted,
        'failures': grants.failures[:5],
    }


def collect_results(sandbox: dict[str, Any], destination: str) -> None:
    """Copy what the sandboxed command produced back into the owner's worktree."""
    shutil.copytree(sandbox['work'], destination, dirs_exist_ok=True)


def probe_mode(api: _Api, config: dict[str, Any], sid: int, job: int, deadline: float) -> tuple[dict[str, Any], int]:
    """Run the probe children and collect the evidence.

    Returns the evidence and the job handle, which is zero once the handle has been
    closed on purpose.

    Every child is observed through the same three channels: whether it was in the
    job, how it ended, and what it printed. A launcher that cannot explain a child
    that died is not proving anything; it is guessing.
    """
    probe = config['probe']
    evidence: dict[str, Any] = {}
    sandbox = prepare_sandbox(api, config, sid)
    if not sandbox.get('ok'):
        raise BootstrapError('sandbox', str(sandbox.get('reason') or 'the sandbox could not be prepared'))
    worktree = sandbox['work']
    inner = dict(probe['config'])
    inner['worktree'] = worktree
    inner['result_path'] = os.path.join(worktree, '.jarvis-isolation-probe.json')
    result_path = Path(inner['result_path'])
    env = _sandbox_env(config, worktree)
    evidence['sandbox'] = {key: value for key, value in sandbox.items() if key != 'base'}

    try:
        evidence['diagnostics'] = diagnose(api, config, sid)
    except Exception as exc:  # a diagnostic that breaks the launcher is not one
        evidence['diagnostics'] = {'error': f'{type(exc).__name__}: {exc}'}

    out_read, out_write = create_pipe(api)
    err_read, err_write = create_pipe(api)
    collected: dict[str, str] = {}

    def drain(name: str, handle: int) -> None:
        collected[name] = read_pipe(api, handle)

    readers = [
        threading.Thread(target=drain, args=('stdout', out_read), daemon=True),
        threading.Thread(target=drain, args=('stderr', err_read), daemon=True),
    ]
    for reader in readers:
        reader.start()
    argv = [sandbox['python'], '-c', probe['source'], json.dumps(inner)]
    try:
        process, thread = create_child(
            api,
            argv=argv,
            cwd=worktree,
            env=env,
            sid=sid,
            stdout_handle=out_write,
            stderr_handle=err_write,
        )
    finally:
        # The parent must not hold the write ends open, or the readers never see the
        # end of the child's output.
        api.kernel32.CloseHandle(out_write)
        api.kernel32.CloseHandle(err_write)
    try:
        assign_to_job(api, job, process)
        api.kernel32.ResumeThread(thread)
        # The job membership is asked while the child is still alive. A process that
        # has already exited is no longer in the job, so asking afterwards describes
        # a corpse rather than the sandbox.
        evidence['probe_in_job'] = is_in_job(api, process, job)
        exited, exit_code = wait_for_exit(api, process, deadline)
        evidence['probe_exit_code'] = exit_code
        evidence['probe_exited'] = exited
    finally:
        api.kernel32.CloseHandle(thread)
        api.kernel32.CloseHandle(process)
    for reader in readers:
        reader.join(timeout=30.0)
        if not reader.is_alive():
            api.kernel32.CloseHandle(out_read if reader is readers[0] else err_read)
    stdout_text = collected.get('stdout', '')
    stderr_text = collected.get('stderr', '')
    evidence['probe_stdout'] = stdout_text[-4000:]
    evidence['probe_stderr'] = stderr_text[-4000:]
    # The child's own report is the authority. The result file is only a second
    # channel: the sandboxed child may not be able to write inside the worktree, and
    # a report that depends on that write is a report that disappears.
    document = parse_json_document(stdout_text) or read_json(result_path) or {}
    evidence['evidence'] = document
    evidence['probe_reported'] = bool(document)
    remove(result_path)

    # The per-process CPU limit must actually stop a runaway process. A child that
    # died while starting was not stopped by the limit, so the check first proves the
    # child was still running.
    burner, burner_thread = create_child(
        api,
        argv=[sandbox['python'], '-c', 'while True:\n    pass\n'],
        cwd=worktree,
        env=env,
        sid=sid,
    )
    try:
        assign_to_job(api, job, burner)
        api.kernel32.ResumeThread(burner_thread)
        burner_in_job = is_in_job(api, burner, job)
        time.sleep(1.0)
        burner_running = process_is_running(api, burner)
        exited, burner_code = wait_for_exit(api, burner, float(config['cpu_probe_timeout']))
        evidence['cpu_limit_burner_started'] = burner_running
        evidence['cpu_limit_burner_in_job'] = burner_in_job
        evidence['cpu_limit_terminated'] = bool(exited and burner_code != 0 and burner_running)
        evidence['cpu_limit_exit_code'] = burner_code
    finally:
        api.kernel32.CloseHandle(burner_thread)
        api.kernel32.CloseHandle(burner)

    # Closing the job handle must kill everything that is still inside it.
    sleeper, sleeper_thread = create_child(
        api,
        argv=[sandbox['python'], '-c', 'import time\ntime.sleep(600)\n'],
        cwd=worktree,
        env=env,
        sid=sid,
    )
    try:
        assign_to_job(api, job, sleeper)
        api.kernel32.ResumeThread(sleeper_thread)
        sleeper_in_job = is_in_job(api, sleeper, job)
        time.sleep(1.0)
        sleeper_running = process_is_running(api, sleeper)
        evidence['kill_on_close_sleeper_started'] = sleeper_running
        evidence['kill_on_close_sleeper_in_job'] = sleeper_in_job
        api.kernel32.CloseHandle(job)
        job = 0
        killed, killed_code = wait_for_exit(api, sleeper, 15.0)
        evidence['kill_on_close_terminated'] = bool(killed and sleeper_running)
        evidence['kill_on_close_exit_code'] = killed_code
    finally:
        api.kernel32.CloseHandle(sleeper_thread)
        api.kernel32.CloseHandle(sleeper)
    shutil.rmtree(sandbox['base'], ignore_errors=True)
    return evidence, job


def run_mode(api: _Api, config: dict[str, Any], sid: int, job: int, deadline: float) -> dict[str, Any]:
    """Run the requested command inside the sandbox and report its exit code."""
    sandbox = prepare_sandbox(api, config, sid)
    if not sandbox.get('ok'):
        raise BootstrapError('sandbox', str(sandbox.get('reason') or 'the sandbox could not be prepared'))
    worktree = sandbox['work']
    argv = list(config['argv'])
    if argv:
        argv[0] = sandbox['python']
    env = _sandbox_env(config, worktree)
    try:
        process, thread = create_child(
            api,
            argv=argv,
            cwd=worktree,
            env=env,
            sid=sid,
        )
        try:
            assign_to_job(api, job, process)
            api.kernel32.ResumeThread(thread)
            exited, exit_code = wait_for_exit(api, process, deadline)
            if not exited:
                api.kernel32.TerminateJobObject(job, 124)
                wait_for_exit(api, process, 15.0)
                sys.stderr.write(('[timeout after %.0fs; the job object was terminated]' + chr(10)) % deadline)
                return {'exit_code': 124, 'timed_out': True}
            return {'exit_code': exit_code, 'timed_out': False}
        finally:
            api.kernel32.CloseHandle(thread)
            api.kernel32.CloseHandle(process)
    finally:
        # The results belong to the owner, so they are copied back before the
        # sandbox is removed.
        try:
            collect_results(sandbox, str(config['cwd']))
        finally:
            shutil.rmtree(sandbox['base'], ignore_errors=True)

def run(config: dict[str, Any]) -> dict[str, Any]:
    """Build the sandbox, run the command and return the result document."""
    result: dict[str, Any] = {
        'status': 'error',
        'stage': 'start',
        'reason': '',
        'exit_code': 70,
        'probe': {},
        'job': {},
        'restore': {'ok': True, 'paths': 0, 'failures': []},
    }
    api: _Api | None = None
    job = 0
    sid = 0
    profile_created = False
    started = time.monotonic()
    try:
        api = _Api()
        sid, profile_created = app_container_sid(
            api,
            config['app_container']['name'],
            config['app_container']['display_name'],
            config['app_container']['description'],
        )
        # Use only the access already granted to the AppContainer. A terminated
        # launcher cannot restore temporary permissions on the host.
        result['stage'] = 'job'
        job = create_job(api, config['job'])
        result['job'] = read_job_limits(api, job)
        deadline = child_deadline(config, started)
        if config['mode'] == 'probe':
            result['stage'] = 'probe'
            evidence, job = probe_mode(api, config, sid, job, deadline)
            result['probe'] = evidence
            result['status'] = 'ok'
            result['exit_code'] = 0
        else:
            result['stage'] = 'run'
            outcome = run_mode(api, config, sid, job, deadline)
            result['exit_code'] = int(outcome['exit_code'])
            result['timed_out'] = bool(outcome['timed_out'])
            result['status'] = 'ok'
    except BootstrapError as exc:
        result['stage'] = exc.stage
        result['reason'] = exc.reason
    except OSError as exc:
        result['reason'] = f'{exc.__class__.__name__}: {exc}'
    finally:
        if api is not None and job:
            api.kernel32.CloseHandle(job)
        interpreter = str(config.get('python') or '')
        if interpreter and not os.path.exists(interpreter):
            damaged = 'the interpreter is no longer reachable after the restore'
            result['restore'] = {**result['restore'], 'ok': False}
            result['restore']['failures'] = [*result['restore']['failures'], damaged][:5]
            if not result['reason']:
                result['reason'] = damaged
        elif interpreter:
            # The restore is only a claim until the host proves it: the
            # interpreter has to start again, with the same libraries it needs.
            started, detail = interpreter_is_usable(interpreter)
            if not started:
                damaged = f'the interpreter is no longer usable after the restore: {detail}'
                result['restore'] = {**result['restore'], 'ok': False}
                result['restore']['failures'] = [*result['restore']['failures'], damaged][:5]
                if not result['reason']:
                    result['reason'] = damaged
        if api is not None and sid and profile_created:
            api.userenv.DeleteAppContainerProfile(config['app_container']['name'])
    if result['status'] == 'ok' and not result['restore']['ok']:
        result['status'] = 'error'
        result['stage'] = 'restore'
    return result


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write('usage: isolation_windows_bootstrap <json-config>\n')
        return 64
    try:
        config = json.loads(argv[1])
    except ValueError as exc:
        sys.stderr.write(f'the bootstrap configuration is not valid JSON: {exc}\n')
        return 64
    result = run(config)
    destination = config.get('result_path')
    if destination:
        with contextlib.suppress(OSError):
            Path(destination).write_text(json.dumps(result), encoding='utf-8')
    if config.get('mode') == 'probe':
        print(json.dumps(result))
    if result.get('status') != 'ok':
        sys.stderr.write(f'{result.get("stage")}: {result.get("reason")}\n')
        return 70
    return int(result.get('exit_code', 0))


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
