#!/usr/bin/env python3
"""Reconcile every Master Blueprint requirement against the source tree and the tests.

The blueprint's requirement table is the contract. This script reads it, reads the
machine-readable traceability map, and **verifies every claimed source and test path on
disk**. A requirement that claims evidence which does not exist is reported as
``unverified`` rather than trusted, and the generated document says so.

It also records, per requirement, what the acceptance matrix currently claims, so a
divergence between the two documents is visible instead of hidden.

Usage::

    python scripts/reconcile_requirements.py              # write docs/REQUIREMENT_RECONCILIATION.md
    python scripts/reconcile_requirements.py --check      # fail when the committed file is stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BLUEPRINT = PROJECT_ROOT / 'docs' / 'MASTER_BLUEPRINT.md'
#: The blueprint v1.3 upgrade addendum. It extends the blueprint, so its rows are
#: reconciled too. Without it a requirement that only the addendum names is invisible.
ADDENDUM = PROJECT_ROOT / 'docs' / 'BLUEPRINT_v1_3_UPGRADE.md'
TRACEABILITY = PROJECT_ROOT / 'docs' / 'TRACEABILITY.json'
ACCEPTANCE = PROJECT_ROOT / 'docs' / 'ACCEPTANCE_MATRIX.md'
OUTPUT = PROJECT_ROOT / 'docs' / 'REQUIREMENT_RECONCILIATION.md'

#: ``| CORE-01 | Task orchestration | P0 | A request becomes ... |``
_REQUIREMENT_ROW = re.compile(
    r'^\|\s*([A-Z][A-Z0-9\-]{2,12})\s*\|\s*([^|]+?)\s*\|\s*(P[0-3])\s*\|\s*([^|]+?)\s*\|',
    re.MULTILINE,
)

#: Rows in the blueprint v1.3 upgrade addendum: ``| UX-01 | P0 | behaviour | evidence |``.
#: The addendum carries the priority in the second column, not the third.
_ADDENDUM_ROW = re.compile(
    r'^\|\s*([A-Z][A-Z0-9\-]{2,12})\s*\|\s*(P[0-3])\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|',
    re.MULTILINE,
)

#: Rows in the acceptance matrix: ``| CORE-01 | Task orchestration | **Met** | evidence |``.
#: Only real requirement prefixes count, so a supply-chain row such as ``| SBOM |`` is not
#: mistaken for a requirement.
_REQUIREMENT_PREFIXES = (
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
#: A real requirement id always ends in a two-digit number (``PA-01``, ``DEV-SELF-01``).
#: Requiring that shape stops a legend row such as ``| **PARTIAL** | ... |`` from being
#: mistaken for a requirement.
_ACCEPTANCE_ROW = re.compile(
    r'^\|\s*\**((?:' + '|'.join(_REQUIREMENT_PREFIXES) + r')(?:-[A-Z]+)?-\d{2})\b[^|]*\|\s*([^|]+?)\s*\|\s*\**([A-Z ]+?)\**\s*\|',
    re.MULTILINE,
)

#: Statuses that mean "the engine exists and is tested".
_IMPLEMENTED = {'implemented'}


def parse_blueprint() -> dict[str, dict[str, str]]:
    requirements: dict[str, dict[str, str]] = {}
    for match in _REQUIREMENT_ROW.finditer(BLUEPRINT.read_text(encoding='utf-8')):
        requirement_id, capability, priority, acceptance = match.groups()
        requirements[requirement_id] = {
            'capability': capability.strip(),
            'priority': priority.strip(),
            'acceptance': acceptance.strip(),
        }
    return requirements


def parse_addendum() -> dict[str, dict[str, str]]:
    """The requirements the blueprint v1.3 upgrade addendum adds or refines.

    The addendum extends the blueprint rather than replacing it, so its rows are
    reconciled as requirements in their own right.
    """
    if not ADDENDUM.is_file():
        return {}
    requirements: dict[str, dict[str, str]] = {}
    for match in _ADDENDUM_ROW.finditer(ADDENDUM.read_text(encoding='utf-8')):
        requirement_id, priority, capability, acceptance = match.groups()
        if requirement_id not in _REQUIREMENT_PREFIXES and not any(
            requirement_id.startswith(prefix) for prefix in _REQUIREMENT_PREFIXES
        ):
            continue
        requirements[requirement_id] = {
            'capability': capability.strip(),
            'priority': priority.strip(),
            'acceptance': acceptance.strip(),
        }
    return requirements


def parse_acceptance() -> dict[str, str]:
    """The state each requirement carries in the acceptance matrix."""
    states: dict[str, str] = {}
    for match in _ACCEPTANCE_ROW.finditer(ACCEPTANCE.read_text(encoding='utf-8')):
        requirement_id, _capability, state = match.groups()
        states.setdefault(requirement_id, state.strip().strip('*').strip())
    return states


def load_traceability() -> dict[str, Any]:
    return json.loads(TRACEABILITY.read_text(encoding='utf-8'))['requirements']


def _existing(paths: list[str]) -> list[str]:
    return [path for path in paths if (PROJECT_ROOT / path).exists()]


def _missing(paths: list[str]) -> list[str]:
    return [path for path in paths if not (PROJECT_ROOT / path).exists()]


def reconcile() -> list[dict[str, Any]]:
    blueprint = parse_blueprint()
    # The addendum extends the blueprint, so its rows are reconciled too.
    for requirement_id, spec in parse_addendum().items():
        blueprint.setdefault(requirement_id, spec)
    traceability = load_traceability()
    acceptance = parse_acceptance()

    rows: list[dict[str, Any]] = []
    for requirement_id, spec in blueprint.items():
        entry = traceability.get(requirement_id)
        if entry is None:
            rows.append(
                {
                    'id': requirement_id,
                    'capability': spec['capability'],
                    'priority': spec['priority'],
                    'acceptance': spec['acceptance'],
                    'status': 'not_in_traceability',
                    'verdict': 'MISSING',
                    'evidence': [],
                    'missing': [],
                    'note': 'The blueprint names this requirement but the traceability map does not.',
                    'matrix': acceptance.get(requirement_id, 'not stated'),
                }
            )
            continue

        declared_status = str(entry.get('status', 'unknown'))
        source = list(entry.get('source') or [])
        tests = list(entry.get('tests') or [])
        missing = _missing(source) + _missing(tests)
        present = _existing(source) + _existing(tests)

        if declared_status in _IMPLEMENTED and (missing or not tests):
            verdict = 'UNVERIFIED'
        elif declared_status == 'partial':
            verdict = 'PARTIAL'
        elif declared_status == 'unimplemented':
            verdict = 'NOT STARTED'
        else:
            verdict = declared_status.upper()

        rows.append(
            {
                'id': requirement_id,
                'capability': spec['capability'],
                'priority': spec['priority'],
                'acceptance': spec['acceptance'],
                'status': declared_status,
                'verdict': verdict,
                'evidence': present,
                'missing': missing,
                'note': str(entry.get('note', '')),
                'matrix': acceptance.get(requirement_id, 'not stated'),
            }
        )

    # A traceability entry with no blueprint row is also a divergence.
    for requirement_id in traceability:
        if requirement_id not in blueprint:
            rows.append(
                {
                    'id': requirement_id,
                    'capability': '(not in the blueprint table)',
                    'priority': '-',
                    'acceptance': '-',
                    'status': str(traceability[requirement_id].get('status', 'unknown')),
                    'verdict': 'EXTRA',
                    'evidence': [],
                    'missing': [],
                    'note': 'The traceability map names a requirement the blueprint table does not.',
                    'matrix': acceptance.get(requirement_id, 'not stated'),
                }
            )
    return rows


def render(rows: list[dict[str, Any]]) -> str:
    lines = [
        '# Requirement reconciliation',
        '',
        'Generated by `scripts/reconcile_requirements.py`. Do not edit by hand: run the script.',
        '',
        'Every row is checked against the filesystem. A requirement whose claimed source or test',
        'does not exist is reported as **UNVERIFIED**, never trusted.',
        '',
        '| ID | Capability | Priority | Traceability | Verdict | Acceptance matrix | Evidence on disk |',
        '|---|---|---|---|---|---|---|',
    ]
    for row in rows:
        evidence = '<br>'.join(f'`{path}`' for path in row['evidence']) or '—'
        lines.append(
            f'| {row["id"]} | {row["capability"]} | {row["priority"]} | {row["status"]} | '
            f'**{row["verdict"]}** | {row["matrix"]} | {evidence} |'
        )

    lines += ['', '## Detail', '']
    for row in rows:
        lines.append(f'### {row["id"]} — {row["capability"]} ({row["priority"]})')
        lines.append('')
        lines.append(f'- Blueprint acceptance: {row["acceptance"]}')
        lines.append(f'- Traceability status: `{row["status"]}` → **{row["verdict"]}**')
        lines.append(f'- Acceptance matrix says: {row["matrix"]}')
        if row['missing']:
            lines.append(f'- **Missing on disk:** {", ".join(f"`{path}`" for path in row["missing"])}')
        lines.append(f'- Note: {row["note"]}')
        lines.append('')
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Reconcile blueprint requirements with the source tree.')
    parser.add_argument('--check', action='store_true', help='Fail when the committed document is stale')
    args = parser.parse_args(argv)

    rows = reconcile()
    text = render(rows)

    if args.check:
        if not OUTPUT.is_file():
            print(f'missing: {OUTPUT}', file=sys.stderr)
            return 1
        if OUTPUT.read_text(encoding='utf-8') != text:
            print(f'stale: {OUTPUT} does not match the blueprint and the tree', file=sys.stderr)
            return 1
        print(f'reconciliation is current ({len(rows)} requirements)')
        return 0

    OUTPUT.write_text(text, encoding='utf-8')
    unverified = [row['id'] for row in rows if row['verdict'] == 'UNVERIFIED']
    missing = [row['id'] for row in rows if row['verdict'] == 'MISSING']
    print(f'wrote {OUTPUT} ({len(rows)} requirements)')
    if unverified:
        print(f'UNVERIFIED: {", ".join(unverified)}')
    if missing:
        print(f'MISSING from traceability: {", ".join(missing)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
