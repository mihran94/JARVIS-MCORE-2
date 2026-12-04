"""The workflow is an explicit, durable state machine over the ten stages."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from test_youtube_helpers import fill_stages, ready_bundle, write_and_complete

from jarvis.core.errors import InvalidState, NotFound, Refused
from jarvis.storage.db import Database
from jarvis.youtube.models import STAGE_ORDER, Bundle, BundleStatus, Stage, StageArtifact
from jarvis.youtube.schema import apply as apply_schema
from jarvis.youtube.studio import build_youtube_studio


def studio(tmp_path, **kwargs):
    db = Database(tmp_path / 'state.sqlite3')
    return build_youtube_studio(db=db, workspace=tmp_path / 'youtube', **kwargs)


def test_a_new_bundle_starts_at_the_research_stage(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title', brief='a brief')
    assert bundle.current_stage is Stage.RESEARCH
    assert bundle.status is BundleStatus.IN_PROGRESS
    assert len(bundle.stages) == len(STAGE_ORDER)
    assert all(state.status == 'pending' for state in bundle.stages.values())


def test_every_stage_records_its_artifact_and_its_checksum(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    artifact = write_and_complete(
        instance,
        bundle.bundle_id,
        Stage.RESEARCH,
        filename='research.md',
        payload='# research\n\n' + 'evidence ' * 40,
        kind='research',
    )
    state = instance.get(bundle.bundle_id).stage(Stage.RESEARCH)
    assert state.status == 'complete'
    assert state.artifact is not None
    assert state.artifact.checksum == artifact.checksum
    assert state.artifact.byte_length == artifact.byte_length
    assert state.artifact.provenance == {}


def test_the_provenance_is_kept(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    write_and_complete(
        instance,
        bundle.bundle_id,
        Stage.RESEARCH,
        filename='research.md',
        payload='evidence ' * 40,
        kind='research',
        provenance={'source': 'the owner'},
    )
    state = instance.get(bundle.bundle_id).stage(Stage.RESEARCH)
    assert state.artifact.provenance == {'source': 'the owner'}


def test_a_stage_cannot_be_skipped(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    artifact = instance.write_stage_record(
        bundle.bundle_id,
        Stage.SCRIPT,
        filename='script.md',
        payload='script ' * 40,
        kind='script',
    )
    with pytest.raises(InvalidState):
        instance.complete_stage(bundle.bundle_id, Stage.SCRIPT, artifact)


def test_the_stage_must_be_the_next_one(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    write_and_complete(
        instance,
        bundle.bundle_id,
        Stage.RESEARCH,
        filename='research.md',
        payload='evidence ' * 40,
        kind='research',
    )
    artifact = instance.write_stage_record(
        bundle.bundle_id,
        Stage.STORYBOARD,
        filename='storyboard.json',
        payload='{}',
        kind='storyboard',
    )
    with pytest.raises(InvalidState):
        instance.complete_stage(bundle.bundle_id, Stage.STORYBOARD, artifact)


def test_the_artifact_has_to_belong_to_the_stage(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    artifact = instance.write_stage_record(
        bundle.bundle_id,
        Stage.SCRIPT,
        filename='script.md',
        payload='script ' * 40,
        kind='script',
    )
    with pytest.raises(Refused):
        instance.complete_stage(bundle.bundle_id, Stage.RESEARCH, artifact)


def test_an_artifact_whose_file_disappeared_is_refused(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    artifact = instance.write_stage_record(
        bundle.bundle_id,
        Stage.RESEARCH,
        filename='research.md',
        payload='evidence ' * 40,
        kind='research',
    )
    (tmp_path / 'youtube' / bundle.bundle_id / 'research.md').unlink()
    with pytest.raises(Refused):
        instance.complete_stage(bundle.bundle_id, Stage.RESEARCH, artifact)


def test_an_artifact_whose_file_was_changed_is_refused(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    artifact = instance.write_stage_record(
        bundle.bundle_id,
        Stage.RESEARCH,
        filename='research.md',
        payload='evidence ' * 40,
        kind='research',
    )
    target = tmp_path / 'youtube' / bundle.bundle_id / 'research.md'
    target.write_bytes(b'tampered')
    with pytest.raises(Refused):
        instance.complete_stage(bundle.bundle_id, Stage.RESEARCH, artifact)


def test_the_owner_approval_stage_needs_the_owner_identity(tmp_path):
    instance = studio(tmp_path)
    bundle = ready_bundle_without_approval(instance)
    artifact = instance.write_owner_approval_record(bundle.bundle_id, owner_id='local-owner')
    with pytest.raises(Refused):
        instance.complete_stage(bundle.bundle_id, Stage.OWNER_APPROVAL, artifact)


def test_the_owner_approval_stage_needs_an_approved_decision(tmp_path):
    instance = studio(tmp_path)
    bundle = ready_bundle_without_approval(instance)
    artifact = instance.write_owner_approval_record(bundle.bundle_id, owner_id='local-owner', decision='pending')
    with pytest.raises(Refused):
        instance.complete_stage(bundle.bundle_id, Stage.OWNER_APPROVAL, artifact, owner_id='local-owner')


def test_the_bundle_is_ready_for_review_after_the_last_stage(tmp_path):
    instance = studio(tmp_path)
    bundle = ready_bundle(instance)
    assert bundle.status is BundleStatus.READY_FOR_REVIEW
    assert bundle.current_stage is Stage.OWNER_APPROVAL
    assert all(bundle.is_complete(stage) for stage in STAGE_ORDER)


def test_the_bundle_survives_a_restart(tmp_path):
    db = Database(tmp_path / 'state.sqlite3')
    first = build_youtube_studio(db=db, workspace=tmp_path / 'youtube')
    bundle = first.create_bundle(title='A title')
    write_and_complete(
        first,
        bundle.bundle_id,
        Stage.RESEARCH,
        filename='research.md',
        payload='evidence ' * 40,
        kind='research',
    )
    second = build_youtube_studio(db=db, workspace=tmp_path / 'youtube')
    reloaded = second.get(bundle.bundle_id)
    assert reloaded.is_complete(Stage.RESEARCH)
    assert reloaded.current_stage is Stage.SCRIPT


def test_the_bundles_are_listed(tmp_path):
    instance = studio(tmp_path)
    first = instance.create_bundle(title='One')
    second = instance.create_bundle(title='Two')
    listed = {bundle.bundle_id for bundle in instance.workflow.list_bundles()}
    assert {first.bundle_id, second.bundle_id} <= listed


def test_an_unknown_bundle_is_not_found(tmp_path):
    instance = studio(tmp_path)
    with pytest.raises(NotFound):
        instance.get('ytd_missing')


def test_the_schema_is_applied_idempotently(tmp_path):
    db = Database(tmp_path / 'state.sqlite3')
    assert apply_schema(db.conn) == [1]
    assert apply_schema(db.conn) == []


def test_send_back_resets_the_later_stages(tmp_path):
    instance = studio(tmp_path)
    bundle = ready_bundle(instance)
    updated = instance.workflow.send_back(bundle.bundle_id, Stage.VIDEO, reason='the video is wrong')
    assert updated.status is BundleStatus.SENT_BACK
    assert updated.current_stage is Stage.VIDEO
    assert updated.is_complete(Stage.VOICEOVER)
    assert not updated.is_complete(Stage.VIDEO)
    assert not updated.is_complete(Stage.SEO)
    assert not updated.is_complete(Stage.OWNER_APPROVAL)


def test_send_back_to_a_stage_that_was_not_reached_is_refused(tmp_path):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title')
    with pytest.raises(InvalidState):
        instance.workflow.send_back(bundle.bundle_id, Stage.SEO, reason='too early')


def test_recovery_the_bundle_is_completed_again_after_a_send_back(tmp_path):
    instance = studio(tmp_path)
    bundle = ready_bundle(instance)
    instance.workflow.send_back(bundle.bundle_id, Stage.SCRIPT, reason='the script changed')
    assert not instance.get(bundle.bundle_id).is_complete(Stage.SCRIPT)

    updated = fill_stages(instance, bundle.bundle_id, through=Stage.SCRIPT)
    assert updated.is_complete(Stage.SCRIPT)
    assert not updated.is_complete(Stage.VIDEO)

    filled = fill_stages(instance, bundle.bundle_id)
    assert filled.is_complete(Stage.VIDEO)
    report = instance.verify(bundle.bundle_id)
    assert report.ok is True


def test_the_artifact_history_is_kept_after_a_send_back(tmp_path):
    instance = studio(tmp_path)
    bundle = ready_bundle(instance)
    before = len(instance.workflow.artifacts(bundle.bundle_id))
    instance.workflow.send_back(bundle.bundle_id, Stage.VIDEO, reason='redo')
    after = instance.workflow.artifacts(bundle.bundle_id)
    assert len(after) < before
    rows = instance.workflow.db.query(
        'SELECT active FROM youtube_stage_artifacts WHERE bundle_id = ? AND stage = ?',
        (bundle.bundle_id, str(Stage.VIDEO)),
    )
    assert all(row['active'] == 0 for row in rows)


def ready_bundle_without_approval(instance) -> Bundle:
    """A bundle that is complete up to the quality stage, but not approved."""
    bundle = instance.create_bundle(title='A title')
    fill_stages(instance, bundle.bundle_id)
    instance.verify(bundle.bundle_id)
    return instance.get(bundle.bundle_id)


def test_the_stage_order_is_the_documented_one():
    assert [str(stage) for stage in STAGE_ORDER] == [
        'research',
        'script',
        'storyboard',
        'voiceover',
        'video',
        'editing',
        'thumbnail',
        'seo',
        'quality',
        'owner_approval',
    ]


def test_an_artifact_must_carry_a_checksum():
    with pytest.raises(ValidationError):
        StageArtifact(
            artifact_id='yta_x',
            stage=Stage.RESEARCH,
            kind='research',
            path='/tmp/x',
            checksum='not-a-checksum',
            byte_length=0,
        )
