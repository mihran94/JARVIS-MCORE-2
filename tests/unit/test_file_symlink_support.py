"""Unsupported link creation must not hide a security assertion or another IO error."""

import errno
from types import SimpleNamespace

import pytest

from support import make_file_symlink_or_skip


@pytest.mark.parametrize('code', [1314, errno.ENOSYS, errno.EOPNOTSUPP])
def test_only_known_unavailable_creation_is_reported_as_skip(code):
    error = OSError(errno.EPERM if code == 1314 else code, 'fixture')
    if code == 1314:
        error.winerror = 1314

    def unavailable(target):
        raise error

    with pytest.raises(pytest.skip.Exception, match='symlink creation'):
        make_file_symlink_or_skip(SimpleNamespace(symlink_to=unavailable), object())


@pytest.mark.parametrize('code', [errno.EACCES, errno.EPERM, errno.EIO, errno.EEXIST, errno.ENOENT])
def test_other_creation_errors_are_not_hidden(code):
    error = OSError(code, 'fixture')

    def broken(target):
        raise error

    with pytest.raises(OSError) as failure:
        make_file_symlink_or_skip(SimpleNamespace(symlink_to=broken), object())
    assert failure.value is error


def test_success_does_not_skip_or_replace_the_requested_target():
    calls = []
    target = object()
    make_file_symlink_or_skip(SimpleNamespace(symlink_to=calls.append), target)
    assert calls == [target]
