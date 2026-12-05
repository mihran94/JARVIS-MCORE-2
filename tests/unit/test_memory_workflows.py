"""Workflow learning: a candidate is never reusable until the owner approves it."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.memory.workflows import WorkflowRegistry, WorkflowStatus
from jarvis.storage.db import Database

NOW = 1_700_000_000.0


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / 'state.sqlite3')
    yield database
    database.close()


@pytest.fixture
def registry(db) -> WorkflowRegistry:
    return WorkflowRegistry(db, actor='owner-a', clock=lambda: NOW)


def test_a_proposed_workflow_is_only_a_candidate(registry: WorkflowRegistry):
    workflow = registry.propose(name='weekly report', steps=['read the ledger', 'write the summary'])

    assert workflow.status is WorkflowStatus.CANDIDATE
    assert workflow.approved_at is None
    assert workflow.approved_by is None
    assert registry.reusable() == []
    assert [item.workflow_id for item in registry.candidates()] == [workflow.workflow_id]


def test_approval_needs_an_owner(registry: WorkflowRegistry):
    workflow = registry.propose(name='weekly report', steps=['read the ledger'])

    with pytest.raises(Refused) as caught:
        registry.approve(workflow.workflow_id)
    assert caught.value.code == 'workflow_approval_requires_owner'
    assert registry.reusable() == []


def test_an_approved_workflow_becomes_reusable(registry: WorkflowRegistry):
    workflow = registry.propose(name='weekly report', steps=['read the ledger'])

    approved = registry.approve(workflow.workflow_id, owner_id='owner-a')

    assert approved.status is WorkflowStatus.APPROVED
    assert approved.approved_by == 'owner-a'
    assert approved.approved_at == NOW
    assert [item.workflow_id for item in registry.reusable()] == [workflow.workflow_id]
    assert registry.candidates() == []


def test_a_rejected_workflow_is_never_reusable(registry: WorkflowRegistry):
    workflow = registry.propose(name='weekly report', steps=['read the ledger'])

    rejected = registry.reject(workflow.workflow_id, owner_id='owner-a', reason='not useful')

    assert rejected.status is WorkflowStatus.REJECTED
    assert registry.reusable() == []
    assert registry.candidates() == []


def test_a_workflow_can_be_retired(registry: WorkflowRegistry):
    workflow = registry.propose(name='weekly report', steps=['read the ledger'])
    registry.approve(workflow.workflow_id, owner_id='owner-a')

    retired = registry.retire(workflow.workflow_id)

    assert retired.status is WorkflowStatus.RETIRED
    assert registry.reusable() == []


def test_a_workflow_needs_a_name_and_at_least_one_step(registry: WorkflowRegistry):
    with pytest.raises(Refused) as caught:
        registry.propose(name='  ', steps=['read'])
    assert caught.value.code == 'empty_workflow_name'

    with pytest.raises(Refused) as caught:
        registry.propose(name='weekly report', steps=[])
    assert caught.value.code == 'empty_workflow_steps'


def test_an_unknown_workflow_raises(registry: WorkflowRegistry):
    with pytest.raises(NotFound):
        registry.get('wfl_' + '0' * 32)


def test_the_counts_report_every_status(registry: WorkflowRegistry):
    candidate = registry.propose(name='one', steps=['a'])
    registry.propose(name='two', steps=['b'])
    registry.approve(candidate.workflow_id, owner_id='owner-a')

    counts = registry.counts()

    assert counts['candidate'] == 1
    assert counts['approved'] == 1
    assert counts['rejected'] == 0
