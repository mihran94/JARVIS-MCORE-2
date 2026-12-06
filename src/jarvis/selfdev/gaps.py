"""Requirement gap detection.

Compares the blueprint's requirement IDs and the roadmap's task IDs against what the
source tree and the test suite actually contain. A gap is only reported when there is
evidence, and the evidence is reported with it.

The old JARVIS project and any private runtime data are excluded by construction: only
the current project root is scanned, and only ``src/`` and ``tests/`` are read.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ..core.ids import new_id
from .models import GapStatus
from .selection import GapScore, rank_gaps

#: Requirement IDs in the blueprint's priority table, e.g. ``| CORE-01 | ... |``.
_REQUIREMENT_ROW = re.compile(r'^\|\s*([A-Z][A-Z0-9\-]{2,12})\s*\|([^|]*)\|([^|]*)\|([^|]*)\|', re.MULTILINE)

#: Only these prefixes are product requirements. The roadmap also has milestone rows such
#: as ``R01``, which are not requirements and must never be selected as a task.
_REQUIREMENT_PREFIXES: tuple[str, ...] = (
    'CORE',
    'SEC',
    'VOI',
    'WIN',
    'FILE',
    'UI',
    'MEM',
    'CTRL',
    'BROW',
    'MCP',
    'PA',
    'DEV',
    'DEV-SELF',
    'CRE',
    'YT',
    'OFF',
    'MOB',
    'EXT',
    # The blueprint v1.3 upgrade addendum adds these requirement families.
    'UX',
    'INT',
    'MIS',
    'ADP',
    'SKILL',
    'COMP',
    'SETUP',
    'QUAL',
)

#: Requirement rows in the blueprint v1.3 upgrade addendum, e.g.
#: ``| UX-01 | P0 | ... | ... |``. The addendum carries the priority in the
#: second column, not the third, so it needs its own reader.
_ADDENDUM_ROW = re.compile(
    r'^\|\s*([A-Z][A-Z0-9\-]{2,12})\s*\|\s*(P[0-3])\s*\|([^|]*)\|([^|]*)\|',
    re.MULTILINE,
)

#: Task IDs in the roadmap's tables, e.g. ``| F3-07 | ... | ... |``.
_TASK_ROW = re.compile(r'^\|\s*(F\d-\d{2})\s*\|([^|]*)\|([^|]*)\|([^|]*)\|', re.MULTILINE)

#: Priorities that are explicitly gated extensions rather than mandatory work.
_DEFERRED_PRIORITIES = ('P2', 'P3')

#: Requirements that can never be satisfied automatically because they need a credential,
#: a budget or a physical owner action.
_NEEDS_OWNER = re.compile(
    r'(?i)(live provider|credential|oauth|budget|api access|account|spending cap|'
    r'payment|sign[- ]?in|enrol)'
)

#: Never touch these paths, whatever a provider or a plan says.
FORBIDDEN_PATH_PARTS = (
    'jarvis-ai',
    'jarvis_ai',
    '.env',
    'auth',
    'credential',
    'keyring',
    'policy',
    'approvals',
    'audit',
    'sandbox',
    'emergency',
    'config',
)


class Gap(BaseModel):
    model_config = ConfigDict(extra='forbid')

    gap_id: str
    requirement_id: str
    title: str
    priority: str = ''
    phase: str = ''
    status: GapStatus
    reason: str
    evidence: list[str] = Field(default_factory=list)
    suggested_paths: list[str] = Field(default_factory=list)
    acceptance: str = ''
    needs_owner_credential: bool = False
    low_risk: bool = True


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def _requirement_ids(
    blueprint: Path,
    roadmap: Path | None,
    addendum: Path | None = None,
) -> list[tuple[str, str, str, str]]:
    """Return ``(id, title, priority, phase)`` for every requirement and task found.

    The blueprint v1.3 upgrade addendum extends the blueprint, so its requirement
    rows are read as well. A requirement the addendum refines keeps the addendum's
    priority and text, because that is the more specific requirement.
    """
    found: dict[str, tuple[str, str, str, str]] = {}

    for match in _REQUIREMENT_ROW.finditer(_read(blueprint)):
        req_id, title, priority, acceptance = (part.strip() for part in match.groups())
        if not re.fullmatch(r'[A-Z][A-Z0-9\-]{2,12}', req_id):
            continue
        if not any(req_id.startswith(prefix) for prefix in _REQUIREMENT_PREFIXES):
            continue
        found[req_id] = (req_id, title, priority, acceptance)

    if addendum and addendum.is_file():
        for match in _ADDENDUM_ROW.finditer(_read(addendum)):
            req_id, priority, behaviour, evidence = (part.strip() for part in match.groups())
            if not re.fullmatch(r'[A-Z][A-Z0-9\-]{2,12}', req_id):
                continue
            if not any(req_id.startswith(prefix) for prefix in _REQUIREMENT_PREFIXES):
                continue
            found[req_id] = (req_id, behaviour, priority, evidence)

    if roadmap and roadmap.is_file():
        for match in _TASK_ROW.finditer(_read(roadmap)):
            task_id, _implement, evidence, _ = (part.strip() for part in match.groups())
            if task_id in found:
                continue
            found[task_id] = (task_id, evidence[:120], '', '')

    return list(found.values())


def _scan_tree(project_root: Path) -> dict[str, list[str]]:
    """Map each requirement id to the places it is mentioned in source or tests."""
    hits: dict[str, list[str]] = {}
    for folder in ('src', 'tests'):
        base = project_root / folder
        if not base.is_dir():
            continue
        for path in base.rglob('*'):
            if not path.is_file() or path.suffix not in {'.py', '.ts', '.tsx', '.md', '.yml', '.yaml', '.toml'}:
                continue
            content = _read(path)
            if not content:
                continue
            relative = path.relative_to(project_root).as_posix()
            for req_id in re.findall(r'\b(?:[A-Z][A-Z0-9]{1,10}-\d{2}|F\d-\d{2})\b', content):
                hits.setdefault(req_id, []).append(relative)
    return hits


def _load_traceability(project_root: Path) -> dict[str, dict[str, object]]:
    """Read the machine-readable traceability map, if it exists.

    The map is a reviewable claim about where each requirement is implemented. It is not
    trusted: every claim is cross-checked against the filesystem below.
    """
    import json

    path = project_root / 'docs' / 'TRACEABILITY.json'
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    requirements = data.get('requirements')
    return requirements if isinstance(requirements, dict) else {}


def _exists(project_root: Path, relative: str) -> bool:
    return (project_root / relative).exists()


def _classify_with_traceability(
    project_root: Path,
    requirement_id: str,
    claim: dict[str, object],
    text_evidence: list[str],
) -> tuple[GapStatus, str, list[str]]:
    """Cross-check a traceability claim against what is actually on disk."""
    claimed = str(claim.get('status', 'unimplemented'))
    source = [str(item) for item in claim.get('source', []) or []]
    tests = [str(item) for item in claim.get('tests', []) or []]
    note = str(claim.get('note', ''))

    source_present = [item for item in source if _exists(project_root, item)]
    tests_present = [item for item in tests if _exists(project_root, item)]

    if claimed == 'implemented':
        if not tests_present:
            return (
                GapStatus.UNVERIFIED,
                f'{requirement_id} is claimed implemented but no test file exists on disk',
                sorted(set(source_present) | set(text_evidence))[:8],
            )
        return (
            GapStatus.IMPLEMENTED,
            f'{len(tests_present)} test file(s) verify {requirement_id}',
            sorted(set(source_present) | set(tests_present))[:8],
        )
    if claimed == 'partial':
        if not source_present:
            return (
                GapStatus.UNVERIFIED,
                f'{requirement_id} is claimed partial but no source file exists on disk',
                sorted(set(text_evidence))[:8],
            )
        return (
            GapStatus.PARTIAL,
            note or f'{requirement_id} is partially implemented',
            sorted(set(source_present) | set(text_evidence))[:8],
        )
    if source_present or tests_present:
        return (
            GapStatus.UNVERIFIED,
            f'{requirement_id} is recorded as unimplemented but files exist; the map is stale',
            sorted(set(source_present) | set(tests_present))[:8],
        )
    return (
        GapStatus.UNIMPLEMENTED,
        note or f'no source or test evidence for {requirement_id}',
        sorted(set(text_evidence))[:8],
    )


def _newest_roadmap(project_root: Path) -> Path:
    """The newest roadmap in the repository, falling back to the older one."""
    docs = project_root / 'docs'
    for name in (
        'COMPLETE_EXECUTION_ROADMAP_v1_4.md',
        'COMPLETE_EXECUTION_ROADMAP_v1_3.md',
    ):
        candidate = docs / name
        if candidate.is_file():
            return candidate
    return docs / 'COMPLETE_EXECUTION_ROADMAP_v1_3.md'


def detect_gaps(
    project_root: Path,
    *,
    blueprint: Path | None = None,
    roadmap: Path | None = None,
    addendum: Path | None = None,
) -> list[Gap]:
    """Find requirements with no implementation evidence in the source or test tree.

    The blueprint is read together with the v1.3 upgrade addendum, and the newest
    roadmap is read, so a requirement that only the addendum names is still tracked.
    """
    project_root = Path(project_root)
    blueprint = blueprint or (project_root / 'docs' / 'MASTER_BLUEPRINT.md')
    addendum = addendum or (project_root / 'docs' / 'BLUEPRINT_v1_3_UPGRADE.md')
    roadmap = roadmap or _newest_roadmap(project_root)

    hits = _scan_tree(project_root)
    traceability = _load_traceability(project_root)
    gaps: list[Gap] = []

    for req_id, title, priority, acceptance in _requirement_ids(blueprint, roadmap, addendum):
        text_evidence = sorted(set(hits.get(req_id, [])))
        claim = traceability.get(req_id)
        if isinstance(claim, dict):
            status, reason, evidence = _classify_with_traceability(
                project_root, req_id, claim, text_evidence
            )
        else:
            in_tests = [item for item in text_evidence if item.startswith('tests/')]
            if in_tests:
                status = GapStatus.IMPLEMENTED
                reason = f'{len(in_tests)} test file(s) reference {req_id}'
            elif any(item.startswith('src/') for item in text_evidence):
                status = GapStatus.PARTIAL
                reason = 'implementation is present but no test references the requirement id'
            elif text_evidence:
                status = GapStatus.UNVERIFIED
                reason = f'{req_id} is mentioned in {len(text_evidence)} place(s) but no source or test evidence'
            else:
                status = GapStatus.UNIMPLEMENTED
                reason = f'no source or test evidence for {req_id}'
            evidence = text_evidence[:8]
        in_src = [item for item in evidence if item.startswith('src/')]

        needs_owner = bool(_NEEDS_OWNER.search(f'{title} {acceptance}'))
        deferred = priority in _DEFERRED_PRIORITIES

        gaps.append(
            Gap(
                gap_id=new_id('gap'),
                requirement_id=req_id,
                title=title[:160],
                priority=priority,
                status=status,
                reason=reason,
                evidence=evidence[:8],
                suggested_paths=sorted({path for path in in_src}),
                acceptance=acceptance[:300],
                needs_owner_credential=needs_owner,
                low_risk=(not needs_owner) and (not deferred),
            )
        )

    return gaps


def select_bounded_task(gaps: list[Gap]) -> Gap | None:
    """Pick the lowest-risk actionable gap.

    A gap is only selectable when it is missing or partial, is not deferred, does not
    need an owner credential, and its acceptance can be checked by the local test suite.
    """
    actionable = [
        gap
        for gap in gaps
        if gap.status in (GapStatus.UNIMPLEMENTED, GapStatus.PARTIAL)
        and gap.low_risk
        and not gap.needs_owner_credential
    ]
    if not actionable:
        return None
    # Unimplemented first, then the earliest requirement id, so the choice is repeatable.
    actionable.sort(key=lambda gap: (gap.status != GapStatus.UNIMPLEMENTED, gap.requirement_id))
    return actionable[0]


class GapSelection(BaseModel):
    """A chosen gap together with the score breakdown that chose it.

    The breakdown is part of the result on purpose: a selection that cannot be
    explained is a selection the owner cannot trust.
    """

    model_config = ConfigDict(extra='forbid')

    gap: Gap
    score: GapScore
    ranking: list[GapScore] = Field(default_factory=list)
    considered: int = 0


def select_by_priority(gaps: list[Gap], *, include_implemented: bool = False) -> GapSelection | None:
    """Pick the highest-value gap and explain the choice.

    Unlike :func:`select_bounded_task`, this ranks by value rather than by name: the
    blueprint priority dominates, the requirement criticality adds a bounded bonus, a
    partial implementation is a small advantage, a bounded risk score is subtracted and
    a gap that waits on an owner credential is deprioritised. Ties break on a stable
    key, so the same input always produces the same answer.

    Returns ``None`` when there is no candidate at all.
    """
    ranking = rank_gaps(gaps, include_implemented=include_implemented)
    if not ranking:
        return None
    by_gap_id = {gap.gap_id: gap for gap in gaps}
    chosen = by_gap_id.get(ranking[0].gap_id)
    if chosen is None:  # pragma: no cover - defensive; the ids come from the same list
        return None
    return GapSelection(gap=chosen, score=ranking[0], ranking=ranking, considered=len(ranking))


def select_priority_task(gaps: list[Gap]) -> Gap | None:
    """The gap with the highest value, or ``None`` when there is no candidate.

    This is the value-ordered counterpart of :func:`select_bounded_task`. Both stay
    available: the bounded selector answers "what is safe?", this one answers "what is
    worth doing next?".
    """
    selection = select_by_priority(gaps)
    return selection.gap if selection is not None else None
