"""The owner-private credential file: it stores a secret and never reveals it."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

from jarvis.core.credential_file import FileCredentialStore
from jarvis.core.errors import UnsafePath, ValidationFailed
from jarvis.voice.credentials import CREDENTIAL_ENV_VARS


def test_a_credential_round_trips_through_the_file(tmp_path: Path) -> None:
    store = FileCredentialStore(tmp_path / 'credentials.json')
    assert store.has('gemini_live') is False
    assert store.get('gemini_live') is None
    assert store.provider_ids() == ()

    store.set('gemini_live', 'secret-value')
    assert store.has('gemini_live') is True
    assert store.get('gemini_live') == 'secret-value'
    assert store.provider_ids() == ('gemini_live',)

    # A second store reads the same file, so the secret survives a restart.
    assert FileCredentialStore(tmp_path / 'credentials.json').get('gemini_live') == 'secret-value'


def test_the_file_is_owner_private(tmp_path: Path) -> None:
    path = tmp_path / 'credentials.json'
    FileCredentialStore(path).set('groq', 'secret-value')
    mode = stat.S_IMODE(os.stat(path).st_mode)
    if sys.platform == 'win32':
        # Windows does not honour POSIX mode bits: the protection there is the access
        # control list the file inherits from the owner's private data directory, and
        # the store never widens it. What must hold on every platform is that the owner
        # can still rewrite the file, so clearing a credential works.
        assert mode & stat.S_IWUSR, f'the owner cannot rewrite the credential file: {oct(mode)}'
        return
    assert mode == 0o600, f'the credential file is {oct(mode)}, not owner-only'


def test_the_secret_never_appears_in_a_representation(tmp_path: Path) -> None:
    store = FileCredentialStore(tmp_path / 'credentials.json')
    store.set('minimax', 'super-secret')
    assert 'super-secret' not in repr(store)
    assert 'super-secret' not in str(store)


def test_an_empty_credential_is_refused(tmp_path: Path) -> None:
    store = FileCredentialStore(tmp_path / 'credentials.json')
    with pytest.raises(ValidationFailed):
        store.set('openai', '')
    with pytest.raises(ValidationFailed):
        store.set('openai', '   ')
    assert store.has('openai') is False


def test_a_symlink_is_refused(tmp_path: Path) -> None:
    real = tmp_path / 'real.json'
    real.write_text('{}', encoding='utf-8')
    link = tmp_path / 'credentials.json'
    try:
        link.symlink_to(real)
    except (OSError, NotImplementedError):  # pragma: no cover - a host without links
        pytest.skip('this host cannot create a symbolic link')
    store = FileCredentialStore(link)
    with pytest.raises(UnsafePath):
        store.get('gemini_live')
    with pytest.raises(UnsafePath):
        store.set('gemini_live', 'secret-value')


def test_clearing_forgets_a_credential_and_reports_whether_one_was_there(tmp_path: Path) -> None:
    store = FileCredentialStore(tmp_path / 'credentials.json')
    store.set('gemini_live', 'secret-value')
    assert store.clear('gemini_live') is True
    assert store.has('gemini_live') is False
    assert store.clear('gemini_live') is False


def test_a_missing_or_damaged_file_is_an_absent_credential_not_an_error(tmp_path: Path) -> None:
    store = FileCredentialStore(tmp_path / 'credentials.json')
    assert store.has('gemini_live') is False
    (tmp_path / 'credentials.json').write_text('not json', encoding='utf-8')
    assert store.has('gemini_live') is False
    assert store.provider_ids() == ()


def test_every_known_provider_has_an_environment_variable_name() -> None:
    assert set(CREDENTIAL_ENV_VARS) == {'gemini_live', 'openai', 'minimax', 'groq'}
    for name in CREDENTIAL_ENV_VARS.values():
        assert name.isupper() and name.endswith('_KEY')
