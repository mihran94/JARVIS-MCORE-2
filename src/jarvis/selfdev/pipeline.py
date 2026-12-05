"""The DEV-SELF-01 pipeline.

gap -> plan -> prompt -> provider -> sanitise -> isolated worktree -> apply -> sandboxed
test -> (bounded correction retry) -> reviewable change bundle.

The engine stops at the bundle. It does not commit to the runtime branch, does not
merge, does not push, does not activate anything and does not modify the running
runtime, the approval mechanism, the policy engine, the sandbox or the emergency stop.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.errors import Refused
from ..core.ids import new_id
from ..core.redaction import redact
from .gaps import Gap, detect_gaps, select_bounded_task
from .isolation import IsolationBackend
from .models import Budget, ChangeBundle, PromptBundle, ProviderResponse, SandboxResult
from .prompts import build_prompt
from .providers import SelfDevProvider, build_providers, provider_report
from .sandbox import run_in_sandbox
from .sanitize import apply_patch, sanitize, scan_for_secrets
from .workspace import create_workspace, reset_worktree, worktree_changed_files, worktree_diff

DEFAULT_TEST_COMMAND = 'python -m pytest -q'


class SelfDevPipeline:
    """Prepares a verified change for owner review."""

    def __init__(
        self,
        *,
        project_root: Path,
        dev_root: Path,
        providers: dict[str, SelfDevProvider] | None = None,
        isolation: IsolationBackend | None = None,
    ) -> None:
        self.project_root = Path(project_root).resolve()
        self.dev_root = Path(dev_root).resolve()
        self.providers = providers if providers is not None else build_providers()
        #: ``None`` keeps the fail-closed default: no generated code is ever executed.
        self.isolation = isolation

    # ------------------------------------------------------------------ discovery
    def gaps(self) -> list[Gap]:
        return detect_gaps(self.project_root)

    def provider_status(self) -> list[dict[str, Any]]:
        return provider_report(self.providers)

    def plan(self, gap: Gap, *, provider_id: str = 'mock', budget: Budget | None = None) -> PromptBundle:
        return build_prompt(
            gap,
            provider_id=provider_id,
            project_root=self.project_root,
            budget=budget,
            test_command=DEFAULT_TEST_COMMAND,
        )

    # ----------------------------------------------------------------------- run
    def run(
        self,
        *,
        gap_id: str | None = None,
        provider_id: str = 'mock',
        budget: Budget | None = None,
        test_command: str = DEFAULT_TEST_COMMAND,
        max_retries: int | None = None,
    ) -> ChangeBundle:
        budget = budget or Budget()
        retries = budget.max_retries if max_retries is None else max_retries

        gaps = self.gaps()
        gap = self._select(gaps, gap_id)
        if gap is None:
            return ChangeBundle(
                bundle_id=new_id('bdl'),
                gap_id='',
                provider_id=provider_id,
                status='no_change',
                summary='no low-risk missing capability was found',
            )

        provider = self.providers.get(provider_id)
        if provider is None:
            return ChangeBundle(
                bundle_id=new_id('bdl'),
                gap_id=gap.gap_id,
                provider_id=provider_id,
                status='blocked',
                summary=f'no adapter is registered for provider {provider_id!r}',
                errors=[f'unknown provider {provider_id!r}'],
            )

        capability = provider.capability_status()
        if not capability.available:
            return ChangeBundle(
                bundle_id=new_id('bdl'),
                gap_id=gap.gap_id,
                provider_id=provider_id,
                status='blocked',
                summary=capability.detail,
                errors=[f'{capability.status}: {capability.detail}'],
            )

        task_id = new_id('sdt')
        try:
            workspace = create_workspace(
                self.project_root,
                dev_root=self.dev_root,
                task_id=task_id,
            )
        except Refused as exc:
            return ChangeBundle(
                bundle_id=new_id('bdl'),
                gap_id=gap.gap_id,
                provider_id=provider_id,
                status='blocked',
                summary='the isolated workspace could not be created',
                errors=[str(exc)],
            )

        bundle = self.plan(gap, provider_id=provider_id, budget=budget)
        bundle.test_command = test_command
        workspace.write(
            'plan',
            'task.md',
            f'# Task {task_id}\n\n'
            f'- Requirement: {gap.requirement_id} - {gap.title}\n'
            f'- Gap: {gap.reason}\n'
            f'- Provider: {provider_id}\n'
            f'- Test command: {test_command}\n'
            f'- Allowed paths: {", ".join(bundle.allowed_paths)}\n',
        )
        workspace.write('prompts', 'prompt.txt', f'{bundle.system}\n\n{bundle.user}\n')

        errors: list[str] = []
        prompts = [str(workspace.prompts / 'prompt.txt')]
        test_results: list[SandboxResult] = []
        applied_files: list[str] = []
        response: ProviderResponse | None = None
        sanitized = None

        attempt = 0
        while attempt <= retries:
            attempt += 1
            response = provider.complete(bundle, budget=budget)
            workspace.write(
                'responses',
                f'response-{attempt}.txt',
                redact(response.text) if response.text else f'ERROR: {response.error or ""}',
            )
            if response.error:
                errors.append(f'provider error: {response.error}')
                break

            sanitized = sanitize(
                response.text,
                allowed_paths=bundle.allowed_paths,
                max_changed_files=budget.max_changed_files,
            )
            if not sanitized.ok:
                errors.append(f'provider response rejected: {sanitized.reason} ({", ".join(sanitized.rejected)})')
                break

            ok, detail = apply_patch(workspace.workspace, sanitized.patch_text)
            if not ok:
                errors.append(f'the patch did not apply: {detail}')
                break
            applied_files = sanitized.files
            result = run_in_sandbox(
                workspace.workspace,
                command=test_command,
                timeout=budget.max_runtime_seconds,
                isolation=self.isolation,
            )
            test_results.append(result)
            if not result.isolation_ok:
                errors.append('the test run could not be isolated, so it is not accepted as evidence')
                break
            if result.exit_code == 0:
                break
            if attempt > retries:
                errors.append(f'the test command failed with exit code {result.exit_code}')
                break
            # Bounded correction: ask again with the failure output. The worktree is
            # reset first, so the correction applies to the base commit rather than to
            # the previous attempt's own output.
            reset_worktree(workspace)
            bundle = bundle.model_copy(
                update={
                    'user': (
                        f'{bundle.user}\n\n'
                        f'The previous attempt failed. Test output:\n{result.stdout[-4000:]}\n{result.stderr[-2000:]}\n'
                        'Fix the problem in the same diff format. Do not change anything else.'
                    )
                }
            )
            workspace.write('prompts', f'correction-{attempt}.txt', bundle.user)
            prompts.append(str(workspace.prompts / f'correction-{attempt}.txt'))

        diff = worktree_diff(workspace)
        changed = worktree_changed_files(workspace) or applied_files
        secret_scan = scan_for_secrets(diff)
        workspace.write('patches', 'change.diff', diff)
        workspace.write(
            'reports',
            'summary.md',
            f'# Change bundle\n\n'
            f'- Gap: {gap.requirement_id} - {gap.title}\n'
            f'- Provider: {provider_id} ({capability.status})\n'
            f'- Branch: {workspace.branch}\n'
            f'- Base commit: {workspace.base_commit}\n'
            f'- Changed files: {", ".join(changed) or "none"}\n'
            f'- Test command: {test_command}\n'
            f'- Secret scan clean: {secret_scan["clean"]}\n'
            f'- Errors: {"; ".join(errors) or "none"}\n'
            f'- Owner review required: yes\n'
            f'- Activated: no\n',
        )

        if errors:
            status = 'rejected' if any('rejected' in error for error in errors) else 'failed'
        elif not changed:
            status = 'no_change'
        else:
            status = 'prepared'

        return ChangeBundle(
            bundle_id=new_id('bdl'),
            gap_id=gap.gap_id,
            provider_id=provider_id,
            status=status,
            summary=f'{gap.requirement_id}: {gap.title}',
            workspace=str(workspace.root),
            branch=workspace.branch,
            base_commit=workspace.base_commit,
            changed_files=changed,
            diff=diff,
            test_command=test_command,
            test_results=test_results,
            secret_scan=secret_scan,
            rollback_plan=(
                'Remove the isolated worktree and its branch; the running source tree was '
                'never modified, so nothing needs to be reverted there.'
            ),
            prompts=prompts,
            errors=errors,
            requires_owner_review=True,
            activated=False,
            merged=False,
        )

    # ------------------------------------------------------------------- helpers
    @staticmethod
    def _select(gaps: list[Gap], gap_id: str | None) -> Gap | None:
        if gap_id:
            for gap in gaps:
                if gap.gap_id == gap_id:
                    return gap
            return None
        return select_bounded_task(gaps)
