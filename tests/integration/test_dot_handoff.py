"""Verify the owner-mediated Dot handoff through the real CLI."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.missions import CheckpointStatus


def cli(root: Path, *args: str, data: bytes = b'') -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, '-m', 'jarvis', '--root', str(root), *args],
        input=data, capture_output=True, timeout=15, check=False,
    )


def test_review_does_not_create_application_state_or_grant_approval(tmp_path: Path) -> None:
    root = tmp_path / 'unused'
    goal = 'கோப்பைச் சரிபார்'
    raw = json.dumps({'schema_version': 1, 'handoff_id': 'job-1', 'goal': goal}, ensure_ascii=False).encode()
    for _ in range(2):
        result = cli(root, 'handoff-preview', data=raw)
        assert result.returncode == 0, result.stderr
        preview = json.loads(result.stdout)
        assert preview['brief']['goal'] == goal
        assert preview['outcome'] == 'review_required'
        assert preview['received_sha256'] == hashlib.sha256(raw).hexdigest()
        # The brief is untrusted input that is only displayed.
        assert preview['trust'] == 'untrusted'
        assert preview['dispatched'] is preview['approval_granted'] is False
    assert not root.exists()


@pytest.mark.parametrize('raw', [
    b'',
    b'x' * 16385,
    b'\xff',
    b'{"schema_version":1,"handoff_id":"job","goal":"a","goal":"b"}',
    b'{"schema_version":true,"handoff_id":"job","goal":"a"}',
    b'{"schema_version":1,"handoff_id":"job","goal":"a","approved":true}',
    b'{"schema_version":1,"handoff_id":"../job","goal":"a"}',
    b'{"schema_version":1,"handoff_id":"job","goal":"\\ud800"}',
    b'{"schema_version":1,"handoff_id":"job","goal":" "}',
])
def test_bad_brief_refuses_without_touching_state(tmp_path: Path, raw: bytes) -> None:
    root = tmp_path / 'unused'
    result = cli(root, 'handoff-preview', data=raw)
    assert result.returncode == 1
    assert b'handoff_invalid' in result.stderr
    assert not result.stdout
    assert not root.exists()


def test_report_keeps_the_recorded_state_but_omits_private_text(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        mission = app.missions.create(goal='private goal', checkpoints=['private title'])
        app.missions.set_checkpoint(
            mission.mission_id,
            mission.checkpoints[0].checkpoint_id,
            status=CheckpointStatus.VERIFIED,
            evidence_count=3,
            detail='private detail',
        )
    result = cli(root, 'handoff-report', mission.mission_id)
    assert result.returncode == 0, result.stderr
    assert b'private' not in result.stdout
    assert json.loads(result.stdout) == {
        'schema_version': 1,
        'kind': 'recorded_mission_status',
        # The report claims a recorded state and nothing more.
        'verification': 'recorded_only',
        'mission_id': mission.mission_id,
        'plan_version': mission.plan_version,
        'mission_status': 'active',
        'execution_mode': 'tracking_only',
        'checkpoints': [{
            'step': mission.checkpoints[0].ordinal,
            'recorded_status': 'verified',
            'recorded_evidence_count': 3,
        }],
        'sent': False,
    }


def test_report_distinguishes_managed_verified_result(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        mission = app.missions.create(goal='Review machine state', checkpoints=['check my pc status'])
        result = app.mission_runner.advance(
            mission.mission_id, expected_version=1, checkpoint_id=mission.checkpoints[0].checkpoint_id,
        )
        assert result['outcome'] == 'completed'
    result = cli(root, 'handoff-report', mission.mission_id)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['execution_mode'] == 'managed'
    assert report['mission_status'] == 'completed'
    assert report['checkpoints'][0]['recorded_status'] == 'verified'
    assert report['checkpoints'][0]['recorded_evidence_count'] > 0
    assert report['verification'] == 'recorded_only'
    assert b'Review machine state' not in result.stdout

def test_a_manually_recorded_verified_checkpoint_is_still_only_recorded(tmp_path: Path) -> None:
    """A tracking-only checkpoint typed by the owner is never reported as verified."""
    root = tmp_path / 'data'
    with App.open(root) as app:
        mission = app.missions.create(goal='private goal', checkpoints=['private title'])
        app.missions.set_checkpoint(
            mission.mission_id,
            mission.checkpoints[0].checkpoint_id,
            status=CheckpointStatus.VERIFIED,
            evidence_count=9,
            detail='typed in by the owner',
        )
    result = cli(root, 'handoff-report', mission.mission_id)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    # The recorded state may say verified, but nothing claims it was verified.
    assert report['checkpoints'][0]['recorded_status'] == 'verified'
    assert report['verification'] == 'recorded_only'
    assert report['execution_mode'] == 'tracking_only'
    assert b'typed in by the owner' not in result.stdout
    assert b'private' not in result.stdout


def test_the_preview_creates_no_state_in_an_existing_installation(tmp_path: Path) -> None:
    """A preview against a live data root writes no mission, task, action or approval."""
    root = tmp_path / 'data'
    with App.open(root) as app:
        before = {
            table: app.db.scalar(f'SELECT COUNT(*) FROM {table}') or 0
            for table in (
                'missions', 'mission_checkpoints', 'mission_execution', 'tasks',
                'actions', 'approvals', 'execution_results', 'evidence',
            )
        }
    raw = json.dumps({'schema_version': 1, 'handoff_id': 'no-state', 'goal': 'anything'}).encode()
    for _ in range(2):
        result = cli(root, 'handoff-preview', data=raw)
        assert result.returncode == 0, result.stderr
    with App.open(root) as app:
        after = {
            table: app.db.scalar(f'SELECT COUNT(*) FROM {table}') or 0
            for table in before
        }
    assert after == before
