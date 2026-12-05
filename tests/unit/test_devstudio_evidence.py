"""The dependency and licence delta of a studio change.

A change that adds a dependency is a change to the owner's supply chain, so the studio
has to say so. The comparison is offline and read-only.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from jarvis.devstudio.evidence import dependency_delta
from jarvis.selfdev.workspace import create_workspace

BASE_PYPROJECT = """[project]
name = "demo"
version = "0.1.0"
license = "MIT"
dependencies = [
    "httpx==0.28.1",
    "pydantic==2.14.2",
]
"""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['git', '-C', str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _repo(tmp_path: Path, pyproject: str = BASE_PYPROJECT) -> Path:
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'pyproject.toml').write_text(pyproject, encoding='utf-8')
    (source / 'README.md').write_text('demo\n', encoding='utf-8')
    _git(source, 'init', '-b', 'main')
    _git(source, '-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '.')
    _git(source, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-m', 'init')
    return source


def _worktree(tmp_path: Path, pyproject: str = BASE_PYPROJECT):
    source = _repo(tmp_path, pyproject)
    workspace = create_workspace(source, dev_root=tmp_path / 'dev', task_id='stu_delta')
    return source, workspace


def test_an_unchanged_dependency_file_produces_an_empty_delta(tmp_path: Path):
    source, workspace = _worktree(tmp_path)
    delta = dependency_delta(source, workspace.workspace, base_commit=workspace.base_commit)
    assert delta.files_compared == ['pyproject.toml']
    assert delta.added == []
    assert delta.removed == []
    assert delta.modified == []
    assert delta.licence_before == 'MIT'
    assert delta.licence_after == 'MIT'
    assert delta.licence_changed is False
    assert delta.requires_owner_review is False


def test_a_new_dependency_is_reported(tmp_path: Path):
    source, workspace = _worktree(tmp_path)
    (workspace.workspace / 'pyproject.toml').write_text(
        BASE_PYPROJECT.replace('    "pydantic==2.14.2",', '    "pydantic==2.14.2",\n    "ruff==0.17.4",'),
        encoding='utf-8',
    )
    delta = dependency_delta(source, workspace.workspace, base_commit=workspace.base_commit)
    assert delta.added == ['ruff']
    assert delta.new_dependencies == ['ruff']
    assert delta.requires_owner_review is True
    assert 'licence' in delta.licence_note


def test_a_changed_pin_is_reported_as_modified(tmp_path: Path):
    source, workspace = _worktree(tmp_path)
    (workspace.workspace / 'pyproject.toml').write_text(
        BASE_PYPROJECT.replace('httpx==0.28.1', 'httpx==0.29.0'),
        encoding='utf-8',
    )
    delta = dependency_delta(source, workspace.workspace, base_commit=workspace.base_commit)
    assert delta.modified == ['httpx']
    assert delta.added == []
    assert delta.removed == []


def test_a_removed_dependency_is_reported(tmp_path: Path):
    source, workspace = _worktree(tmp_path)
    (workspace.workspace / 'pyproject.toml').write_text(
        BASE_PYPROJECT.replace('    "pydantic==2.14.2",\n', ''),
        encoding='utf-8',
    )
    delta = dependency_delta(source, workspace.workspace, base_commit=workspace.base_commit)
    assert delta.removed == ['pydantic']
    assert delta.added == []


def test_a_changed_licence_is_reported(tmp_path: Path):
    source, workspace = _worktree(tmp_path)
    (workspace.workspace / 'pyproject.toml').write_text(
        BASE_PYPROJECT.replace('license = "MIT"', 'license = "Apache-2.0"'),
        encoding='utf-8',
    )
    delta = dependency_delta(source, workspace.workspace, base_commit=workspace.base_commit)
    assert delta.licence_before == 'MIT'
    assert delta.licence_after == 'Apache-2.0'
    assert delta.licence_changed is True
    assert delta.requires_owner_review is True


def test_a_project_without_a_licence_says_so(tmp_path: Path):
    pyproject = BASE_PYPROJECT.replace('license = "MIT"\n', '')
    source, workspace = _worktree(tmp_path, pyproject)
    delta = dependency_delta(source, workspace.workspace, base_commit=workspace.base_commit)
    assert delta.licence_check == 'not_configured'
    assert delta.licence_after == ''


def test_a_project_without_dependency_files_produces_an_empty_delta(tmp_path: Path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'README.md').write_text('demo\n', encoding='utf-8')
    _git(source, 'init', '-b', 'main')
    _git(source, '-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '.')
    _git(source, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-m', 'init')
    workspace = create_workspace(source, dev_root=tmp_path / 'dev', task_id='stu_plain')
    delta = dependency_delta(source, workspace.workspace, base_commit=workspace.base_commit)
    assert delta.files_compared == []
    assert delta.added == []
    assert delta.requires_owner_review is False
