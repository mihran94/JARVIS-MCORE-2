"""The gap detector must see every requirement the owner contract names.

The blueprint v1.2 and the v1.3 upgrade addendum are two documents, and the roadmap
was revised to v1.4. A requirement that only the addendum names must still be
tracked, and a traceability claim must still be checked against the filesystem.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jarvis.selfdev.gaps import (
    _ADDENDUM_ROW,
    _REQUIREMENT_PREFIXES,
    _requirement_ids,
    detect_gaps,
)

#: The requirement ids the blueprint v1.3 upgrade addendum adds.
ADDENDUM_REQUIREMENTS = (
    'UX-01',
    'UX-02',
    'INT-01',
    'MIS-01',
    'ADP-01',
    'SKILL-01',
    'COMP-01',
    'SETUP-01',
    'QUAL-01',
)

#: The requirement ids the blueprint v1.2 names.
BLUEPRINT_REQUIREMENTS = (
    'CORE-01',
    'CORE-02',
    'SEC-01',
    'SEC-02',
    'VOI-01',
    'WIN-01',
    'CTRL-01',
    'FILE-01',
    'UI-01',
    'MEM-01',
    'BROW-01',
    'MCP-01',
    'PA-01',
    'DEV-01',
    'DEV-SELF-01',
    'CRE-01',
    'YT-01',
    'OFF-01',
    'MOB-01',
    'EXT-01',
)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_the_addendum_prefixes_are_recognised():
    for prefix in ('UX', 'INT', 'MIS', 'ADP', 'SKILL', 'COMP', 'SETUP', 'QUAL'):
        assert prefix in _REQUIREMENT_PREFIXES


def test_the_addendum_is_in_the_repository_and_is_read():
    root = _project_root()
    addendum = root / 'docs' / 'BLUEPRINT_v1_3_UPGRADE.md'
    assert addendum.is_file(), 'the blueprint v1.3 upgrade addendum must be in the repository'
    rows = _ADDENDUM_ROW.findall(addendum.read_text(encoding='utf-8'))
    found = {row[0] for row in rows}
    for requirement in ADDENDUM_REQUIREMENTS:
        assert requirement in found, f'{requirement} is not read from the addendum'


def test_every_requirement_of_both_documents_is_detected():
    root = _project_root()
    found = {
        item[0]
        for item in _requirement_ids(
            root / 'docs' / 'MASTER_BLUEPRINT.md',
            root / 'docs' / 'COMPLETE_EXECUTION_ROADMAP_v1_4.md',
            root / 'docs' / 'BLUEPRINT_v1_3_UPGRADE.md',
        )
    }
    for requirement in BLUEPRINT_REQUIREMENTS + ADDENDUM_REQUIREMENTS:
        assert requirement in found, f'{requirement} is not detected'


def test_the_newest_roadmap_is_the_one_that_is_read():
    root = _project_root()
    assert (root / 'docs' / 'COMPLETE_EXECUTION_ROADMAP_v1_4.md').is_file()
    gaps = detect_gaps(root)
    assert gaps, 'the detector must still find the roadmap task rows'
    task_ids = {gap.requirement_id for gap in gaps}
    assert any(item.startswith('F') for item in task_ids)


def test_every_traceability_claim_is_true_of_the_filesystem():
    """A claim that names a file that is not there is a stale map, not evidence."""
    root = _project_root()
    requirements = json.loads((root / 'docs' / 'TRACEABILITY.json').read_text(encoding='utf-8'))['requirements']
    for requirement_id, claim in requirements.items():
        source = [item for item in claim.get('source', []) if not (root / item).exists()]
        tests = [item for item in claim.get('tests', []) if not (root / item).exists()]
        assert not source, f'{requirement_id} names a source file that is not there: {source}'
        assert not tests, f'{requirement_id} names a test file that is not there: {tests}'
        if claim['status'] == 'implemented':
            assert claim.get('tests'), f'{requirement_id} claims implemented with no test file'
        if claim['status'] == 'partial':
            assert claim.get('source'), f'{requirement_id} claims partial with no source file'


def test_the_addendum_requirements_are_in_the_traceability_map():
    root = _project_root()
    requirements = json.loads((root / 'docs' / 'TRACEABILITY.json').read_text(encoding='utf-8'))['requirements']
    for requirement in ADDENDUM_REQUIREMENTS:
        assert requirement in requirements, f'{requirement} is missing from the traceability map'
        assert requirements[requirement]['note'], f'{requirement} has no note'


@pytest.mark.parametrize('requirement', ADDENDUM_REQUIREMENTS)
def test_an_addendum_requirement_is_not_reported_as_an_unimplemented_gap(requirement):
    """The addendum requirement must be classified, not reported as missing."""
    root = _project_root()
    gaps = {gap.requirement_id: gap for gap in detect_gaps(root)}
    assert requirement in gaps, f'{requirement} is not tracked at all'
    assert gaps[requirement].status.value != 'unimplemented'
