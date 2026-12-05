"""Priority-based gap selection: value, not alphabet.

The selector must be deterministic, explainable and bounded. These tests pin all three:
the blueprint priority dominates, a credential-blocked gap is deprioritised rather than
hidden, the risk score never leaves [0.0, 1.0], and the same input always produces the
same answer.
"""

from __future__ import annotations

from jarvis.selfdev.gaps import Gap, select_by_priority, select_priority_task
from jarvis.selfdev.models import GapStatus
from jarvis.selfdev.selection import MAX_RISK_POINTS, rank_gaps, score_gap


def _gap(**overrides) -> Gap:
    base = {
        'gap_id': 'gap_1',
        'requirement_id': 'CORE-01',
        'title': 'Orchestration',
        'priority': 'P1',
        'status': GapStatus.UNIMPLEMENTED,
        'reason': 'no evidence on disk',
    }
    base.update(overrides)
    return Gap(**base)


# ------------------------------------------------------------------ the priority
def test_p0_outranks_p1():
    selection = select_by_priority(
        [
            _gap(gap_id='gap_p1', requirement_id='CORE-01', priority='P1'),
            _gap(gap_id='gap_p0', requirement_id='CORE-01', priority='P0'),
        ]
    )
    assert selection is not None
    assert selection.gap.gap_id == 'gap_p0'
    assert selection.score.priority_points == 60.0


def test_p1_outranks_p2_and_p2_outranks_p3():
    ranking = rank_gaps(
        [
            _gap(gap_id='gap_p3', requirement_id='CORE-03', priority='P3'),
            _gap(gap_id='gap_p2', requirement_id='CORE-02', priority='P2'),
            _gap(gap_id='gap_p1', requirement_id='CORE-01', priority='P1'),
        ]
    )
    assert [score.gap_id for score in ranking] == ['gap_p1', 'gap_p2', 'gap_p3']


def test_the_selection_is_not_alphabetical():
    """A later requirement id with a higher priority still wins."""
    selection = select_by_priority(
        [
            _gap(gap_id='gap_a', requirement_id='AAA-01', priority='P2'),
            _gap(gap_id='gap_z', requirement_id='ZZZ-01', priority='P0'),
        ]
    )
    assert selection is not None
    assert selection.gap.requirement_id == 'ZZZ-01'


def test_the_selection_is_not_input_order():
    gaps = [
        _gap(gap_id='gap_a', requirement_id='AAA-01', priority='P1'),
        _gap(gap_id='gap_b', requirement_id='BBB-01', priority='P0'),
        _gap(gap_id='gap_c', requirement_id='CCC-01', priority='P2'),
    ]
    forward = select_by_priority(gaps)
    backward = select_by_priority(list(reversed(gaps)))
    assert forward is not None and backward is not None
    assert forward.gap.gap_id == backward.gap.gap_id == 'gap_b'
    assert [score.gap_id for score in forward.ranking] == [score.gap_id for score in backward.ranking]


def test_the_selection_is_deterministic():
    gaps = [
        _gap(gap_id='gap_a', requirement_id='AAA-01', priority='P1'),
        _gap(gap_id='gap_b', requirement_id='BBB-01', priority='P1'),
    ]
    first = select_by_priority(gaps)
    second = select_by_priority(gaps)
    assert first is not None and second is not None
    assert first.score.total == second.score.total
    assert first.gap.gap_id == second.gap.gap_id


def test_a_tie_breaks_on_a_stable_key():
    """Two identical gaps must resolve the same way every time."""
    gaps = [
        _gap(gap_id='gap_b', requirement_id='BBB-01', priority='P1'),
        _gap(gap_id='gap_a', requirement_id='AAA-01', priority='P1'),
    ]
    selection = select_by_priority(gaps)
    assert selection is not None
    assert selection.gap.gap_id == 'gap_a'
    assert selection.score.tie_break_key == 'AAA-01:gap_a'


# ------------------------------------------------------------------ the factors
def test_a_credential_blocked_gap_is_deprioritised_but_still_ranked():
    selection = select_by_priority(
        [
            _gap(gap_id='gap_blocked', requirement_id='CORE-01', priority='P0', needs_owner_credential=True),
            _gap(gap_id='gap_free', requirement_id='CORE-02', priority='P1'),
        ]
    )
    assert selection is not None
    assert selection.gap.gap_id == 'gap_free'
    blocked = next(score for score in selection.ranking if score.gap_id == 'gap_blocked')
    assert blocked.credential_penalty < 0
    assert blocked.needs_owner_credential is True
    assert len(selection.ranking) == 2


def test_a_partial_implementation_is_scored_differently_from_a_greenfield_gap():
    partial = score_gap(_gap(status=GapStatus.PARTIAL))
    greenfield = score_gap(_gap(status=GapStatus.UNIMPLEMENTED))
    assert partial.implementation_points != greenfield.implementation_points
    assert partial.reasons != greenfield.reasons


def test_the_risk_score_is_bounded():
    risky = score_gap(
        _gap(
            status=GapStatus.UNVERIFIED,
            priority='P3',
            suggested_paths=['src/jarvis/policy/engine.py', 'src/jarvis/audit/log.py'],
            acceptance='merge the branch and deploy the payment service',
        )
    )
    assert 0.0 <= risky.risk_score <= 1.0
    assert -MAX_RISK_POINTS <= risky.risk_points <= 0.0
    safe = score_gap(_gap())
    assert 0.0 <= safe.risk_score <= 1.0


def test_an_implemented_requirement_is_not_a_candidate():
    selection = select_by_priority([_gap(status=GapStatus.IMPLEMENTED)])
    assert selection is None
    assert rank_gaps([_gap(status=GapStatus.IMPLEMENTED)]) == []
    assert len(rank_gaps([_gap(status=GapStatus.IMPLEMENTED)], include_implemented=True)) == 1


def test_there_is_no_selection_without_a_candidate():
    assert select_by_priority([]) is None
    assert select_priority_task([]) is None


# ------------------------------------------------------------------ explainability
def test_the_score_breakdown_explains_the_choice():
    selection = select_by_priority(
        [_gap(requirement_id='SEC-01', title='Approval safety', priority='P0', acceptance='must never merge')]
    )
    assert selection is not None
    score = selection.score
    assert score.reasons
    assert any('priority' in reason for reason in score.reasons)
    assert any('risk' in reason for reason in score.reasons)
    assert score.total == round(
        score.priority_points
        + score.criticality_points
        + score.implementation_points
        + score.risk_points
        + score.credential_penalty,
        4,
    )


def test_the_selection_carries_the_ranking():
    selection = select_by_priority(
        [
            _gap(gap_id='gap_a', requirement_id='AAA-01', priority='P1'),
            _gap(gap_id='gap_b', requirement_id='BBB-01', priority='P0'),
        ]
    )
    assert selection is not None
    assert selection.considered == 2
    assert [score.gap_id for score in selection.ranking] == ['gap_b', 'gap_a']
    assert selection.ranking[0].total >= selection.ranking[1].total


def test_the_priority_task_helper_returns_the_gap():
    chosen = select_priority_task(
        [
            _gap(gap_id='gap_a', requirement_id='AAA-01', priority='P2'),
            _gap(gap_id='gap_b', requirement_id='BBB-01', priority='P0'),
        ]
    )
    assert chosen is not None
    assert chosen.gap_id == 'gap_b'
