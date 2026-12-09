"""Typed records for the owner-mediated Dot handoff.

Every record here describes something the owner can read, approve and then act on. No
field claims a delivery, a verification or a provider call that did not happen, and the
field names are chosen so that a recorded state cannot be read as a verified result.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class InboundKind(StrEnum):
    """What the owner pasted back from the private chat."""

    ADVICE = 'advice'
    PATCH_READY = 'patch_ready'
    PATCH_REJECTED = 'patch_rejected'


class QuotaState(StrEnum):
    """What is known about one provider's quota.

    ``UNKNOWN`` is the honest default. A quota that this client cannot see is never
    guessed at, and a limit that was actually reported is never downgraded.
    """

    UNKNOWN = 'unknown'
    NOT_APPLICABLE = 'not_applicable'
    KNOWN = 'known'
    LIMIT_REPORTED = 'limit_reported'


class DotDestination(BaseModel):
    """One owner-supplied private chat link, validated.

    ``fetched`` and ``parsed`` are both false forever: JARVIS hands the link to the
    owner's browser and never reads the conversation it shows.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    url: str
    host: str
    conversation_id: str
    scheme: str = 'https'
    single_conversation: bool = True
    #: The link came from the owner. JARVIS never verified it against the service.
    trust: str = 'owner_supplied'
    fetched: bool = False
    parsed: bool = False


class ProposedTest(BaseModel):
    """A test the owner could run. It is never run on the owner's behalf."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    command: str
    reason: str
    auto_run: bool = False


class DotDraft(BaseModel):
    """The exact text the owner pastes into the private chat.

    ``sent`` is always false. The owner reviews the draft and presses Send in the chat;
    JARVIS never sends anything.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    handoff_id: str
    destination: DotDestination
    text: str
    summary_sha256: str
    redactions: list[str] = Field(default_factory=list)
    excluded: list[str] = Field(default_factory=list)
    sent: bool = False
    dispatched: bool = False
    approval_granted: bool = False


class InboundReview(BaseModel):
    """A reviewed reply. Nothing in it has been run or activated."""

    model_config = ConfigDict(extra='forbid')

    handoff_id: str
    kind: InboundKind
    text: str = ''
    diff: str = ''
    changed_files: list[str] = Field(default_factory=list)
    proposed_tests: list[ProposedTest] = Field(default_factory=list)
    secret_scan: dict[str, object] = Field(default_factory=dict)
    rejected: list[str] = Field(default_factory=list)
    redactions: list[str] = Field(default_factory=list)
    worktree: str = ''
    branch: str = ''
    base_commit: str = ''
    rollback_plan: str = ''
    #: The hash the owner approves against. It is bound to this exact diff.
    approval_hash: str = ''
    auto_run: bool = False
    requires_owner_approval: bool = True
    activated: bool = False
    merged: bool = False


class ExecutionOutcome(BaseModel):
    """The result of one owner-approved sandboxed test run."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    handoff_id: str
    command: str
    executed: bool = False
    exit_code: int | None = None
    stdout: str = ''
    stderr: str = ''
    timed_out: bool = False
    #: A timeout is reported, never retried and never replayed.
    retried: bool = False
    replayed: bool = False
    isolation_ok: bool = False
    isolation_reason: str = ''
    activated: bool = False
    merged: bool = False


class OpenOutcome(BaseModel):
    """What happened when the owner's browser was pointed at the one link.

    ``page_read`` is false forever: JARVIS hands over a URL and never looks at the
    conversation. ``attempts`` is one: a refusal or a timeout is reported, never
    repeated.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    destination: DotDestination
    opened: bool = False
    attempts: int = 0
    detail: str = ''
    page_read: bool = False
    sent: bool = False


class ProviderAlternative(BaseModel):
    """One configured alternative the owner may switch to.

    The alternative is never invoked by this record. It shows the exact destination and
    the exact sanitised request so the owner can approve them.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str
    title: str
    kind: str
    configured: bool = False
    available: bool = False
    healthy: bool = False
    detail: str = ''
    network: bool = False
    inference: bool = False
    paid: bool = False
    local: bool = False
    free_tier: bool = False
    quota: QuotaState = QuotaState.UNKNOWN
    quota_detail: str = ''
    #: The exact destination a request would go to.
    destination: str = ''
    #: The exact sanitised request that would be sent.
    request_preview: str = ''
    requires_owner_approval: bool = True
    #: A paid provider needs a separate permission on top of the approval.
    paid_permission_required: bool = False
    #: The local preconditions of a request all hold. A paid provider additionally
    #: needs the owner's separate permission, which is asked for at approval time.
    usable_now: bool = False


class FallbackPlan(BaseModel):
    """What the owner may switch to, and why the run stopped where it did."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    reason: str
    current_provider_id: str
    alternatives: list[ProviderAlternative] = Field(default_factory=list)
    #: True when the current provider reported a limit through a supported connection.
    limit_reported: bool = False
    #: A reported limit stops the run. No limit is evaded and nothing is retried.
    stopped: bool = False
    quota_unknown: bool = True
    switching_requires_owner_approval: bool = True
    preview_sha256: str = ''


class ProviderSwitchApproval(BaseModel):
    """The owner's approval of one alternative, bound to the exact preview."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str
    destination: str
    request_preview: str
    approval_hash: str
    preview_sha256: str
    paid: bool = False
    paid_permission_required: bool = False
    #: The planning provider is chosen when the process starts, so an approved switch is
    #: recorded here and applied by the owner's next launch, not by this call.
    applied: bool = False
    applied_reason: str = ''
    requires_restart: bool = True
