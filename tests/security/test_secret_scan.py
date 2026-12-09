"""Secret-scanner regressions.

The scanner must find credential shapes in the working tree **and** in the history (a
secret that was committed and later deleted is still exposed), must never print the
secret itself, and must not cry wolf over the project's own redaction fixtures.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    path = PROJECT_ROOT / 'scripts' / f'{name}.py'
    spec = importlib.util.spec_from_file_location(f'_jarvis_{name}', path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


secret_scan = _load('secret_scan')

OPENAI = 'sk-' + 'A' * 40
GITHUB = 'ghp_' + 'B' * 36
GOOGLE = 'AIza' + 'C' * 35
JWT = 'eyJ' + 'D' * 12 + '.' + 'E' * 12


def test_each_high_signal_shape_is_detected() -> None:
    for value, expected in (
        (OPENAI, 'openai_api_key'),
        (GITHUB, 'github_token'),
        (GOOGLE, 'google_api_key'),
        (JWT, 'jwt'),
    ):
        findings = secret_scan.scan_text(f'key = "{value}"', source='worktree', path='x.py')
        assert findings, value
        assert findings[0].pattern == expected


def test_a_private_key_block_is_detected() -> None:
    # Assembled at run time so this file never carries a literal credential shape: the
    # repository's own secret scan must not have to exempt its own tests.
    header = '-----BEGIN ' + 'RSA PRIVATE KEY' + '-----'
    findings = secret_scan.scan_text(header, source='worktree', path='x.pem')
    assert findings and findings[0].pattern == 'private_key_block'


def test_a_finding_never_reveals_the_credential() -> None:
    findings = secret_scan.scan_text(f'token = "{OPENAI}"', source='worktree', path='x.py')
    assert OPENAI not in findings[0].preview
    assert findings[0].preview.startswith('sk-A')
    assert '***' in findings[0].preview


def test_ordinary_code_is_not_reported() -> None:
    text = 'def tokenise(text):\n    return text.split()\n'
    assert secret_scan.scan_text(text, source='worktree', path='x.py') == []


def _git(root: Path, *args: str) -> None:
    subprocess.run(['git', *args], cwd=str(root), check=True, capture_output=True, text=True)


@pytest.fixture
def repo_with_history(tmp_path: Path) -> Path:
    root = tmp_path / 'repo'
    root.mkdir()
    _git(root, 'init', '-q')
    _git(root, 'config', 'user.email', 'test@example.invalid')
    _git(root, 'config', 'user.name', 'Test')
    (root / 'clean.py').write_text('print("hello")\n', encoding='utf-8')
    _git(root, 'add', '-A')
    _git(root, 'commit', '-q', '-m', 'clean')
    (root / 'leak.py').write_text(f'KEY = "{OPENAI}"\n', encoding='utf-8')
    _git(root, 'add', '-A')
    _git(root, 'commit', '-q', '-m', 'add a credential')
    (root / 'leak.py').unlink()
    _git(root, 'add', '-A')
    _git(root, 'commit', '-q', '-m', 'remove it again')
    return root


def test_a_secret_in_the_working_tree_is_found(repo_with_history: Path, tmp_path: Path) -> None:
    (repo_with_history / 'now.py').write_text(f'KEY = "{GITHUB}"\n', encoding='utf-8')
    findings = secret_scan.scan_worktree(repo_with_history)
    assert [finding.path for finding in findings] == ['now.py']


def test_a_secret_that_was_deleted_is_still_found_in_history(repo_with_history: Path) -> None:
    # The working tree is clean, so only the history scan can find it.
    assert secret_scan.scan_worktree(repo_with_history) == []
    findings, scanned, reason = secret_scan.scan_history(repo_with_history)
    assert scanned is True, reason
    assert findings, 'the deleted credential must still be reported'
    assert findings[0].path == 'leak.py'
    assert findings[0].commit


def test_an_allowed_fixture_path_is_skipped(repo_with_history: Path) -> None:
    (repo_with_history / 'tests').mkdir(exist_ok=True)
    (repo_with_history / 'tests' / 'unit').mkdir(exist_ok=True)
    fixture = repo_with_history / 'tests' / 'unit' / 'test_redaction.py'
    fixture.write_text(f'FIXTURE = "{OPENAI}"\n', encoding='utf-8')

    findings = secret_scan.scan_worktree(repo_with_history)
    assert all(finding.path != 'tests/unit/test_redaction.py' for finding in findings)


def test_the_report_is_serialisable_and_counts_findings(repo_with_history: Path) -> None:
    report = secret_scan.run(repo_with_history)
    assert report['ok'] is False
    assert report['counts']['history'] >= 1
    assert isinstance(report['findings'], list)
    assert all('preview' in finding for finding in report['findings'])


def _is_shallow(root: Path) -> bool:
    completed = subprocess.run(
        ['git', 'rev-parse', '--is-shallow-repository'],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout.strip() == 'true'


def test_this_repository_is_clean() -> None:
    """The real gate: the committed tree and the whole history carry no credential."""
    report = secret_scan.run(PROJECT_ROOT)
    assert report['ok'] is True, report['findings']
    assert report['counts']['total'] == 0
    # A scan that read nothing must never be reported as a clean repository.
    assert report['files_scanned'] > 100
    # A shallow CI checkout cannot be history-scanned; a full clone must be.
    if not _is_shallow(PROJECT_ROOT):
        assert report['scanned_history'] is True, report['history_reason']


def test_a_broken_repository_is_reported_not_crashed(tmp_path: Path) -> None:
    empty = tmp_path / 'not-a-repo'
    empty.mkdir()
    with pytest.raises(RuntimeError):
        secret_scan.scan_worktree(empty)


def test_nvidia_catalog_authorization_header_is_detected_and_fully_masked() -> None:
    synthetic = 'nvapi-' + 'Ab_7-Z0' * 8
    code = f'headers = {{"Authorization": "Bearer {synthetic}"}}'
    findings = secret_scan.scan_text(code, source='worktree', path='example.py')
    assert [finding.pattern for finding in findings] == ['nvidia_api_key']
    assert findings[0].preview == '***'
    assert synthetic not in repr(findings)


def test_nvidia_example_with_environment_variable_is_not_reported() -> None:
    code = 'headers = {"Authorization": "Bearer " + os.environ["NVIDIA_API_KEY"]}'
    assert secret_scan.scan_text(code, source='worktree', path='example.py') == []
