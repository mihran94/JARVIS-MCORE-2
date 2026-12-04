"""The requirement reconciliation must stay true to the blueprint and to the filesystem.

These tests are the guard against the two quiet failures this document exists to catch:
a requirement that claims evidence which is not on disk, and a blueprint requirement that
silently disappears from the traceability map.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECONCILIATION = PROJECT_ROOT / 'docs' / 'REQUIREMENT_RECONCILIATION.md'


def _load():
    path = PROJECT_ROOT / 'scripts' / 'reconcile_requirements.py'
    spec = importlib.util.spec_from_file_location('_jarvis_reconcile', path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


reconcile_module = _load()


def test_every_blueprint_requirement_is_reconciled() -> None:
    blueprint = reconcile_module.parse_blueprint()
    rows = {row['id']: row for row in reconcile_module.reconcile()}

    assert len(blueprint) >= 19, 'the blueprint requirement table was not parsed'
    for requirement_id in blueprint:
        assert requirement_id in rows, f'{requirement_id} is missing from the reconciliation'
        assert rows[requirement_id]['verdict'] != 'MISSING', (
            f'{requirement_id} is in the blueprint but not in docs/TRACEABILITY.json'
        )


def test_no_requirement_claims_evidence_that_is_not_on_disk() -> None:
    for row in reconcile_module.reconcile():
        assert row['missing'] == [], f'{row["id"]} claims missing evidence: {row["missing"]}'
        assert row['verdict'] != 'UNVERIFIED', f'{row["id"]} is unverified: {row["note"]}'


def test_an_implemented_requirement_always_names_a_test() -> None:
    traceability = reconcile_module.load_traceability()
    for requirement_id, entry in traceability.items():
        if entry.get('status') == 'implemented':
            assert entry.get('tests'), f'{requirement_id} claims implemented with no test'


def test_the_committed_reconciliation_is_current() -> None:
    assert RECONCILIATION.is_file(), 'docs/REQUIREMENT_RECONCILIATION.md must be committed'
    expected = reconcile_module.render(reconcile_module.reconcile())
    assert RECONCILIATION.read_text(encoding='utf-8') == expected, (
        'run python scripts/reconcile_requirements.py'
    )


def test_the_acceptance_matrix_and_traceability_agree_on_the_requirement_set() -> None:
    traceability = set(reconcile_module.load_traceability())
    acceptance = set(reconcile_module.parse_acceptance())
    blueprint = set(reconcile_module.parse_blueprint())

    # The acceptance matrix may describe more than the blueprint table (it has extra
    # sections), but it must never claim a requirement the traceability map does not know.
    assert acceptance - traceability == set(), (
        f'the acceptance matrix names unknown requirements: {sorted(acceptance - traceability)}'
    )
    assert blueprint <= traceability
