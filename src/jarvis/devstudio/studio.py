"""The developer studio (DEV-01).

The studio takes an approved repository task and turns it into reviewable evidence:
an isolated worktree on a new, non-main branch, the applied change, the sandboxed test
run, the secret scan, the dependency and licence delta, the rollback plan and an
independent review by a provider that did not write the change.

What it will never do: work on main, work on the runtime branch, touch policy,
approval, audit, sandbox, credential, emergency-stop or deployment code, merge, push
or activate anything. The studio prepares a change; the owner decides what happens to
it.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..core.clock import now as clock_now
from ..core.errors import Refused
from ..core.hashing import digest
from ..core.ids import new_id
from ..selfdev.isolation import IsolationBackend
from ..selfdev.models import Budget, ChangeBundle, PromptBundle, SandboxResult
from ..selfdev.providers import SelfDevProvider, build_providers
from ..selfdev.reviewer import (
    ReviewProvider,
    ReviewResult,
    ReviewStatus,
    ReviewVerdict,
    build_review_providers,
    review_bundle,
)
from ..selfdev.sandbox import run_in_sandbox
from ..selfdev.sanitize import apply_patch, sanitize, scan_for_secrets
from ..selfdev.workspace import DevWorkspace, create_workspace
from .capability import build_capability_report
from .evidence import DependencyDelta, dependency_delta
from .gitcmd import complete_changed_files, complete_diff, current_branch
from .models import StudioApproval, StudioRun, StudioStatus, StudioTask
from .policy import (
    BRANCH_PREFIX,
    assert_branch_allowed,
    assert_paths_allowed,
    assert_test_command_allowed,
)

#: The system prompt of the author provider.
AUTHOR_SYSTEM_PROMPT = (
    "You are a careful software engineer working inside an isolated, disposable "
    "worktree. Produce a minimal, reviewable patch for the stated task. Follow the "
    "repository conventions. Do not request or assume credentials. Do not modify "
    "policy, approval, audit, sandbox, emergency-stop or deployment code. Do not merge, "
    "push or activate your own work. Return only a unified diff."
)

_SLUG = re.compile(r'[^A-Za-z0-9._-]+')


def _slug(value: str) -> str:
    """A filesystem-safe fragment of a task id."""
    cleaned = _SLUG.sub('-', (value or '').strip()).strip('-')
    return (cleaned or 'task')[:64]


def build_author_prompt(task: StudioTask, *, provider_id: str, budget: Budget) -> PromptBundle:
    """The exact prompt handed to the provider that writes the change."""
    user = '\n'.join(
        [
            f'Task: {task.task_id} - {task.title}',
            f'Requirement: {task.requirement_id or "not stated"}',
            f'Allowed paths to change: {", ".join(task.approved_paths)}',
            f'Test command that must pass: {task.test_command}',
            '',
            'Return a single unified diff and nothing else.',
        ]
    )
    bundle = PromptBundle(
        provider_id=provider_id,
        gap_id=task.task_id,
        system=AUTHOR_SYSTEM_PROMPT,
        user=user,
        allowed_paths=list(task.approved_paths),
        test_command=task.test_command,
        budget=budget,
    )
    return bundle.model_copy(update={'digest': digest({'system': bundle.system, 'user': bundle.user})})


class DeveloperStudio:
    """Runs an approved repository task and produces reviewable evidence."""

    def __init__(
        self,
        *,
        project_root: Path,
        dev_root: Path,
        providers: dict[str, SelfDevProvider] | None = None,
        reviewers: dict[str, ReviewProvider] | None = None,
        isolation: IsolationBackend | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.project_root = Path(project_root).resolve()
        self.dev_root = Path(dev_root).resolve()
        self.providers = providers if providers is not None else build_providers()
        self.reviewers = reviewers if reviewers is not None else build_review_providers()
        # None keeps the fail-closed default: no generated code is ever executed.
        self.isolation = isolation
        self._clock = clock or clock_now

    # ----------------------------------------------------------------- reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest status of every studio capability."""
        return build_capability_report(
            providers=self.providers,
            reviewers=self.reviewers,
            isolation=self.isolation,
        )

    # -------------------------------------------------------------------- policy
    def _check_approval(self, task: StudioTask, approval: StudioApproval, now: float) -> None:
        """Refuse anything the owner did not approve, for this task, right now."""
        if approval.decision != 'approved':
            raise Refused(f'the owner did not approve this task: {approval.decision}')
        if approval.task_id != task.task_id:
            raise Refused('the approval was issued for a different task')
        if not approval.scope.startswith('devstudio'):
            raise Refused(f'the approval scope {approval.scope!r} does not cover the studio')
        if approval.approved_at > now:
            raise Refused('the approval is not valid yet')
        if approval.expires_at and approval.expires_at <= now:
            raise Refused('the approval has expired')
        if not approval.approved_paths:
            raise Refused('the approval covers no path')
        extra = [path for path in task.approved_paths if path not in approval.approved_paths]
        if extra:
            raise Refused(f'these paths are not covered by the approval: {", ".join(extra)}')

    # ------------------------------------------------------------------ the run
    def run(
        self,
        task: StudioTask,
        *,
        approval: StudioApproval,
        patch: str | None = None,
        budget: Budget | None = None,
    ) -> StudioRun:
        """Run one approved task and return the evidence.

        The run never merges, pushes or activates anything. It raises
        jarvis.core.errors.Refused when the task or the approval is not acceptable, and
        returns a record with an honest status otherwise.
        """
        now = self._clock()
        budget = budget or Budget()
        self._check_approval(task, approval, now)
        command = assert_test_command_allowed(task.test_command)
        assert_paths_allowed(task.approved_paths)
        assert_paths_allowed(approval.approved_paths)

        runtime_branch = current_branch(self.project_root)
        branch = assert_branch_allowed(
            task.branch or f'{BRANCH_PREFIX}{_slug(task.task_id)}',
            runtime_branch=runtime_branch,
        )

        errors: list[str] = []
        author_provider_id = task.author_provider_id
        patch_text = patch
        if patch_text is None:
            patch_text, error = self._author_patch(task, author_provider_id, budget)
            if error:
                return self._empty_run(
                    task=task,
                    status=StudioStatus.BLOCKED,
                    branch=branch,
                    summary='the change could not be produced',
                    errors=[error],
                    now=now,
                )

        workspace = create_workspace(
            self.project_root,
            dev_root=self.dev_root,
            task_id=f'stu-{_slug(task.task_id)}',
            branch=branch,
        )
        workspace.write(
            'plan',
            'task.md',
            f'# Studio task {task.task_id}\n\n'
            f'- Title: {task.title}\n'
            f'- Requirement: {task.requirement_id or "not stated"}\n'
            f'- Owner approval: {approval.approval_id} (scope {approval.scope})\n'
            f'- Author provider: {author_provider_id}\n'
            f'- Reviewer provider: {task.reviewer_provider_id}\n'
            f'- Branch: {branch}\n'
            f'- Runtime branch: {runtime_branch or "unknown"}\n'
            f'- Test command: {command}\n'
            f'- Allowed paths: {", ".join(task.approved_paths)}\n',
        )

        sanitized = sanitize(
            patch_text,
            allowed_paths=list(task.approved_paths),
            max_changed_files=task.max_changed_files,
        )
        if not sanitized.ok:
            detail = f'{sanitized.reason} ({", ".join(sanitized.rejected)})'
            errors.append(f'the change was refused: {detail}')
            self._write_evidence(workspace, diff='', changed=[], secret_scan={}, delta=DependencyDelta())
            return self._run_record(
                task=task,
                status=StudioStatus.REJECTED,
                branch=branch,
                workspace=workspace,
                changed=[],
                diff='',
                command=command,
                results=[],
                secret_scan={},
                delta=DependencyDelta(),
                errors=errors,
                now=now,
            )

        applied, apply_detail = apply_patch(workspace.workspace, sanitized.patch_text)
        if not applied:
            errors.append(f'the change did not apply: {apply_detail}')
            return self._run_record(
                task=task,
                status=StudioStatus.FAILED,
                branch=branch,
                workspace=workspace,
                changed=[],
                diff='',
                command=command,
                results=[],
                secret_scan={},
                delta=DependencyDelta(),
                errors=errors,
                now=now,
            )

        result = self._run_tests(workspace, command=command, timeout=task.timeout_seconds)

        diff = complete_diff(workspace.workspace, workspace.base_commit)
        changed = complete_changed_files(workspace.workspace, workspace.base_commit) or list(sanitized.files)
        secret_scan = scan_for_secrets(diff)
        delta = dependency_delta(
            self.project_root,
            workspace.workspace,
            base_commit=workspace.base_commit,
        )
        self._write_evidence(workspace, diff=diff, changed=changed, secret_scan=secret_scan, delta=delta)

        rollback_plan = (
            'The change lives in a disposable worktree, so the rollback is to remove it:\n'
            f'    git worktree remove --force "{workspace.workspace}"\n'
            f'    git branch -D {workspace.branch}\n'
            'The running source tree was never modified. Nothing was merged, pushed or activated.'
        )

        change_bundle = ChangeBundle(
            bundle_id=new_id('bdl'),
            gap_id=task.requirement_id or task.task_id,
            provider_id=author_provider_id,
            status='prepared',
            summary=f'{task.task_id}: {task.title}'.strip(),
            workspace=str(workspace.root),
            branch=workspace.branch,
            base_commit=workspace.base_commit,
            changed_files=changed,
            diff=diff,
            test_command=command,
            test_results=[result],
            secret_scan=secret_scan,
            rollback_plan=rollback_plan,
            requires_owner_review=True,
            activated=False,
            merged=False,
        )

        review = review_bundle(
            change_bundle,
            reviewers=self.reviewers,
            reviewer_provider_id=task.reviewer_provider_id,
            budget=budget,
            clock=self._clock,
        )

        if not result.isolation_ok:
            status = StudioStatus.BLOCKED
            errors.append('the test run could not be isolated, so it is not accepted as evidence')
        elif result.exit_code != 0:
            status = StudioStatus.FAILED
            errors.append(f'the test command failed with exit code {result.exit_code}')
        elif review.status is ReviewStatus.REVIEWED and review.verdict is ReviewVerdict.APPROVE:
            status = StudioStatus.PREPARED
        else:
            status = StudioStatus.AWAITING_REVIEW
            errors.append('the independent review did not approve the change')

        return self._run_record(
            task=task,
            status=status,
            branch=branch,
            workspace=workspace,
            changed=changed,
            diff=diff,
            command=command,
            results=[result],
            secret_scan=secret_scan,
            delta=delta,
            errors=errors,
            now=now,
            review=review,
            rollback_plan=rollback_plan,
        )

    # ------------------------------------------------------------------ helpers
    def _author_patch(
        self,
        task: StudioTask,
        provider_id: str,
        budget: Budget,
    ) -> tuple[str, str]:
        """Ask the author provider for the change. Returns (text, error)."""
        provider = self.providers.get(provider_id)
        if provider is None:
            return '', f'no provider is registered for {provider_id}'
        capability = provider.capability_status()
        if not capability.available:
            return '', f'{provider_id} is not available: {capability.detail or capability.status}'
        response = provider.complete(
            build_author_prompt(task, provider_id=provider_id, budget=budget),
            budget=budget,
        )
        if response.error:
            return '', f'the author provider failed: {response.error}'
        return response.text, ''

    def _run_tests(self, workspace: DevWorkspace, *, command: str, timeout: float) -> SandboxResult:
        """Run the test command through the fail-closed sandbox."""
        worktree = workspace.workspace
        source = worktree / 'src'
        python_path = f'{source}{os.pathsep}{worktree}'
        return run_in_sandbox(
            worktree,
            command=command,
            timeout=timeout,
            extra_env={'PYTHONPATH': python_path},
            isolation=self.isolation,
        )

    def _write_evidence(
        self,
        workspace: DevWorkspace,
        *,
        diff: str,
        changed: list[str],
        secret_scan: dict[str, Any],
        delta: DependencyDelta,
    ) -> None:
        workspace.write('patches', 'change.diff', diff)
        workspace.write(
            'reports',
            'evidence.md',
            f'# Studio evidence\n\n'
            f'- Branch: {workspace.branch}\n'
            f'- Base commit: {workspace.base_commit}\n'
            f'- Changed files: {", ".join(changed) or "none"}\n'
            f'- Secret scan clean: {secret_scan.get("clean")}\n'
            f'- Dependency delta: {", ".join(delta.added) or "no new dependency"}\n'
            f'- Licence check: {delta.licence_check}\n'
            '- Merged: no\n'
            '- Pushed: no\n'
            '- Activated: no\n',
        )
        workspace.write(
            'reports',
            'dependencies.md',
            f'# Dependency and licence delta\n\n'
            f'- Files compared: {", ".join(delta.files_compared) or "none"}\n'
            f'- Added: {", ".join(delta.added) or "none"}\n'
            f'- Removed: {", ".join(delta.removed) or "none"}\n'
            f'- Modified: {", ".join(delta.modified) or "none"}\n'
            f'- Licence before: {delta.licence_before or "not declared"}\n'
            f'- Licence after: {delta.licence_after or "not declared"}\n'
            f'- Licence check: {delta.licence_check}\n'
            f'- Note: {delta.licence_note}\n',
        )

    def _run_record(
        self,
        *,
        task: StudioTask,
        status: StudioStatus,
        branch: str,
        workspace: DevWorkspace,
        changed: list[str],
        diff: str,
        command: str,
        results: list[SandboxResult],
        secret_scan: dict[str, Any],
        delta: DependencyDelta,
        errors: list[str],
        now: float,
        review: ReviewResult | None = None,
        rollback_plan: str = '',
    ) -> StudioRun:
        return StudioRun(
            run_id=new_id('stu'),
            task_id=task.task_id,
            status=status,
            summary=f'{task.task_id}: {task.title}'.strip(),
            branch=workspace.branch or branch,
            base_commit=workspace.base_commit,
            workspace=str(workspace.root),
            changed_files=changed,
            diff=diff,
            test_command=command,
            test_results=results,
            secret_scan=secret_scan,
            dependency_delta=delta,
            rollback_plan=rollback_plan,
            review=review,
            errors=errors,
            requires_owner_review=True,
            merged=False,
            pushed=False,
            activated=False,
            created_at=now,
        )

    def _empty_run(
        self,
        *,
        task: StudioTask,
        status: StudioStatus,
        branch: str,
        summary: str,
        errors: list[str],
        now: float,
    ) -> StudioRun:
        return StudioRun(
            run_id=new_id('stu'),
            task_id=task.task_id,
            status=status,
            summary=f'{task.task_id}: {summary}'.strip(),
            branch=branch,
            base_commit='',
            workspace='',
            changed_files=[],
            diff='',
            test_command=task.test_command,
            test_results=[],
            secret_scan={},
            dependency_delta=DependencyDelta(),
            rollback_plan='',
            review=None,
            errors=errors,
            requires_owner_review=True,
            merged=False,
            pushed=False,
            activated=False,
            created_at=now,
        )
