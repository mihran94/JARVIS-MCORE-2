"""The owner-mediated Dot handoff.

JARVIS never talks to the chat service. The owner supplies one private chat link, JARVIS
validates it, hands it to the owner's browser and shows a sanitised draft; the owner
reviews the draft, presses Send and copies the reply back. Everything that comes back
is untrusted advice: it is reviewed, shown as an exact diff and offered with proposed
tests that are not run. Nothing is merged, activated, pushed or paid for.
"""

from .destination import ALLOWED_HOSTS, validate_destination
from .draft import build_draft, sanitize_outbound
from .fallback import approve_alternative, build_plan
from .inbound import propose_tests, review_reply
from .models import (
    DotDestination,
    DotDraft,
    ExecutionOutcome,
    FallbackPlan,
    InboundKind,
    InboundReview,
    OpenOutcome,
    ProviderAlternative,
    ProviderSwitchApproval,
    QuotaState,
)
from .service import DotHandoffService

__all__ = [
    'ALLOWED_HOSTS',
    'DotDestination',
    'DotDraft',
    'DotHandoffService',
    'ExecutionOutcome',
    'FallbackPlan',
    'InboundKind',
    'InboundReview',
    'OpenOutcome',
    'ProviderAlternative',
    'ProviderSwitchApproval',
    'QuotaState',
    'approve_alternative',
    'build_draft',
    'build_plan',
    'propose_tests',
    'review_reply',
    'sanitize_outbound',
    'validate_destination',
]
