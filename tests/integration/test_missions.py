"""The mission tracker: a goal, its checkpoints and the quality gate.

The rule under test is simple and is the whole point: a mission may only be
completed when every checkpoint is verified or deliberately skipped. A mission that
claims to be done while a step is still open is the failure mode this closes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.errors import InvalidState, NotFound, Refused, ValidationFailed
from jarvis.missions import CheckpointStatus, MissionStatus


def test_a_mission_without_a_checkpoint_is_refused(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        with pytest.raises(ValidationFailed):
            app.missions.create(goal='prepare the weekly report')
        with pytest.raises(ValidationFailed):
            app.missions.create(goal='')


def test_a_mission_survives_a_restart(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        mission = app.missions.create(
            goal='prepare the weekly report',
            checkpoints=['collect the numbers', 'write the summary', 'review it'],
        )
        mission_id = mission.mission_id
        assert mission.progress['total'] == 3
        assert mission.progress['settled'] == 0
        assert mission.status is MissionStatus.ACTIVE

    with App.open(root) as app:
        restored = app.missions.get(mission_id)
        assert restored.goal == 'prepare the weekly report'
        assert len(restored.checkpoints) == 3
        assert restored.status is MissionStatus.ACTIVE


def test_a_mission_cannot_be_completed_while_a_checkpoint_is_open(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        mission = app.missions.create(
            goal='prepare the weekly report',
            checkpoints=['collect the numbers', 'write the summary'],
        )
        checkpoint = mission.checkpoints[0]
        app.missions.set_checkpoint(
            mission.mission_id, checkpoint.checkpoint_id, status=CheckpointStatus.VERIFIED
        )

        with pytest.raises(Refused) as caught:
            app.missions.complete(mission.mission_id)
        assert caught.value.code == 'mission_quality_gate'
        # The refusal names the checkpoint that is still open.
        assert 'write the summary' in str(caught.value)

        still = app.missions.get(mission.mission_id)
        assert still.status is MissionStatus.ACTIVE
        assert still.ready_to_complete is False


def test_a_verified_mission_completes(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        mission = app.missions.create(
            goal='prepare the weekly report',
            checkpoints=['collect the numbers', 'write the summary'],
        )
        for checkpoint in mission.checkpoints:
            app.missions.set_checkpoint(
                mission.mission_id,
                checkpoint.checkpoint_id,
                status=CheckpointStatus.VERIFIED,
                evidence_count=2,
            )
        completed = app.missions.complete(mission.mission_id)
        assert completed.status is MissionStatus.COMPLETED
        assert completed.completed_at is not None
        assert completed.progress['percent'] == 100
        assert completed.progress['verified'] == 2

        # A completed mission is not completed twice.
        with pytest.raises(InvalidState):
            app.missions.complete(mission.mission_id)


def test_a_skipped_checkpoint_settles_the_mission(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        mission = app.missions.create(
            goal='prepare the weekly report',
            checkpoints=['collect the numbers', 'optional chart'],
        )
        first, second = mission.checkpoints
        app.missions.set_checkpoint(
            mission.mission_id, first.checkpoint_id, status=CheckpointStatus.VERIFIED
        )
        app.missions.set_checkpoint(
            mission.mission_id, second.checkpoint_id, status=CheckpointStatus.SKIPPED
        )
        completed = app.missions.complete(mission.mission_id)
        assert completed.status is MissionStatus.COMPLETED
        assert completed.progress['verified'] == 1
        assert completed.progress['settled'] == 2


def test_a_settled_checkpoint_is_not_moved_again(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        mission = app.missions.create(
            goal='prepare the weekly report', checkpoints=['collect the numbers']
        )
        checkpoint = mission.checkpoints[0]
        app.missions.set_checkpoint(
            mission.mission_id, checkpoint.checkpoint_id, status=CheckpointStatus.VERIFIED
        )
        with pytest.raises(InvalidState):
            app.missions.set_checkpoint(
                mission.mission_id, checkpoint.checkpoint_id, status=CheckpointStatus.FAILED
            )
        unchanged = app.missions.get(mission.mission_id)
        assert unchanged.checkpoints[0].status is CheckpointStatus.VERIFIED


def test_a_blocked_mission_is_resumed_and_a_failed_one_is_not(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        mission = app.missions.create(
            goal='prepare the weekly report', checkpoints=['collect the numbers']
        )
        blocked = app.missions.block(mission.mission_id, reason='waiting for the owner')
        assert blocked.status is MissionStatus.BLOCKED
        resumed = app.missions.resume(mission.mission_id)
        assert resumed.status is MissionStatus.ACTIVE

        failed = app.missions.fail(mission.mission_id, reason='the source was wrong')
        assert failed.status is MissionStatus.FAILED
        with pytest.raises(InvalidState):
            app.missions.resume(mission.mission_id)


def test_a_mission_records_a_linked_task_and_its_audit_trail(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        from support import REPORT_GOAL

        task = app.orchestrator.submit(REPORT_GOAL)
        task_id = task['task']['task_id']
        mission = app.missions.create(
            goal='prepare the weekly report', checkpoints=['run the report']
        )
        linked = app.missions.link_task(mission.mission_id, task_id)
        assert linked.task_ids == (task_id,)
        events = {event['event'] for event in app.audit.recent(100)}
        assert 'mission.created' in events
        assert 'mission.task_linked' in events
        assert app.audit.verify_chain()['intact'] is True


def test_an_unknown_mission_is_not_found(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app, pytest.raises(NotFound):
        app.missions.get('msn_00000000000000000000000000000000')
