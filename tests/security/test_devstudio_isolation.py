"""The developer studio stays offline and fail-closed.

Two properties are proved here:

* with the default wiring no socket is ever opened, because no provider is authorised;
* without a verified isolation backend the test command is never executed on the
  host, and the run reports "blocked" instead of "prepared".
"""

from __future__ import annotations

import socket
import subprocess
from pathlib import Path

from jarvis.devstudio import DeveloperStudio, StudioApproval, StudioStatus, StudioTask
from jarvis.selfdev.reviewer import ReviewVerdict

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


def no_socket(monkeypatch) -> None:
    """Make every socket operation fail loudly."""

    def explode(*args, **kwargs):
        raise AssertionError('no socket may be opened without an authorised provider')

    monkeypatch.setattr(socket, 'socket', explode)
    monkeypatch.setattr(socket, 'create_connection', explode)


# ------------------------------------------------------------------ the offline rule
def test_no_socket_is_opened_during_a_studio_run(tmp_path: Path, monkeypatch):
    no_socket(monkeypatch)
    studio = DeveloperStudio(project_root=_repo(tmp_path), dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.status is StudioStatus.BLOCKED
    assert run.review is not None


def test_the_studio_modules_hold_no_socket_code():
    import jarvis.devstudio
    import jarvis.selfdev.reviewer

    package = Path(jarvis.devstudio.__file__).parent
    modules = sorted(package.glob('*.py'))
    modules.append(Path(jarvis.selfdev.reviewer.__file__))
    for module in modules:
        source = module.read_text(encoding='utf-8')
        for forbidden in ('import socket', 'from socket', 'urllib.request', 'import httpx', 'import requests'):
            assert forbidden not in source, f'{module.name} must not use {forbidden}'


def test_the_reviewer_module_never_starts_a_process():
    import jarvis.selfdev.reviewer

    source = Path(jarvis.selfdev.reviewer.__file__).read_text(encoding='utf-8')
    for forbidden in ('import subprocess', 'subprocess.run', 'subprocess.Popen', 'os.system'):
        assert forbidden not in source, f'the reviewer must not use {forbidden}'


# --------------------------------------------------------------- the fail-closed rule
def test_the_test_command_is_not_executed_without_a_verified_backend(tmp_path: Path, monkeypatch):
    original = subprocess.Popen

    def forbidden(args, *rest, **kwargs):
        argv = [str(item) for item in (args or [])]
        for index, item in enumerate(argv):
            if item == '-m' and index + 1 < len(argv) and argv[index + 1] == 'pytest':
                raise AssertionError('untrusted tests must never start on the host')
        return original(args, *rest, **kwargs)

    # The guard is about the generated test run, not about the Git plumbing that sets
    # the fixture up.
    source = _repo(tmp_path)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    studio = DeveloperStudio(project_root=source, dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    run = studio.run(_task(), approval=_approval(), patch=PATCH)

    assert run.status is StudioStatus.BLOCKED
    assert run.test_results
    assert run.test_results[0].isolation_ok is False
    assert run.test_results[0].isolation['execution_started'] is False
    assert run.test_results[0].isolation['backend'] == 'null'


def test_a_run_without_evidence_is_never_prepared(tmp_path: Path):
    studio = DeveloperStudio(project_root=_repo(tmp_path), dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.status is not StudioStatus.PREPARED
    assert run.requires_owner_review is True


def test_the_review_blocks_a_change_whose_evidence_is_not_isolated(tmp_path: Path):
    studio = DeveloperStudio(project_root=_repo(tmp_path), dev_root=tmp_path / 'dev', clock=lambda: 1000.0)
    run = studio.run(_task(), approval=_approval(), patch=PATCH)
    assert run.review is not None
    assert run.review.verdict is ReviewVerdict.BLOCK
    codes = {finding.code for finding in run.review.findings}
    assert 'test_evidence_not_isolated' in codes
