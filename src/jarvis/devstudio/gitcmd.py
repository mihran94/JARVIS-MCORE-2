"""The only Git interface the studio uses.

Every read goes through :func:`run_git`, which allowlists read-only operations. A
mutation is not merely discouraged by convention: a push, a merge, a commit or a
checkout cannot be expressed through this module at all.

The isolated worktree itself is created by the self-development workspace module, which
uses `git worktree add`. That creates a branch and a checkout and nothing else: it
does not commit, merge, push or touch the running tree.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from ..core.errors import Refused

#: The Git operations the studio may run. All of them are read-only.
ALLOWED_GIT_OPERATIONS: frozenset[str] = frozenset({
    'rev-parse',
    'show',
    'diff',
    'status',
    'log',
    'ls-files',
    'for-each-ref',
    'cat-file',
})

#: The Git operations the studio refuses by name, so the refusal is explicit.
FORBIDDEN_GIT_OPERATIONS: frozenset[str] = frozenset({
    'push',
    'merge',
    'commit',
    'rebase',
    'cherry-pick',
    'reset',
    'checkout',
    'switch',
    'tag',
    'am',
    'apply',
    'rm',
    'clean',
    'gc',
    'repack',
    'branch',
    'remote',
    'clone',
    'fetch',
    'pull',
    'stash',
    'worktree',
    'notes',
    'update-ref',
})


def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run one read-only Git operation inside ``repo``."""
    if not args:
        raise Refused('a git operation needs a subcommand')
    operation = args[0]
    if operation in FORBIDDEN_GIT_OPERATIONS:
        raise Refused(f'the studio never runs git {operation}')
    if operation not in ALLOWED_GIT_OPERATIONS:
        raise Refused(f'the studio may only run read-only git operations, not git {operation}')
    return subprocess.run(
        ['git', '-C', str(repo), *args],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        check=False,
    )


def current_branch(repo: Path) -> str:
    """The branch the repository is on, or an empty string when it cannot be read."""
    result = run_git(repo, 'rev-parse', '--abbrev-ref', 'HEAD')
    if result.returncode != 0:
        return ''
    return result.stdout.strip()


def show_file(repo: Path, commit: str, relative: str) -> str:
    """The content of a file at a commit, or an empty string when it is not there."""
    result = run_git(repo, 'show', f'{commit}:{relative}')
    if result.returncode != 0:
        return ''
    return result.stdout


def untracked_files(repo: Path) -> list[str]:
    """The files in the worktree that Git does not track yet.

    ``-uall`` lists the individual files. Without it Git collapses a new directory
    into one entry, so a change that added three files would be reported as one
    directory name and the evidence would not name what actually changed.
    """
    result = run_git(repo, 'status', '--porcelain', '-uall')
    if result.returncode != 0:
        return []
    found: list[str] = []
    for line in result.stdout.splitlines():
        if not line.startswith('?? '):
            continue
        path = line[3:].strip()
        if path:
            found.append(path)
    return sorted(found)


def new_file_diff(repo: Path, relative: str) -> str:
    """The unified diff of a file Git does not track yet."""
    result = run_git(repo, 'diff', '--no-index', '--', '/dev/null', relative)
    if result.returncode not in (0, 1):
        return ''
    return result.stdout


def complete_diff(repo: Path, base_commit: str) -> str:
    """The whole diff of the worktree against the base commit.

    A plain \"git diff\" only shows tracked files, so a new module would be missing
    from the evidence. The untracked files are added here as proper new-file diffs.
    Nothing is staged, so the worktree stays exactly as the change left it.
    """
    parts: list[str] = []
    tracked = run_git(repo, 'diff', base_commit)
    if tracked.returncode == 0 and tracked.stdout:
        parts.append(tracked.stdout)
    for relative in untracked_files(repo):
        chunk = new_file_diff(repo, relative)
        if chunk:
            parts.append(chunk)
    return ''.join(parts)


def complete_changed_files(repo: Path, base_commit: str) -> list[str]:
    """Every file the worktree changed, new files included."""
    names: list[str] = []
    result = run_git(repo, 'diff', '--name-only', base_commit)
    if result.returncode == 0:
        names.extend(line.strip() for line in result.stdout.splitlines() if line.strip())
    names.extend(untracked_files(repo))
    return sorted(dict.fromkeys(names))
