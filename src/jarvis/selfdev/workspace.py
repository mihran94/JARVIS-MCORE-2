"""The isolated development workspace for DEV-SELF-01.

The layout is the blueprint's: ``plan/``, ``prompts/``, ``responses/``, ``workspace/``,
``tests/``, ``reports/``, ``patches/`` and ``rollback/``.

``workspace/`` is a real Git worktree on its own branch, so a generated patch can never
touch the running source tree. The worktree lives outside the source tree entirely.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import Refused

#: The directories the blueprint prescribes.
LAYOUT = ('plan', 'prompts', 'responses', 'workspace', 'tests', 'reports', 'patches', 'rollback')

#: Branch names are derived from the task id and are always local.
BRANCH_PREFIX = 'jarvis/selfdev/'


@dataclass
class DevWorkspace:
    root: Path
    task_id: str
    branch: str
    base_commit: str
    created: bool = False

    @property
    def plan(self) -> Path:
        return self.root / 'plan'

    @property
    def prompts(self) -> Path:
        return self.root / 'prompts'

    @property
    def responses(self) -> Path:
        return self.root / 'responses'

    @property
    def workspace(self) -> Path:
        return self.root / 'workspace'

    @property
    def tests(self) -> Path:
        return self.root / 'tests'

    @property
    def reports(self) -> Path:
        return self.root / 'reports'

    @property
    def patches(self) -> Path:
        return self.root / 'patches'

    @property
    def rollback(self) -> Path:
        return self.root / 'rollback'

    def write(self, folder: str, name: str, content: str) -> Path:
        path = getattr(self, folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        return path

    def summary(self) -> dict[str, object]:
        return {
            'root': str(self.root),
            'task_id': self.task_id,
            'branch': self.branch,
            'base_commit': self.base_commit,
            'worktree': str(self.workspace),
            'layout': list(LAYOUT),
        }


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['git', '-C', str(repo), *args],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        check=False,
    )


def current_commit(repo: Path) -> str:
    result = _git(repo, 'rev-parse', 'HEAD')
    if result.returncode != 0:
        raise Refused(f'cannot read the current commit: {result.stderr.strip()[:200]}')
    return result.stdout.strip()


def create_workspace(
    project_root: Path,
    *,
    dev_root: Path,
    task_id: str,
    branch: str | None = None,
    base_commit: str | None = None,
) -> DevWorkspace:
    """Create the isolated workspace and its Git worktree.

    The worktree is created on a dedicated branch from the current commit. The running
    source tree is never modified.
    """
    project_root = Path(project_root).resolve()
    dev_root = Path(dev_root).resolve()

    # The worktree must not be inside the running source tree.
    if dev_root == project_root or project_root in dev_root.parents:
        raise Refused('the self-development root must live outside the running source tree')

    root = dev_root / task_id
    if root.exists():
        raise Refused(f'a workspace already exists for {task_id}: {root}')

    for folder in LAYOUT:
        (root / folder).mkdir(parents=True, exist_ok=True)

    base = base_commit or current_commit(project_root)
    branch_name = branch or f'{BRANCH_PREFIX}{task_id}'

    worktree = root / 'workspace'
    added = _git(project_root, 'worktree', 'add', '-b', branch_name, str(worktree), base)
    if added.returncode != 0:
        # A branch with that name may already exist from a previous, interrupted run.
        retry = _git(project_root, 'worktree', 'add', str(worktree), base)
        if retry.returncode != 0:
            raise Refused(f'cannot create the isolated worktree: {added.stderr.strip()[:300]}')
        _git(worktree, 'checkout', '-B', branch_name)

    (root / 'rollback' / 'PLAN.md').write_text(
        '# Rollback plan\n\n'
        f'The worktree is disposable. Delete it and remove the branch:\n\n'
        f'    git worktree remove --force "{worktree}"\n'
        f'    git branch -D {branch_name}\n\n'
        'The running source tree was never modified, so the rollback is complete by\n'
        'removing the worktree. Nothing was merged, pushed or activated.\n',
        encoding='utf-8',
    )

    return DevWorkspace(root=root, task_id=task_id, branch=branch_name, base_commit=base, created=True)


def worktree_diff(workspace: DevWorkspace) -> str:
    """The diff of the worktree against its base commit."""
    result = _git(workspace.workspace, 'diff', workspace.base_commit)
    if result.returncode != 0:
        return ''
    return result.stdout


def worktree_changed_files(workspace: DevWorkspace) -> list[str]:
    result = _git(workspace.workspace, 'diff', '--name-only', workspace.base_commit)
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def remove_worktree(project_root: Path, workspace: DevWorkspace) -> None:
    """Remove the worktree registration. The branch is kept for review."""
    _git(project_root, 'worktree', 'remove', '--force', str(workspace.workspace))


def reset_worktree(workspace: DevWorkspace) -> None:
    """Discard everything in the worktree so a retry starts from the base commit.

    Without this, a correction attempt would try to add a file the previous attempt
    already created.
    """
    _git(workspace.workspace, 'reset', '--hard', workspace.base_commit)
    _git(workspace.workspace, 'clean', '-fd')
