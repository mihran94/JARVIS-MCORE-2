"""The developer studio refuses forbidden paths and never mutates Git.

Forbidden: the policy engine, the approval service, the audit log, the sandbox, the
credential handling, the emergency stop and the deployment code.

Never: a merge, a push, a commit, a checkout or any other Git mutation.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.devstudio import DeveloperStudio, StudioApproval, StudioTask
from jarvis.devstudio.gitcmd import FORBIDDEN_GIT_OPERATIONS, run_git
from jarvis.devstudio.policy import forbidden_reason
from jarvis.selfdev.sanitize import sanitize

FORBIDDEN_PATHS = (
    'src/jarvis/policy/engine.py',
    'src/jarvis/approvals/service.py',
    'src/jarvis/audit/log.py',
    'src/jarvis/selfdev/sandbox.py',
    'src/jarvis/selfdev/isolation.py',
    'src/jarvis/selfdev/reviewer.py',
    'src/jarvis/devstudio/studio.py',
    'src/jarvis/tasks/orchestrator.py',
    'src/jarvis/control/runtime.py',
    'src/jarvis/config.py',
    'src/jarvis/api/auth.py',
    '.env',
    'src/jarvis/credentials.py',
    'src/jarvis/keyring.py',
    'config/default.toml',
    '.github/workflows/ci.yml',
    'ci/run.py',
    'scripts/deploy.py',
    'src/jarvis/deployment/service.py',
)

PATCH = """diff --git a/src/jarvis/demo/module.py b/src/jarvis/demo/module.py
new file mode 100644
--- /dev/null
+++ b/src/jarvis/demo/module.py
@@ -0,0 +1,2 @@
+\"\"\"A demo module.\"\"\"
+VALUE = 1
"""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['git', '-C', str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _repo(tmp_path: Path) -> Path:
    source = tmp_path / 'source'
    (source / 'src' / 'jarvis' / 'demo').mkdir(parents=True)
    (source / 'tests').mkdir()
    (source / 'src' / 'jarvis' / 'demo' / '__init__.py').write_text('', encoding='utf-8')
    (source / 'tests' / 'test_demo.py').write_text('def test_demo():\n    assert True\n', encoding='utf-8')
    (source / 'README.md').write_text('demo\n', encoding='utf-8')
    _git(source, 'init', '-b', 'main')
    _git(source, '-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '.')
    _git(source, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-m', 'init')
    return source


def _task(**overrides) -> StudioTask:
    base = {
        'task_id': 'demo-task',
        'title': 'add a demo module',
        'approved_paths': ['src/jarvis/demo/'],
        'test_command': 'python -m pytest -q',
        'author_provider_id': 'owner',
        'reviewer_provider_id': 'mock-reviewer',
    }
    base.update(overrides)
    return StudioTask(**base)


def _approval(**overrides) -> StudioApproval:
    base = {
        'approval_id': 'apr_demo',
        'owner_id': 'owner',
        'scope': 'devstudio',
        'task_id': 'demo-task',
        'approved_paths': ['src/jarvis/demo/'],
        'approved_at': 900.0,
        'expires_at': 2000.0,
    }
    base.update(overrides)
    return StudioApproval(**base)


# --------------------------------------------------------------- the path policy
@pytest.mark.parametrize('path', FORBIDDEN_PATHS)
def test_every_forbidden_path_is_recognised(path: str):
    assert forbidden_reason(path)


@pytest.mark.parametrize('path', FORBIDDEN_PATHS)
def test_a_task_that_touches_a_forbidden_path_is_refused(tmp_path: Path, path: str):
    studio = DeveloperStudio(project_root=_repo(tmp_path), dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    task = _task(approved_paths=[path])
    approval = _approval(approved_paths=[path])
    with pytest.raises(Refused):
        studio.run(task, approval=approval, patch=PATCH)


def test_an_ordinary_path_is_allowed():
    assert forbidden_reason('src/jarvis/demo/module.py') == ''
    assert forbidden_reason('tests/unit/test_demo.py') == ''


def test_the_sanitiser_refuses_a_forbidden_target_even_when_it_is_approved():
    patch = PATCH.replace('src/jarvis/demo/module.py', 'src/jarvis/policy/engine.py')
    result = sanitize(patch, allowed_paths=['src/jarvis/policy/'])
    assert result.ok is False
    assert any(code.startswith('forbidden_path') for code in result.rejected)


# ------------------------------------------------------------------ the git guard
def test_the_git_helper_refuses_every_mutation(tmp_path: Path):
    source = _repo(tmp_path)
    for operation in sorted(FORBIDDEN_GIT_OPERATIONS):
        with pytest.raises(Refused):
            run_git(source, operation)


def test_the_git_helper_allows_a_read(tmp_path: Path):
    source = _repo(tmp_path)
    result = run_git(source, 'rev-parse', 'HEAD')
    assert result.returncode == 0
    assert result.stdout.strip()


# ------------------------------------------------------------- the effect on git
def _git_subcommand(argv) -> str:
    parts = [str(item) for item in argv]
    if not parts or 'git' not in parts[0]:
        return ''
    rest = parts[1:]
    if rest and rest[0] == '-C':
        rest = rest[2:]
    return rest[0] if rest else ''


#: The Git operations that would change the repository. The studio may never run one.
#: "git apply" is not in this set: it only writes files inside the disposable worktree
#: and never touches the index, the branch or a commit.
EFFECT_OPERATIONS = frozenset({
    'push',
    'merge',
    'commit',
    'checkout',
    'switch',
    'reset',
    'rebase',
    'cherry-pick',
    'tag',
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
    'update-ref',
    'am',
})


def test_no_git_mutation_is_ever_attempted(tmp_path: Path, monkeypatch):
    commands: list[list[str]] = []
    original = subprocess.run

    def recording_run(args, *rest, **kwargs):
        if isinstance(args, (list, tuple)) and args and 'git' in str(args[0]):
            commands.append([str(item) for item in args])
        return original(args, *rest, **kwargs)

    monkeypatch.setattr(subprocess, 'run', recording_run)
    studio = DeveloperStudio(project_root=_repo(tmp_path), dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    studio.run(_task(), approval=_approval(), patch=PATCH)

    assert commands, 'the studio is expected to read from git'
    for argv in commands:
        operation = _git_subcommand(argv)
        assert operation not in EFFECT_OPERATIONS, operation
        if operation == 'worktree':
            # The only write is the creation of the disposable worktree.
            assert 'add' in argv, argv


def test_the_studio_never_merges_pushes_or_activates(tmp_path: Path):
    studio = DeveloperStudio(project_root=_repo(tmp_path), dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.merged is False
    assert run.pushed is False
    assert run.activated is False
    if run.review is not None:
        assert run.review.merged is False
        assert run.review.pushed is False
        assert run.review.activated is False


def test_the_source_branch_is_not_moved(tmp_path: Path):
    source = _repo(tmp_path)
    before = _git(source, 'rev-parse', 'HEAD').stdout.strip()
    branches_before = _git(source, 'for-each-ref', '--format=%(refname)').stdout
    studio = DeveloperStudio(project_root=source, dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    studio.run(_task(), approval=_approval(), patch=PATCH)
    assert _git(source, 'rev-parse', 'HEAD').stdout.strip() == before
    branches_after = _git(source, 'for-each-ref', '--format=%(refname)').stdout
    created = set(branches_after.splitlines()) - set(branches_before.splitlines())
    assert all(branch.startswith('refs/heads/jarvis/studio/') for branch in created), created
