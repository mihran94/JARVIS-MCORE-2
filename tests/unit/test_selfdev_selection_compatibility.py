"""The existing alphabetical selector keeps working.

The value-based selector is an addition, not a replacement. These tests pin the old
behaviour so a future change cannot quietly swap one for the other.
"""

from __future__ import annotations

from jarvis.selfdev.gaps import Gap, select_bounded_task, select_by_priority
from jarvis.selfdev.models import GapStatus


def _gap(**overrides) -> Gap:
    base = {
        'gap_id': 'gap_1',
        'requirement_id': 'CORE-01',
        'title': 'Orchestration',
        'priority': 'P1',
        'status': GapStatus.UNIMPLEMENTED,
        'reason': 'no evidence on disk',
        'low_risk': True,
    }
    base.update(overrides)
    return Gap(**base)


def test_the_alphabetical_selector_still_picks_the_earliest_requirement_id():
    gaps = [
        _gap(gap_id='gap_b', requirement_id='BBB-01'),
        _gap(gap_id='gap_a', requirement_id='AAA-01'),
    ]
    chosen = select_bounded_task(gaps)
    assert chosen is not None
    assert chosen.requirement_id == 'AAA-01'


def test_the_alphabetical_selector_still_refuses_a_credential_gap():
    gaps = [
        _gap(gap_id='gap_a', requirement_id='AAA-01', needs_owner_credential=True, low_risk=False),
        _gap(gap_id='gap_b', requirement_id='BBB-01'),
    ]
    chosen = select_bounded_task(gaps)
    assert chosen is not None
    assert chosen.requirement_id == 'BBB-01'


def test_the_alphabetical_selector_still_returns_none_when_nothing_is_actionable():
    assert select_bounded_task([]) is None
    assert select_bounded_task([_gap(status=GapStatus.IMPLEMENTED)]) is None


def test_both_selectors_are_available_at_the_same_time():
    """The value selector may choose a different gap; the old one is untouched."""
    gaps = [
        _gap(gap_id='gap_a', requirement_id='AAA-01', priority='P3'),
        _gap(gap_id='gap_b', requirement_id='BBB-01', priority='P0'),
    ]
    bounded = select_bounded_task(gaps)
    valued = select_by_priority(gaps)
    assert bounded is not None and valued is not None
    assert bounded.requirement_id == 'AAA-01'
    assert valued.gap.requirement_id == 'BBB-01'
