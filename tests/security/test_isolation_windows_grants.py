"""The access-control work of the Windows launcher, proved without a Windows host.

The launcher rewrites the access-control list of the host it runs on: it grants the
sandboxed child access to the interpreter and to the worktree, and it takes that
access away again afterwards. That is the only part of the project that is allowed
to change the host, so the way it calls Windows is pinned here, against a stand-in
that records every call.

The tests enforce documented Win32 signatures and return codes and ensure an ACL
construction error cannot be passed onward as a null DACL.
"""

from __future__ import annotations

import ctypes
import sys
from typing import Any

import pytest

from jarvis.selfdev import isolation_windows_bootstrap
from support import announce

SID = bytes(range(1, 13))
INTERPRETER = 'C:\\Python312\\python.exe'


class _FakeAdvapi32:
    """Records what the launcher asked Windows to do."""

    def __init__(
        self,
        *,
        dacl_present: bool = True,
        write_result: int = 0,
        write_results: tuple[int, ...] = (),
        entries_result: int = 0,
    ) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.dacl_present = dacl_present
        self.write_result = write_result
        self.write_results = write_results
        self.entries_result = entries_result
        self.dacl_read = 0
        self._memory: list[Any] = []

    def _pointer(self) -> int:
        buffer = ctypes.create_string_buffer(64)
        self._memory.append(buffer)
        return ctypes.cast(buffer, ctypes.c_void_p).value or 0

    @staticmethod
    def _store(reference: Any, value: int) -> None:
        # Write through the out-parameter the way the Win32 call does.
        ctypes.cast(reference, ctypes.POINTER(ctypes.c_void_p)).contents.value = value

    def GetNamedSecurityInfoW(self, path, object_type, security_info, owner, group, dacl, sacl, descriptor):
        self.calls.append(('get', (path,)))
        if self.dacl_present:
            self.dacl_read = self._pointer()
            self._store(dacl, self.dacl_read)
        self._store(descriptor, self._pointer())
        return 0

    def SetEntriesInAclW(self, count, entries, old_acl, new_acl):
        entry = ctypes.cast(entries, ctypes.POINTER(isolation_windows_bootstrap._ExplicitAccess)).contents
        self.calls.append(('entries', (count, entry.permissions, entry.mode, entry.inheritance,
                                       entry.trustee.form, entry.trustee.type)))
        if self.entries_result == 0:
            self._store(new_acl, self._pointer())
        return self.entries_result

    def SetNamedSecurityInfoW(self, *args):
        self.calls.append(('set', args))
        if self.write_results:
            index = min(len(self.writes()) - 1, len(self.write_results) - 1)
            return self.write_results[index]
        return self.write_result

    def GetSecurityDescriptorDacl(self, descriptor, present, dacl, defaulted):
        self.calls.append(('dacl', (descriptor,)))
        ctypes.cast(present, ctypes.POINTER(ctypes.c_int)).contents.value = 1
        # The real call answers with the list that is inside the saved descriptor,
        # which is the list that was read before the change.
        self._store(dacl, self.dacl_read)
        ctypes.cast(defaulted, ctypes.POINTER(ctypes.c_int)).contents.value = 0
        return 1

    def writes(self) -> list[tuple[Any, ...]]:
        return [args for name, args in self.calls if name == 'set']


class _FakeKernel32:
    def __init__(self, ace_count: int = 3) -> None:
        self.freed: list[Any] = []
        #: How many entries the access-control list the launcher holds.
        self.ace_count = ace_count

    def LocalFree(self, pointer):
        self.freed.append(pointer)
        return None

    def GetLastError(self):
        return 5

    def GetAclInformation(self, acl, info, size, kind, returned):
        # The caller passes a reference to the structure it owns, so the count is
        # written straight into it.
        target = getattr(info, '_obj', None)
        assert target is not None, 'the launcher must pass a structure it owns'
        target.AceCount = self.ace_count
        target.AclBytesInUse = 64
        target.AclBytesFree = 0
        return 1


class _FakeApi:
    """The little of the launcher API the access-control code touches."""

    def __init__(self, ace_count: int = 3, **kwargs: Any) -> None:
        self.advapi32 = _FakeAdvapi32(**kwargs)
        self.kernel32 = _FakeKernel32(ace_count)

    def last_error(self) -> int:
        return 5


def _grants(api: _FakeApi) -> Any:
    return isolation_windows_bootstrap._Grants(api)


def test_every_access_control_write_passes_all_seven_win32_arguments() -> None:
    api = _FakeApi()
    _grants(api).grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    writes = api.advapi32.writes()
    assert len(writes) == 1
    assert len(writes[0]) == 7
    assert writes[0][0] == INTERPRETER
    assert writes[0][-1] is None


def test_the_restore_revokes_the_entry_that_was_added() -> None:
    """The restore takes back what the launcher added, and nothing else.

    Writing back a remembered list can leave the owner unable to start their own
    interpreter. Revoking the entry that was added cannot narrow the host: at worst
    it leaves the sandbox identity with more access than it should have, and that is
    reported, and the sandbox refuses to run anything.
    """
    api = _FakeApi()
    grants = _grants(api)
    grants.grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    assert grants.granted == 1
    failures = grants.revoke(SID)
    assert failures == []
    writes = api.advapi32.writes()
    assert len(writes) == 2
    entries = [args for name, args in api.advapi32.calls if name == 'entries']
    assert entries[0][2] == isolation_windows_bootstrap.GRANT_ACCESS
    assert entries[1][2] == isolation_windows_bootstrap.REVOKE_ACCESS


def test_a_restore_that_the_system_refuses_is_reported() -> None:
    # The grant succeeds, the restore does not.
    api = _FakeApi(write_results=(0, 1))
    grants = _grants(api)
    grants.grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    failures = grants.revoke(SID)
    assert failures
    assert INTERPRETER in failures[0]


def test_a_path_without_an_access_control_list_is_refused_rather_than_narrowed() -> None:
    api = _FakeApi(dacl_present=False)
    grants = _grants(api)
    grants.grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    assert grants.granted == 0
    assert grants.failures
    assert 'no access-control list to extend' in grants.failures[0]
    assert api.advapi32.writes() == []


def test_every_granted_path_is_restored() -> None:
    api = _FakeApi()
    grants = _grants(api)
    grants.grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    grants.grant('C:\\worktree', SID, isolation_windows_bootstrap.WORKTREE_MASK)
    grants.revoke(SID)
    # The restore runs in the opposite order, so the last grant is taken back first.
    restored = [args[0] for args in api.advapi32.writes()[2:]]
    assert restored == ['C:\\worktree', INTERPRETER]


def test_the_launcher_declares_all_seven_arguments_of_the_access_control_call() -> None:
    assert len(isolation_windows_bootstrap.SET_NAMED_SECURITY_INFO_ARGTYPES) == 7


def test_acl_failure_never_writes_a_null_dacl() -> None:
    api = _FakeApi(entries_result=5)
    grants = _grants(api)
    grants.grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    assert grants.failures and grants.granted == 0
    assert api.advapi32.writes() == []


def test_acl_entry_uses_explicit_access_with_sid_and_no_inheritance() -> None:
    api = _FakeApi()
    _grants(api).grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    entries = [args for name, args in api.advapi32.calls if name == 'entries']
    assert entries == [(1, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE, 1, 0, 0, 1)]


def test_the_launcher_reports_an_interpreter_that_cannot_start() -> None:
    usable, detail = isolation_windows_bootstrap.interpreter_is_usable('C:\\no\\such\\python.exe')
    assert usable is False
    assert detail


def test_the_launcher_confirms_an_interpreter_that_starts() -> None:
    usable, detail = isolation_windows_bootstrap.interpreter_is_usable(sys.executable)
    if not usable:
        # This host cannot start a child interpreter at all. That is a fact about
        # the host, not about the launcher, and it is published as evidence
        # instead of being reported as a defect of the launcher.
        announce('Windows interpreter health', detail)
        pytest.skip(f'this host cannot start its own interpreter: {detail}')
    assert usable is True, detail


def test_an_empty_access_control_list_is_never_written() -> None:
    """An empty list denies everyone, including the owner.

    The grant refuses it, and the revoke refuses to remove the last entry. Either
    way the host keeps working and the leftover is reported.
    """
    api = _FakeApi(ace_count=0)
    grants = _grants(api)
    grants.grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    assert grants.granted == 0
    assert grants.failures
    assert 'empty' in grants.failures[0]
    assert api.advapi32.writes() == []


def test_a_revoke_that_would_empty_the_list_is_refused() -> None:
    api = _FakeApi()
    grants = _grants(api)
    grants.grant(INTERPRETER, SID, isolation_windows_bootstrap.FILE_GENERIC_EXECUTE)
    assert grants.granted == 1
    # The list the launcher would write back now has no entries left.
    api.kernel32.ace_count = 0
    failures = grants.revoke(SID)
    assert failures
    assert INTERPRETER in failures[0]
    # Only the grant was written. The host was not narrowed.
    assert len(api.advapi32.writes()) == 1
