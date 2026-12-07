"""The owner-mediated Dot handoff, end to end.

One flow, and every step of it is the owner's:

1. ``preview`` validates the one private chat link and assembles the sanitised draft.
2. ``open`` hands that link to the owner's browser. It is the only external action in
   the whole flow, and JARVIS never reads the page the browser shows.
3. The owner pastes the draft, presses Send in the chat, and copies the reply back.
4. ``reply`` reviews the pasted reply as untrusted advice and prepares a reviewed
   change bundle in a throwaway worktree. Nothing runs and nothing is activated.
5. ``run`` executes the owner's approved tests inside the sandbox, exactly once.

Emergency stop cancels at every step. Nothing is ever retried and nothing is ever
replayed, so a timeout ends the attempt instead of quietly repeating it.
"""

from __future__ import annotations

import webbrowser
from collections.abc import Callable, Mapping
from pathlib import Path

from ..core.errors import Refused
from ..selfdev.isolation import IsolationBackend
from ..selfdev.sandbox import run_in_sandbox
from .destination import validate_destination
from .draft import build_draft
from .fallback import approve_alternative, build_plan
from .inbound import review_reply
from .models import (
    DotDraft,
    ExecutionOutcome,
    FallbackPlan,
    InboundReview,
    OpenOutcome,
    ProviderSwitchApproval,
)


#: The default opener hands the URL to the owner's own browser. It is never a fetch.
def _default_opener(url: str) -> bool:
    return bool(webbrowser.open(url))


class DotHandoffService:
    """Everything the owner does around one private chat conversation."""

    def __init__(
        self,
        *,
        opener: Callable[[str], bool] | None = None,
        stopped: Callable[[], bool] | None = None,
    ):
        self._opener = opener or _default_opener
        self._stopped = stopped or (lambda: False)

    def _check_stopped(self) -> None:
        if self._stopped():
            raise Refused('Emergency stop is active', code='emergency_stop_active')

    def preview(
        self,
        *,
        link: str,
        goal: str,
        report: Mapping[str, object],
        handoff_id: str,
    ) -> DotDraft:
        """Validate the link and assemble the draft. Nothing is sent."""
        self._check_stopped()
        destination = validate_destination(link)
        return build_draft(
            handoff_id=handoff_id,
            goal=goal,
            report=report,
            destination=destination,
        )

    def open_destination(self, *, link: str) -> OpenOutcome:
        """Point the owner's browser at the one link, once.

        This is the whole of the external surface of the handoff. JARVIS does not
        fetch the URL, does not read the page and does not send anything; the owner
        reviews the draft and presses Send. A failure is reported, never retried.
        """
        self._check_stopped()
        destination = validate_destination(link)

        opened = False
        detail = ''
        try:
            opened = bool(self._opener(destination.url))
        except Exception as exc:  # noqa: BLE001 - the owner must see why it did not open
            detail = f'{type(exc).__name__}: {exc}'[:200]
        else:
            if not opened:
                detail = 'the browser refused the link'

        return OpenOutcome(
            destination=destination,
            opened=opened,
            # Exactly one attempt. A timeout or a refusal is reported, not repeated.
            attempts=1,
            detail=detail,
            page_read=False,
            sent=False,
        )

    def review(
        self,
        *,
        text: str,
        handoff_id: str,
        allowed_paths: list[str],
        project_root: Path | None = None,
        dev_root: Path | None = None,
        task_id: str | None = None,
    ) -> InboundReview:
        """Review the owner's pasted reply as untrusted advice."""
        self._check_stopped()
        return review_reply(
            text,
            handoff_id=handoff_id,
            allowed_paths=allowed_paths,
            project_root=project_root,
            dev_root=dev_root,
            task_id=task_id,
        )

    def run_tests(
        self,
        *,
        review: InboundReview,
        owner_approved: bool,
        approval_hash: str,
        command: str | None = None,
        isolation: IsolationBackend | None = None,
        timeout: float = 120.0,
    ) -> ExecutionOutcome:
        """Run one owner-approved command in the sandbox, once.

        The approval is bound to the exact diff hash, so it cannot be moved to another
        change. The sandbox itself refuses to execute anything until it has proved its
        isolation, and a refusal is reported as a refusal.
        """
        self._check_stopped()

        if not owner_approved:
            raise Refused('The owner must approve the test run explicitly', code='dot_run_not_approved')
        if not approval_hash or approval_hash != review.approval_hash:
            raise Refused('The approval does not match the reviewed diff', code='dot_run_hash_mismatch')
        if not review.worktree:
            raise Refused('There is no reviewed worktree to run in', code='dot_run_no_worktree')

        chosen = command or (review.proposed_tests[0].command if review.proposed_tests else 'python -m pytest -q')
        result = run_in_sandbox(Path(review.worktree), command=chosen, timeout=timeout, isolation=isolation)

        return ExecutionOutcome(
            handoff_id=review.handoff_id,
            command=chosen,
            executed=bool(result.isolation.get('execution_started')),
            exit_code=result.exit_code,
            stdout=result.stdout,
            stderr=result.stderr,
            timed_out=result.timed_out,
            # A timeout ends the attempt. It is never retried and never replayed.
            retried=False,
            replayed=False,
            isolation_ok=result.isolation_ok,
            isolation_reason=str(result.isolation.get('isolation_reason', '') or ''),
            activated=False,
            merged=False,
        )

    def fallback(
        self,
        *,
        reason: str,
        current_provider_id: str,
        request_text: str = '',
        limit_reported: bool = False,
        status_lookup: Callable[[str], Mapping[str, object]] | None = None,
    ) -> FallbackPlan:
        """Show the configured alternatives the owner may choose from."""
        self._check_stopped()
        return build_plan(
            reason=reason,
            current_provider_id=current_provider_id,
            request_text=request_text,
            limit_reported=limit_reported,
            status_lookup=status_lookup,
        )

    def approve_fallback(
        self,
        plan: FallbackPlan,
        provider_id: str,
        *,
        owner_approved: bool,
        approval_hash: str,
        paid_permission: bool = False,
    ) -> ProviderSwitchApproval:
        """Record the owner's approval of one alternative."""
        self._check_stopped()
        return approve_alternative(
            plan,
            provider_id,
            owner_approved=owner_approved,
            approval_hash=approval_hash,
            paid_permission=paid_permission,
        )
