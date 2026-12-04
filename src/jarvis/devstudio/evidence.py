"""The dependency and licence delta of a studio change.

A change that adds a dependency is a change to the owner's supply chain, so the studio
reports it explicitly instead of leaving it buried in a diff. The comparison is
read-only and offline: it never resolves a package, never contacts an index and never
claims a licence it cannot see.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .gitcmd import show_file

#: The files whose dependency declarations are compared.
DEPENDENCY_FILES: tuple[str, ...] = (
    'pyproject.toml',
    'requirements.txt',
    'requirements.lock',
    'requirements-dev.lock',
)

#: Separators that end the name of a requirement specification.
_NAME_SEPARATORS = ('==', '>=', '<=', '~=', '!=', '@', '[', ';', '<', '>')


class DependencyDelta(BaseModel):
    """What a change did to the dependency and licence declarations."""

    model_config = ConfigDict(extra='forbid')

    files_compared: list[str] = Field(default_factory=list)
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    modified: list[str] = Field(default_factory=list)
    new_dependencies: list[str] = Field(default_factory=list)
    licence_before: str = ''
    licence_after: str = ''
    licence_changed: bool = False
    licence_check: str = 'not_configured'
    licence_note: str = ''
    requires_owner_review: bool = False


def _requirement_name(spec: str) -> str:
    """The bare package name of a requirement specification."""
    text = spec.strip()
    for separator in _NAME_SEPARATORS:
        index = text.find(separator)
        if index != -1:
            text = text[:index]
    return text.strip().lower()


def _parse_requirements(text: str) -> dict[str, str]:
    """Map package name to specification for a requirements file."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith('#') or stripped.startswith('-'):
            continue
        name = _requirement_name(stripped)
        if name:
            found[name] = stripped
    return found


def _parse_pyproject(text: str) -> dict[str, str]:
    """Map package name to specification for a pyproject file."""
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return {}
    project = data.get('project')
    if not isinstance(project, dict):
        return {}
    found: dict[str, str] = {}
    dependencies = project.get('dependencies')
    if isinstance(dependencies, list):
        for spec in dependencies:
            if isinstance(spec, str):
                name = _requirement_name(spec)
                if name:
                    found[name] = spec
    optional = project.get('optional-dependencies')
    if isinstance(optional, dict):
        for group in optional.values():
            if not isinstance(group, list):
                continue
            for spec in group:
                if isinstance(spec, str):
                    name = _requirement_name(spec)
                    if name:
                        found.setdefault(name, spec)
    return found


def _parse_file(relative: str, text: str) -> dict[str, str]:
    if relative == 'pyproject.toml':
        return _parse_pyproject(text)
    return _parse_requirements(text)


def _licence_of(text: str) -> str:
    """The licence the project declares, or an empty string."""
    if not text:
        return ''
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return ''
    project = data.get('project')
    if not isinstance(project, dict):
        return ''
    value = project.get('license')
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text_value = value.get('text')
        if isinstance(text_value, str):
            return text_value
    return ''


def dependency_delta(project_root: Path, worktree: Path, *, base_commit: str) -> DependencyDelta:
    """Compare the dependency declarations of the base commit and the worktree."""
    base_files: dict[str, str] = {}
    worktree_files: dict[str, str] = {}
    compared: list[str] = []

    for relative in DEPENDENCY_FILES:
        base_text = show_file(project_root, base_commit, relative)
        worktree_text = ''
        candidate = worktree / relative
        if candidate.is_file():
            try:
                worktree_text = candidate.read_text(encoding='utf-8', errors='replace')
            except OSError:
                worktree_text = ''
        if not base_text and not worktree_text:
            continue
        compared.append(relative)
        base_files[relative] = base_text
        worktree_files[relative] = worktree_text

    base_requirements: dict[str, str] = {}
    worktree_requirements: dict[str, str] = {}
    for relative, text in base_files.items():
        base_requirements.update(_parse_file(relative, text))
    for relative, text in worktree_files.items():
        worktree_requirements.update(_parse_file(relative, text))

    added = sorted(name for name in worktree_requirements if name not in base_requirements)
    removed = sorted(name for name in base_requirements if name not in worktree_requirements)
    modified = sorted(
        name
        for name in set(base_requirements) & set(worktree_requirements)
        if base_requirements[name] != worktree_requirements[name]
    )

    licence_before = _licence_of(base_files.get('pyproject.toml', ''))
    licence_after = _licence_of(worktree_files.get('pyproject.toml', ''))
    licence_changed = licence_before != licence_after

    if added:
        licence_note = (
            'a new dependency was introduced; its licence cannot be determined offline, '
            'so the owner has to check it'
        )
    elif licence_changed:
        licence_note = 'the licence declaration changed and needs an owner check'
    else:
        licence_note = 'no dependency was added and the licence declaration did not change'

    return DependencyDelta(
        files_compared=compared,
        added=added,
        removed=removed,
        modified=modified,
        new_dependencies=added,
        licence_before=licence_before,
        licence_after=licence_after,
        licence_changed=licence_changed,
        licence_check='declared' if licence_after else 'not_configured',
        licence_note=licence_note,
        requires_owner_review=bool(added) or licence_changed,
    )
