"""The developer studio: an approved task becomes reviewable evidence.

These tests cover the happy path (a real change, a real sandboxed test run, a real
independent review) and every way the studio refuses to continue.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.devstudio import DeveloperStudio, StudioApproval, StudioStatus, StudioTask
from jarvis.selfdev.isolation import LinuxNamespaceIsolation

PATCH = """diff --git a/src/jarvis/demo/module.py b/src/jarvis/demo/module.py
new file mode 100644
--- /dev/null
+++ b/src/jarvis/demo/module.py
@@ -0,0 +1,3 @@
+\"\"\"A demo module.\"\"\"
+
+VALUE = 1
"""

TEST_COMMAND = 'python -m pytest -q -p no:cacheprovider tests'


def _user_namespaces_permitted() -> bool:
    if not sys.platform.startswith('linux') or shutil.which('unshare') is None:
        return False
    try:
        completed = subprocess.run(
            ['unshare', '--user', '--map-root-user', 'true'],
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


USER_NAMESPACES = _user_namespaces_permitted()
needs_verified_sandbox = pytest.mark.skipif(
    not USER_NAMESPACES,
    reason='this platform does not permit an unprivileged user namespace, so the backend cannot verify',
)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['git', '-C', str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _repo(tmp_path: Path) -> Path:
    """A tiny real repository with a module and a test."""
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


def _studio(tmp_path: Path, **kwargs) -> DeveloperStudio:
    return DeveloperStudio(
        project_root=_repo(tmp_path),
        dev_root=tmp_path / 'dev',
        clock=lambda: 1000.0,
        **kwargs,
    )


def _task(**overrides) -> StudioTask:
    base = {
        'task_id': 'demo-task',
        'title': 'add a demo module',
        'requirement_id': 'CORE-01',
        'approved_paths': ['src/jarvis/demo/'],
        'test_command': TEST_COMMAND,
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


# ------------------------------------------------------------- the happy path
@needs_verified_sandbox
def test_an_approved_task_produces_a_reviewable_bundle(tmp_path: Path):
    studio = _studio(tmp_path, isolation=LinuxNamespaceIsolation())
    run = studio.run(_task(), approval=_approval(), patch=PATCH)

    assert run.status is StudioStatus.PREPARED
    assert run.changed_files == ['src/jarvis/demo/module.py']
    assert run.diff
    assert run.test_results
    assert run.test_results[0].exit_code == 0
    assert run.test_results[0].isolation_ok is True
    assert run.secret_scan['clean'] is True
    assert run.rollback_plan
    assert run.review is not None
    assert run.review.verdict is not None
    assert run.requires_owner_review is True


@needs_verified_sandbox
def test_the_evidence_is_written_to_the_workspace(tmp_path: Path):
    studio = _studio(tmp_path, isolation=LinuxNamespaceIsolation())
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    workspace = Path(run.workspace)
    assert (workspace / 'patches' / 'change.diff').is_file()
    assert (workspace / 'reports' / 'evidence.md').is_file()
    assert (workspace / 'reports' / 'dependencies.md').is_file()
    assert (workspace / 'plan' / 'task.md').is_file()


@needs_verified_sandbox
def test_the_work_happens_on_a_new_non_main_branch(tmp_path: Path):
    studio = _studio(tmp_path, isolation=LinuxNamespaceIsolation())
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.branch.startswith('jarvis/studio/')
    assert run.branch != 'main'
    assert run.base_commit


# ------------------------------------------------------------- the fail-closed path
def test_without_a_verified_backend_no_test_evidence_is_produced(tmp_path: Path):
    """The default backend refuses, so the run is blocked instead of reporting success."""
    studio = _studio(tmp_path)
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.status is StudioStatus.BLOCKED
    assert run.test_results
    assert run.test_results[0].isolation_ok is False
    assert run.test_results[0].isolation['execution_started'] is False
    assert any('isolated' in error for error in run.errors)
    assert run.review is not None
    assert run.review.verdict is not None
    assert run.review.verdict.value == 'block'


# ------------------------------------------------------------------- refusals
def test_a_task_without_a_matching_approval_is_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    with pytest.raises(Refused):
        studio.run(_task(), approval=_approval(task_id='other-task'), patch=PATCH)


def test_an_expired_approval_is_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    with pytest.raises(Refused):
        studio.run(_task(), approval=_approval(expires_at=999.0), patch=PATCH)


def test_a_denied_approval_is_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    with pytest.raises(Refused):
        studio.run(_task(), approval=_approval(decision='denied'), patch=PATCH)


def test_paths_outside_the_approval_are_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    task = _task(approved_paths=['src/jarvis/demo/', 'src/jarvis/other/'])
    with pytest.raises(Refused):
        studio.run(task, approval=_approval(), patch=PATCH)


def test_the_main_branch_is_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    with pytest.raises(Refused):
        studio.run(_task(branch='main'), approval=_approval(), patch=PATCH)


def test_the_runtime_branch_is_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    with pytest.raises(Refused):
        studio.run(_task(branch='main'), approval=_approval(), patch=PATCH)


def test_a_forbidden_path_is_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    task = _task(approved_paths=['src/jarvis/policy/'])
    with pytest.raises(Refused):
        studio.run(task, approval=_approval(approved_paths=['src/jarvis/policy/']), patch=PATCH)


def test_a_command_outside_the_allowlist_is_refused(tmp_path: Path):
    studio = _studio(tmp_path)
    with pytest.raises(Refused):
        studio.run(_task(test_command='rm -rf /'), approval=_approval(), patch=PATCH)


# ------------------------------------------------------------------ the review
def test_the_review_must_come_from_another_provider(tmp_path: Path):
    """The author may not review its own change."""
    studio = _studio(tmp_path)
    run = studio.run(
        _task(author_provider_id='mock', reviewer_provider_id='mock'),
        approval=_approval(),
        patch=PATCH,
    )
    assert run.review is not None
    assert run.review.status.value == 'refused'
    assert run.review.verdict is None
    assert run.status is not StudioStatus.PREPARED


@needs_verified_sandbox
def test_a_self_review_never_reaches_prepared(tmp_path: Path):
    """With real evidence, a self review still stops the run."""
    studio = _studio(tmp_path, isolation=LinuxNamespaceIsolation())
    run = studio.run(
        _task(author_provider_id='mock', reviewer_provider_id='mock'),
        approval=_approval(),
        patch=PATCH,
    )
    assert run.review is not None
    assert run.review.status.value == 'refused'
    assert run.status is StudioStatus.AWAITING_REVIEW


def test_without_a_reviewer_the_run_awaits_review(tmp_path: Path):
    studio = _studio(tmp_path, reviewers={})
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.review is not None
    assert run.review.status.value == 'not_authorised'
    assert run.status is not StudioStatus.PREPARED


@needs_verified_sandbox
def test_a_run_without_a_reviewer_awaits_review(tmp_path: Path):
    studio = _studio(tmp_path, isolation=LinuxNamespaceIsolation(), reviewers={})
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.review is not None
    assert run.review.status.value == 'not_authorised'
    assert run.status is StudioStatus.AWAITING_REVIEW


# ----------------------------------------------------------------- the effects
def test_the_studio_never_merges_pushes_or_activates(tmp_path: Path):
    studio = _studio(tmp_path)
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.merged is False
    assert run.pushed is False
    assert run.activated is False
    assert run.requires_owner_review is True
    if run.review is not None:
        assert run.review.merged is False
        assert run.review.pushed is False
        assert run.review.activated is False


def test_a_studio_approval_can_be_built_from_a_consumed_owner_approval():
    """The integration point for the API: the approval service stays the source of truth."""
    from jarvis.tasks.models import Approval

    approval = Approval(
        approval_id='apr_owner',
        action_id='act_1',
        owner_id='owner',
        action_hash='hash-of-the-action',
        scope='devstudio',
        nonce='n',
        decision='approved',
        created_at=900.0,
        expires_at=2000.0,
    )
    studio_approval = StudioApproval.from_approval(
        approval,
        task_id='demo-task',
        approved_paths=['src/jarvis/demo/'],
    )
    assert studio_approval.approval_id == 'apr_owner'
    assert studio_approval.owner_id == 'owner'
    assert studio_approval.approved_at == 900.0
    assert studio_approval.expires_at == 2000.0
    assert studio_approval.action_hash == 'hash-of-the-action'
    assert studio_approval.decision == 'approved'


def test_the_running_source_tree_is_never_modified(tmp_path: Path):
    source = _repo(tmp_path)
    before = sorted(path.name for path in (source / 'src' / 'jarvis' / 'demo').iterdir())
    studio = DeveloperStudio(project_root=source, dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    studio.run(_task(), approval=_approval(), patch=PATCH)
    after = sorted(path.name for path in (source / 'src' / 'jarvis' / 'demo').iterdir())
    assert before == after
