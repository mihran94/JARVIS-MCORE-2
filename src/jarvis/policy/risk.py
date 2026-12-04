"""Default risk policy (blueprint section 7).

| Level | Default policy |
|---|---|
| R0 read-only | allow within configured scope; log |
| R1 bounded reversible | exact single-use owner approval |
| R2 consequential | exact single-use owner approval |
| R3 restricted | denied; disabled by default |
"""

from __future__ import annotations

from ..tasks.models import RiskLevel

ALLOW = 'allow'
REQUIRE_APPROVAL = 'require_approval'
DENY = 'deny'

OUTCOMES = (ALLOW, REQUIRE_APPROVAL, DENY)

DEFAULT_OUTCOME: dict[RiskLevel, str] = {
    RiskLevel.R0: ALLOW,
    RiskLevel.R1: REQUIRE_APPROVAL,
    RiskLevel.R2: REQUIRE_APPROVAL,
    RiskLevel.R3: DENY,
}

#: Phase 1 permits no paid action at all. Any non-zero estimated cost is denied.
PHASE1_MAX_COST = 0.0
