"""The owner-approved coding fallback.

When a clarification goes unanswered, or a provider reports a limit through a supported
connection, the owner needs to see what else this installation could use. This module
lists the alternatives that are configured here, shows the exact destination and the
exact sanitised request each one would use, and marks an unknown quota as unknown.

It never switches a provider on its own. A switch needs an owner approval bound to the
preview, and a paid provider needs a separate permission on top of that. A reported
limit stops the run: no limit is evaded, nothing is retried elsewhere, nothing is
scraped and no consumer chat is written to automatically.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..core.errors import Refused
from .draft import sanitize_outbound
from .models import FallbackPlan, ProviderAlternative, ProviderSwitchApproval, QuotaState
from .status import voice_endpoint


@dataclass(frozen=True)
class KnownAlternative:
    """One provider this installation knows about, and what it would cost."""

    provider_id: str
    title: str
    kind: str
    endpoint: str
    paid: bool
    local: bool
    free_tier: bool
    network: bool
    inference: bool
    quota: QuotaState
    quota_detail: str




def _known_alternatives() -> tuple[KnownAlternative, ...]:
    """The catalogue, built from the endpoints the transports actually publish."""
    return (
        KnownAlternative(
            provider_id='ollama-local',
            title='Ollama local planner',
            kind='planning',
            endpoint='http://127.0.0.1:11434',
            paid=False,
            local=True,
            free_tier=False,
            network=False,
            inference=True,
            quota=QuotaState.NOT_APPLICABLE,
            quota_detail='a local model has no vendor quota',
        ),
        KnownAlternative(
            provider_id='mock',
            title='Deterministic mock planner',
            kind='planning',
            endpoint='none (no network)',
            paid=False,
            local=True,
            free_tier=False,
            network=False,
            inference=False,
            quota=QuotaState.NOT_APPLICABLE,
            quota_detail='no inference runs at all',
        ),
        KnownAlternative(
            provider_id='gemini_live',
            title='Gemini Live, owner-verified Free tier',
            kind='voice',
            endpoint=voice_endpoint('gemini_live'),
            paid=False,
            local=False,
            free_tier=True,
            network=True,
            inference=True,
            quota=QuotaState.UNKNOWN,
            quota_detail='the free tier quota is not reported to this client',
        ),
        KnownAlternative(
            provider_id='openai',
            title='OpenAI realtime voice',
            kind='voice',
            endpoint=voice_endpoint('openai'),
            paid=True,
            local=False,
            free_tier=False,
            network=True,
            inference=True,
            quota=QuotaState.UNKNOWN,
            quota_detail='the account quota is not reported to this client',
        ),
        KnownAlternative(
            provider_id='minimax',
            title='MiniMax realtime voice',
            kind='voice',
            endpoint=voice_endpoint('minimax'),
            paid=True,
            local=False,
            free_tier=False,
            network=True,
            inference=True,
            quota=QuotaState.UNKNOWN,
            quota_detail='the account quota is not reported to this client',
        ),
        KnownAlternative(
            provider_id='groq',
            title='Groq speech to text',
            kind='voice',
            endpoint=voice_endpoint('groq'),
            paid=True,
            local=False,
            free_tier=False,
            network=True,
            inference=True,
            quota=QuotaState.UNKNOWN,
            quota_detail='the account quota is not reported to this client',
        ),
    )


def build_plan(
    *,
    reason: str,
    current_provider_id: str,
    request_text: str = '',
    limit_reported: bool = False,
    status_lookup: Callable[[str], Mapping[str, object]] | None = None,
) -> FallbackPlan:
    """List the configured alternatives the owner may choose from.

    ``status_lookup`` reports the live state of one provider. It is optional, so the
    plan can be produced from the catalogue alone; anything it does not know stays
    unknown rather than being assumed to be fine.
    """
    preview, _ = sanitize_outbound(request_text)
    alternatives: list[ProviderAlternative] = []

    for known in _known_alternatives():
        status: Mapping[str, object] = {}
        if status_lookup is not None:
            try:
                status = status_lookup(known.provider_id) or {}
            except Exception:
                status = {}

        quota = known.quota
        quota_detail = known.quota_detail
        reported = status.get('quota')
        if isinstance(reported, str) and reported:
            try:
                quota = QuotaState(reported)
            except ValueError:
                quota = QuotaState.UNKNOWN
                quota_detail = 'the reported quota state was not recognised'
        detail = str(status.get('detail', '') or '')

        configured = bool(status.get('configured', False))
        available = bool(status.get('available', False))
        healthy = bool(status.get('healthy', False))
        # Local readiness only. A paid provider additionally needs the owner's separate
        # permission, and that permission is asked for and checked when the switch is
        # approved, not baked into the plan.
        usable = configured and available and healthy

        alternatives.append(
            ProviderAlternative(
                provider_id=known.provider_id,
                title=known.title,
                kind=known.kind,
                configured=configured,
                available=available,
                healthy=healthy,
                detail=detail,
                network=known.network,
                inference=known.inference,
                paid=known.paid,
                local=known.local,
                free_tier=known.free_tier,
                quota=quota,
                quota_detail=quota_detail,
                destination=known.endpoint,
                request_preview=preview,
                requires_owner_approval=True,
                paid_permission_required=known.paid,
                usable_now=usable,
            )
        )

    return FallbackPlan(
        reason=reason,
        current_provider_id=current_provider_id,
        alternatives=alternatives,
        limit_reported=limit_reported,
        # A reported limit stops the run here. Nothing is retried elsewhere.
        stopped=limit_reported,
        quota_unknown=any(item.quota is QuotaState.UNKNOWN for item in alternatives),
        switching_requires_owner_approval=True,
        preview_sha256=hashlib.sha256(preview.encode('utf-8')).hexdigest(),
    )


def approve_alternative(
    plan: FallbackPlan,
    provider_id: str,
    *,
    owner_approved: bool,
    approval_hash: str,
    paid_permission: bool = False,
) -> ProviderSwitchApproval:
    """Record the owner's approval of one alternative.

    The approval is bound to the exact preview hash, so it cannot be moved to another
    provider or another request. Nothing is switched here: the planning provider is
    chosen when the process starts, so the approval is recorded and the owner's next
    launch applies it.
    """
    if not owner_approved:
        raise Refused('The owner must approve the switch explicitly', code='fallback_not_approved')
    if not approval_hash or approval_hash != plan.preview_sha256:
        raise Refused('The approval does not match the preview that was shown', code='fallback_hash_mismatch')

    chosen = next((item for item in plan.alternatives if item.provider_id == provider_id), None)
    if chosen is None:
        known = ', '.join(item.provider_id for item in plan.alternatives)
        raise Refused(f'Unknown alternative {provider_id!r}; known: {known}', code='fallback_unknown_provider')
    if chosen.paid_permission_required and not paid_permission:
        raise Refused(
            f'{chosen.provider_id} is a paid provider and needs a separate permission',
            code='fallback_paid_permission_required',
        )
    if not chosen.usable_now:
        raise Refused(
            f'{chosen.provider_id} is not usable right now: {chosen.detail or "not configured"}',
            code='fallback_not_usable',
        )

    return ProviderSwitchApproval(
        provider_id=chosen.provider_id,
        destination=chosen.destination,
        request_preview=chosen.request_preview,
        approval_hash=approval_hash,
        preview_sha256=plan.preview_sha256,
        paid=chosen.paid,
        paid_permission_required=chosen.paid_permission_required,
        applied=False,
        applied_reason=(
            'the planning provider is chosen when the process starts, so this approval is '
            'recorded and applied by the owner next launch'
        ),
        requires_restart=True,
    )
