"""The workflow lifecycle: propose, review, version, disable and delete (SKILL-01).

The rules under test are the ones that keep a learned workflow from becoming an
unreviewed action:

* a proposal is a candidate and is never reusable;
* only the owner may approve one;
* publishing a new version keeps the old one, and an earlier approval never
  silently covers new steps;
* a disabled workflow is never reusable, and it can be enabled again;
* deleting removes the workflow and its versions, and is recorded.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.errors import NotFound, Refused
from jarvis.memory.workflows import WorkflowStatus


def test_a_proposal_is_a_candidate_and_is_never_reusable(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        workflows = app.memory.workflows
        candidate = workflows.propose(
            name='weekly report', steps=['collect', 'write', 'review'], source='owner'
        )
        assert candidate.status is WorkflowStatus.CANDIDATE
        assert candidate.is_reusable is False
        assert workflows.reusable() == []
        assert [item.name for item in workflows.candidates()] == ['weekly report']


def test_a_proposal_without_a_name_or_a_step_is_refused(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        workflows = app.memory.workflows
        with pytest.raises(Refused):
            workflows.propose(name='  ', steps=['collect'])
        with pytest.raises(Refused):
            workflows.propose(name='empty', steps=['   '])


def test_only_the_owner_can_approve_a_workflow(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        workflows = app.memory.workflows
        candidate = workflows.propose(name='weekly report', steps=['collect'])
        with pytest.raises(Refused):
            workflows.approve(candidate.workflow_id)
        approved = workflows.approve(candidate.workflow_id, owner_id='local-owner')
        assert approved.status is WorkflowStatus.APPROVED
        assert approved.approved_by == 'local-owner'
        assert [item.name for item in workflows.reusable()] == ['weekly report']


def test_publishing_a_version_keeps_the_old_one_and_asks_again(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        workflows = app.memory.workflows
        candidate = workflows.propose(
            name='weekly report', steps=['collect', 'write', 'review']
        )
        workflows.approve(candidate.workflow_id, owner_id='local-owner')

        published = workflows.publish_version(
            candidate.workflow_id,
            steps=['collect', 'write'],
            notes='the review step was dropped',
            owner_id='local-owner',
        )
        assert published.content_version == 2
        # The earlier approval does not cover the new steps.
        assert published.status is WorkflowStatus.CANDIDATE
        assert published.approved_at is None
        assert workflows.reusable() == []

        history = workflows.versions(candidate.workflow_id)
        assert [item.content_version for item in history] == [1, 2]
        assert history[0].steps == ('collect', 'write', 'review')
        assert history[1].steps == ('collect', 'write')
        assert history[1].created_by == 'local-owner'


def test_the_review_surface_shows_what_changed(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        workflows = app.memory.workflows
        candidate = workflows.propose(name='weekly report', steps=['collect', 'write'])
        workflows.publish_version(candidate.workflow_id, steps=['collect', 'write', 'publish'])

        review = workflows.review()
        assert len(review) == 1
        row = review[0]
        assert row['awaiting_decision'] is True
        assert row['version_count'] == 2
        assert row['changes']['added'] == ['publish']
        assert row['changes']['removed'] == []


def test_a_disabled_workflow_is_not_reusable_and_can_be_enabled_again(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        workflows = app.memory.workflows
        candidate = workflows.propose(name='weekly report', steps=['collect'])
        workflows.approve(candidate.workflow_id, owner_id='local-owner')

        disabled = workflows.disable(candidate.workflow_id)
        assert disabled.disabled is True
        assert disabled.status is WorkflowStatus.APPROVED
        assert disabled.is_reusable is False
        assert workflows.reusable() == []
        # The history is kept.
        assert len(workflows.versions(candidate.workflow_id)) == 1

        enabled = workflows.enable(candidate.workflow_id)
        assert enabled.disabled is False
        assert len(workflows.reusable()) == 1


def test_deleting_a_workflow_removes_it_and_is_recorded(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        workflows = app.memory.workflows
        candidate = workflows.propose(name='weekly report', steps=['collect'])
        workflows.approve(candidate.workflow_id, owner_id='local-owner')

        assert workflows.delete(candidate.workflow_id, owner_id='local-owner') is True
        assert workflows.list_workflows() == []
        with pytest.raises(NotFound):
            workflows.get(candidate.workflow_id)

        events = [event['event'] for event in app.audit.recent(100)]
        assert 'workflow.deleted' in events
        assert app.audit.verify_chain()['intact'] is True


def test_a_workflow_survives_a_restart(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        candidate = app.memory.workflows.propose(
            name='weekly report', steps=['collect', 'write']
        )
        app.memory.workflows.approve(candidate.workflow_id, owner_id='local-owner')
        app.memory.workflows.publish_version(candidate.workflow_id, steps=['collect'])

    with App.open(root) as app:
        workflows = app.memory.workflows
        restored = workflows.get(candidate.workflow_id)
        assert restored.status is WorkflowStatus.CANDIDATE
        assert restored.steps == ('collect',)
        assert [item.content_version for item in workflows.versions(candidate.workflow_id)] == [1, 2]
