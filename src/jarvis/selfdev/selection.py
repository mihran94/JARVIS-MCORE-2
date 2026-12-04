"""Value-based gap selection.

The alphabetical selector in jarvis.selfdev.gaps.select_bounded_task stays available
and unchanged: it answers "which gap is the next safe one?". This module answers the
other question the studio asks: "of the gaps that are safe, which one is worth doing
next?".

The score is deliberately boring and fully explainable:

* the blueprint priority (P0 beats P1 beats P2 beats P3) dominates the ranking;
* the requirement family and its wording add a bounded criticality bonus;
* a well-scoped partial implementation is worth slightly more than a greenfield gap;
* a bounded risk score (0.0 - 1.0) is subtracted;
* a gap that is blocked on an owner credential is deprioritised, never hidden.

Every component is reported next to the total, so the owner can see why a gap was
chosen. Ties break on a stable key, so the same input always produces the same
answer: there is no wall clock, no randomness and no dictionary-order dependence.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from .models import GapStatus

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .gaps import Gap


#: Points per blueprint priority. P0 is mandatory work and always outranks the rest.
PRIORITY_POINTS: dict[str, float] = {
    'P0': 60.0,
    'P1': 45.0,
    'P2': 30.0,
    'P3': 15.0,
}

#: A requirement with no priority in the blueprint is worth little, but not nothing.
UNKNOWN_PRIORITY_POINTS = 8.0

#: Priorities that mark a gated extension rather than mandatory work.
DEFERRED_PRIORITIES: tuple[str, ...] = ('P2', 'P3')

#: The criticality bonus is bounded so it can never outweigh the priority.
MAX_CRITICALITY_POINTS = 40.0
CRITICALITY_KEYWORD_POINTS = 4.0
MAX_KEYWORD_BOOST = 12.0

#: Criticality per requirement family. The longest matching prefix wins, so DEV-SELF
#: is never mistaken for DEV.
CRITICALITY_BY_PREFIX: dict[str, float] = {
    'SEC': 40.0,
    'CORE': 34.0,
    'CTRL': 30.0,
    'BROW': 26.0,
    'MCP': 26.0,
    'PA': 26.0,
    'MEM': 22.0,
    'UI': 22.0,
    'VOI': 20.0,
    'FILE': 20.0,
    'DEV-SELF': 18.0,
    'DEV': 18.0,
    'CRE': 12.0,
    'YT': 12.0,
    'OFF': 10.0,
    'MOB': 8.0,
    'EXT': 6.0,
}

#: Word groups that mark a requirement as safety- or control-critical.
CRITICALITY_KEYWORDS: tuple[tuple[str, str], ...] = (
    (r'(?i)\bapprov', 'approval'),
    (r'(?i)\b(safety|emergency|guard|refus)', 'safety'),
    (r'(?i)\b(audit|policy|permission|isolation)', 'control'),
    (r'(?i)\bnever\b|\bmust\b|\bwithout\b', 'mandatory'),
)

#: Points for the implementation state. A partial implementation is already scoped, so
#: the remaining change is smaller and easier to verify than a greenfield gap.
IMPLEMENTATION_POINTS: dict[GapStatus, float] = {
    GapStatus.UNIMPLEMENTED: 8.0,
    GapStatus.PARTIAL: 12.0,
    GapStatus.UNVERIFIED: 2.0,
    GapStatus.IMPLEMENTED: 0.0,
}

#: A gap that needs an owner credential is deprioritised, not hidden.
CREDENTIAL_PENALTY = 35.0

#: The risk penalty is bounded: at most this many points are ever subtracted.
MAX_RISK_POINTS = 30.0

#: The risk components and their weights. The weights sum to 1.0, so the risk score is
#: always inside [0.0, 1.0].
RISK_WEIGHTS: dict[str, float] = {
    'forbidden_path': 0.35,
    'scope_width': 0.20,
    'contradictory_evidence': 0.15,
    'consequential_acceptance': 0.15,
    'deferred_priority': 0.15,
}

#: Acceptance text that names a consequential operation.
_CONSEQUENTIAL = re.compile(
    r'(?i)\b(merge|deploy|push|publish|payment|purchase|credential|api[ _-]?key|'
    r'delete|remove|rotate|install)\b'
)


class GapScore(BaseModel):
    """The explainable score breakdown for one candidate gap."""

    model_config = ConfigDict(extra='forbid')

    gap_id: str
    requirement_id: str
    title: str = ''
    priority: str = ''
    status: GapStatus
    total: float = 0.0
    priority_points: float = 0.0
    criticality_points: float = 0.0
    implementation_points: float = 0.0
    risk_points: float = 0.0
    risk_score: float = 0.0
    credential_penalty: float = 0.0
    needs_owner_credential: bool = False
    reasons: list[str] = Field(default_factory=list)
    tie_break_key: str = ''


def _priority_points(gap: Gap) -> tuple[float, str]:
    priority = (gap.priority or '').strip().upper()
    points = PRIORITY_POINTS.get(priority, UNKNOWN_PRIORITY_POINTS)
    if priority in PRIORITY_POINTS:
        return points, f'blueprint priority {priority} is worth {points:g} points'
    return points, f'blueprint priority {priority or "unset"} is worth {points:g} points'


def _criticality_points(gap: Gap) -> tuple[float, str]:
    requirement_id = (gap.requirement_id or '').strip().upper()
    base = 0.0
    family = ''
    for prefix in sorted(CRITICALITY_BY_PREFIX, key=len, reverse=True):
        if requirement_id.startswith(prefix):
            base = CRITICALITY_BY_PREFIX[prefix]
            family = prefix
            break
    text = f'{gap.title} {gap.acceptance}'
    matched = [name for pattern, name in CRITICALITY_KEYWORDS if re.search(pattern, text)]
    boost = min(MAX_KEYWORD_BOOST, CRITICALITY_KEYWORD_POINTS * len(matched))
    points = round(min(MAX_CRITICALITY_POINTS, base + boost), 4)
    detail = f'criticality {points:g} points'
    if family:
        detail += f' (family {family} is worth {base:g}'
        detail += f', keyword boost {boost:g})' if boost else ')'
    if matched:
        detail += f'; matched {", ".join(matched)}'
    return points, detail


def _implementation_points(gap: Gap) -> tuple[float, str]:
    points = IMPLEMENTATION_POINTS.get(gap.status, 0.0)
    if gap.status is GapStatus.PARTIAL:
        detail = ('the gap is partially implemented, so the remaining change is scoped: '
                  f'{points:g} points')
    elif gap.status is GapStatus.UNIMPLEMENTED:
        detail = f'nothing is implemented yet: {points:g} points'
    elif gap.status is GapStatus.UNVERIFIED:
        detail = ('the evidence is contradictory, so the gap needs reconciling first: '
                  f'{points:g} points')
    else:
        detail = f'the requirement is already implemented: {points:g} points'
    return points, detail


def _risk_score(gap: Gap) -> tuple[float, str]:
    """A bounded risk score in [0.0, 1.0]."""
    from .gaps import FORBIDDEN_PATH_PARTS

    paths = list(gap.suggested_paths)
    lowered_paths = [path.lower() for path in paths]
    forbidden = any(part.lower() in path for path in lowered_paths for part in FORBIDDEN_PATH_PARTS)
    components: dict[str, float] = {
        'forbidden_path': 1.0 if forbidden else 0.0,
        'scope_width': min(len(paths) / 5.0, 1.0),
        'contradictory_evidence': 1.0 if gap.status is GapStatus.UNVERIFIED else 0.0,
        'consequential_acceptance': 1.0 if _CONSEQUENTIAL.search(f'{gap.title} {gap.acceptance}') else 0.0,
        'deferred_priority': 1.0 if (gap.priority or '').strip().upper() in DEFERRED_PRIORITIES else 0.0,
    }
    score = round(min(1.0, max(0.0, sum(RISK_WEIGHTS[name] * value for name, value in components.items()))), 4)
    active = [name for name, value in components.items() if value > 0.0]
    detail = f'risk score {score:g} of 1.0'
    if active:
        detail += f' ({", ".join(sorted(active))})'
    return score, detail


def score_gap(gap: Gap) -> GapScore:
    """Score one gap and explain every component."""
    priority_points, priority_reason = _priority_points(gap)
    criticality_points, criticality_reason = _criticality_points(gap)
    implementation_points, implementation_reason = _implementation_points(gap)
    risk_score, risk_reason = _risk_score(gap)
    risk_points = -round(risk_score * MAX_RISK_POINTS, 4)
    credential_penalty = -CREDENTIAL_PENALTY if gap.needs_owner_credential else 0.0

    total = round(
        priority_points + criticality_points + implementation_points + risk_points + credential_penalty,
        4,
    )

    reasons = [
        priority_reason,
        criticality_reason,
        implementation_reason,
        f'{risk_reason}, which subtracts {abs(risk_points):g} points',
    ]
    if gap.needs_owner_credential:
        reasons.append(
            f'the gap is blocked on an owner credential, so it is deprioritised by '
            f'{CREDENTIAL_PENALTY:g} points'
        )

    return GapScore(
        gap_id=gap.gap_id,
        requirement_id=gap.requirement_id,
        title=gap.title,
        priority=(gap.priority or '').strip().upper(),
        status=gap.status,
        total=total,
        priority_points=priority_points,
        criticality_points=criticality_points,
        implementation_points=implementation_points,
        risk_points=risk_points,
        risk_score=risk_score,
        credential_penalty=credential_penalty,
        needs_owner_credential=gap.needs_owner_credential,
        reasons=reasons,
        tie_break_key=f'{gap.requirement_id}:{gap.gap_id}',
    )


def rank_gaps(gaps: list[Gap], *, include_implemented: bool = False) -> list[GapScore]:
    """Rank candidate gaps by value, best first.

    Implemented requirements are not candidates: there is nothing left to do. Ties
    break on the stable requirement_id:gap_id key, so the order never depends on the
    input order, the clock or the hash seed.
    """
    scores = [
        score_gap(gap)
        for gap in gaps
        if include_implemented or gap.status is not GapStatus.IMPLEMENTED
    ]
    scores.sort(key=lambda score: (-score.total, score.tie_break_key))
    return scores
