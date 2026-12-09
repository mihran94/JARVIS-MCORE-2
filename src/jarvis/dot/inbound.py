"""Review what the owner pasted back from the private chat.

Everything that arrives is untrusted advice. A reply is never executed because it said
so. A patch is sanitised, applied to a throwaway Git worktree, shown as an exact diff
and offered with the tests it would need. Those tests are **proposed**, not run: the
engine never runs them on the owner's behalf, and the running source tree is never
touched, merged, activated or pushed.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..core.errors import Refused
from ..devstudio.gitcmd import complete_changed_files, complete_diff
from ..selfdev.sanitize import apply_patch, extract_patch, sanitize, scan_for_secrets
from ..selfdev.workspace import DevWorkspace, create_workspace
from .draft import sanitize_outbound
from .models import InboundKind, InboundReview, ProposedTest

MAX_REPLY_BYTES = 262_144


def propose_tests(changed_files: list[str]) -> list[ProposedTest]:
    """The checks the owner could run. None of them runs without the owner."""
    tests: list[ProposedTest] = []

    for target in sorted(f for f in changed_files if f.startswith('tests/') and f.endswith('.py')):
        tests.append(
            ProposedTest(
                command=f'python -m pytest -q {target}',
                reason='the pasted change touches this test file',
            )
        )
    if any(f.startswith('src/') for f in changed_files):
        tests.append(
            ProposedTest(
                command='python -m pytest -q',
                reason='a source file changed, so the whole suite is the honest check',
            )
        )
    if any(f.startswith('apps/hud/') for f in changed_files):
        tests.append(
            ProposedTest(
                command='npm run test',
                reason='a HUD file changed, so its component tests are the honest check',
            )
        )
        tests.append(
            ProposedTest(
                command='npm run typecheck',
                reason='a HUD file changed, so the type gate is the honest check',
            )
        )
    if not tests:
        tests.append(
            ProposedTest(
                command='python -m pytest -q',
                reason='nothing narrower was proposed, so the whole suite is the honest check',
            )
        )
    return tests


def _apply_to_worktree(
    *,
    handoff_id: str,
    patch_text: str,
    allowed_paths: list[str],
    secret_scan: dict[str, object],
    project_root: Path,
    dev_root: Path,
    task_id: str,
) -> InboundReview:
    """Apply an accepted patch to a throwaway worktree and show the exact diff."""
    workspace: DevWorkspace = create_workspace(project_root, dev_root=dev_root, task_id=task_id)
    applied, error = apply_patch(workspace.workspace, patch_text)
    if not applied:
        return InboundReview(
            handoff_id=handoff_id,
            kind=InboundKind.PATCH_REJECTED,
            diff=patch_text,
            rejected=['patch_did_not_apply'],
            secret_scan=secret_scan,
            worktree=str(workspace.workspace),
            branch=workspace.branch,
            base_commit=workspace.base_commit,
        )

    diff = complete_diff(workspace.workspace, workspace.base_commit)
    changed = complete_changed_files(workspace.workspace, workspace.base_commit)
    rollback = ''
    plan = workspace.rollback / 'PLAN.md'
    if plan.is_file():
        rollback = plan.read_text(encoding='utf-8')

    return InboundReview(
        handoff_id=handoff_id,
        kind=InboundKind.PATCH_READY,
        diff=diff,
        changed_files=changed,
        proposed_tests=propose_tests(changed),
        secret_scan=secret_scan,
        worktree=str(workspace.workspace),
        branch=workspace.branch,
        base_commit=workspace.base_commit,
        rollback_plan=rollback,
        approval_hash=hashlib.sha256(diff.encode('utf-8')).hexdigest(),
    )


def review_reply(
    text: str,
    *,
    handoff_id: str,
    allowed_paths: list[str],
    project_root: Path | None = None,
    dev_root: Path | None = None,
    task_id: str | None = None,
) -> InboundReview:
    """Review an owner-pasted reply. Nothing is run, nothing is activated.

    A reply that carries a credential is refused without echoing the reply, so the
    credential cannot be copied on into a worktree, a log or a report.
    """
    if not isinstance(text, str) or not text.strip():
        raise Refused('The pasted reply is empty', code='dot_reply_empty')
    if len(text.encode('utf-8')) > MAX_REPLY_BYTES:
        raise Refused('The pasted reply is too large', code='dot_reply_too_large')

    scan = scan_for_secrets(text)
    if not scan.get('clean', True):
        return InboundReview(
            handoff_id=handoff_id,
            kind=InboundKind.PATCH_REJECTED,
            rejected=['inbound_contains_credential'],
            secret_scan=scan,
        )

    patch_text = extract_patch(text)
    if not patch_text:
        # Plain advice. It is shown, redacted, and nothing more happens.
        advice, redactions = sanitize_outbound(text)
        return InboundReview(
            handoff_id=handoff_id,
            kind=InboundKind.ADVICE,
            text=advice,
            secret_scan=scan,
            redactions=redactions,
        )

    result = sanitize(text, allowed_paths=allowed_paths)
    if not result.ok:
        return InboundReview(
            handoff_id=handoff_id,
            kind=InboundKind.PATCH_REJECTED,
            diff=result.patch_text,
            rejected=result.rejected,
            secret_scan=scan,
        )

    if project_root is not None and dev_root is not None and task_id:
        return _apply_to_worktree(
            handoff_id=handoff_id,
            patch_text=result.patch_text,
            allowed_paths=allowed_paths,
            secret_scan=scan,
            project_root=project_root,
            dev_root=dev_root,
            task_id=task_id,
        )

    # Without a workspace the patch is still reviewed and shown, but it is not applied.
    return InboundReview(
        handoff_id=handoff_id,
        kind=InboundKind.PATCH_REJECTED,
        diff=result.patch_text,
        rejected=['no_workspace_prepared'],
        secret_scan=scan,
    )
