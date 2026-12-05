"""Quality verification can fail a bundle and send it back."""

from __future__ import annotations

from test_youtube_helpers import fill_stages

from jarvis.storage.db import Database
from jarvis.youtube.models import BundleStatus, Stage
from jarvis.youtube.quality import QualityVerifier
from jarvis.youtube.studio import build_youtube_studio


def studio(tmp_path, **kwargs):
    db = Database(tmp_path / 'state.sqlite3')
    return build_youtube_studio(db=db, workspace=tmp_path / 'youtube', **kwargs)


def bundle_filled(tmp_path, **kwargs):
    instance = studio(tmp_path)
    bundle = instance.create_bundle(title='A title', brief='a brief')
    fill_stages(instance, bundle.bundle_id, **kwargs)
    return instance, bundle


def test_a_complete_bundle_verifies(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    report = instance.verify(bundle.bundle_id)
    assert report.ok is True
    assert report.checks
    assert all(check.ok for check in report.checks)
    assert report.failing_stage is None


def test_the_report_names_the_bundle_and_the_time(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    report = instance.verify(bundle.bundle_id)
    assert report.bundle_id == bundle.bundle_id
    assert report.checked_at > 0


def test_the_quality_stage_is_completed_with_the_report(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    instance.verify(bundle.bundle_id)
    state = instance.get(bundle.bundle_id).stage(Stage.QUALITY)
    assert state.status == 'complete'
    assert state.artifact is not None
    assert state.artifact.kind == 'quality'
    assert instance.get(bundle.bundle_id).current_stage is Stage.OWNER_APPROVAL


def test_a_missing_subtitle_fails_the_bundle(tmp_path):
    instance, bundle = bundle_filled(tmp_path, with_subtitles=False)
    report = instance.verify(bundle.bundle_id)
    assert report.ok is False
    assert report.failing_stage is Stage.EDITING
    assert 'subtitles_present' in {check.name for check in report.checks if not check.ok}


def test_a_failing_bundle_is_sent_back(tmp_path):
    instance, bundle = bundle_filled(tmp_path, with_subtitles=False)
    instance.verify(bundle.bundle_id)
    updated = instance.get(bundle.bundle_id)
    assert updated.status is BundleStatus.SENT_BACK
    assert updated.current_stage is Stage.EDITING
    assert not updated.is_complete(Stage.SEO)


def test_a_missing_thumbnail_fails_the_bundle(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    instance.workflow.send_back(bundle.bundle_id, Stage.THUMBNAIL, reason='the thumbnail changed')
    report = instance.quality.verify(bundle.bundle_id)
    assert report.ok is False
    assert report.failing_stage is Stage.THUMBNAIL


def test_a_video_with_no_duration_fails_the_bundle(tmp_path):
    db = Database(tmp_path / 'state.sqlite3')
    instance = build_youtube_studio(db=db, workspace=tmp_path / 'youtube')
    bundle = instance.create_bundle(title='A title')
    fill_stages(instance, bundle.bundle_id, video_duration=None)
    report = instance.quality.verify(bundle.bundle_id)
    assert report.ok is False
    assert report.failing_stage is Stage.VIDEO
    assert 'video_duration' in {check.name for check in report.checks if not check.ok}


def test_a_short_script_fails_the_bundle(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    target = instance.bundle_dir(bundle.bundle_id) / 'script.md'
    target.write_bytes(b'too short')
    with instance.workflow.db.tx() as cur:
        cur.execute(
            'UPDATE youtube_stage_artifacts SET byte_length = ?, checksum = ? WHERE artifact_id = ?',
            (10, '0' * 64, instance.get(bundle.bundle_id).stage(Stage.SCRIPT).artifact.artifact_id),
        )
    report = instance.quality.verify(bundle.bundle_id)
    assert report.ok is False
    assert report.failing_stage is Stage.SCRIPT


def test_a_tampered_artifact_fails_the_integrity_check(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    target = instance.bundle_dir(bundle.bundle_id) / 'research.md'
    target.write_bytes(b'tampered')
    report = instance.quality.verify(bundle.bundle_id)
    assert report.ok is False
    assert 'artifact_integrity' in {check.name for check in report.checks if not check.ok}


def test_the_metadata_must_be_valid(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    target = instance.bundle_dir(bundle.bundle_id) / 'seo.json'
    target.write_text('{"title": ""}', encoding='utf-8')
    report = instance.quality.verify(bundle.bundle_id)
    assert report.ok is False
    assert 'seo_metadata' in {check.name for check in report.checks if not check.ok}


def test_a_stage_that_is_not_complete_fails_the_bundle(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    instance.workflow.send_back(bundle.bundle_id, Stage.SCRIPT, reason='redo')
    report = instance.quality.verify(bundle.bundle_id)
    assert report.ok is False
    assert report.failing_stage is Stage.SCRIPT


def test_recovery_the_bundle_verifies_once_the_problem_is_fixed(tmp_path):
    instance, bundle = bundle_filled(tmp_path, with_subtitles=False)
    assert instance.verify(bundle.bundle_id).ok is False
    fill_stages(instance, bundle.bundle_id)
    report = instance.verify(bundle.bundle_id)
    assert report.ok is True


def test_the_verifier_can_be_used_on_its_own(tmp_path):
    instance, bundle = bundle_filled(tmp_path)
    verifier = QualityVerifier(workflow=instance.workflow)
    report = verifier.verify(bundle.bundle_id)
    assert report.ok is True


def test_the_corpus_is_used_when_one_is_supplied(tmp_path):
    db = Database(tmp_path / 'state.sqlite3')
    from jarvis.creative.models import CorpusEntry

    corpus = (CorpusEntry(corpus_id='c-1', text='narration. ' * 60, source='Another Video'),)
    instance = build_youtube_studio(db=db, workspace=tmp_path / 'youtube', corpus=corpus)
    bundle = instance.create_bundle(title='A title')
    fill_stages(instance, bundle.bundle_id)
    report = instance.verify(bundle.bundle_id)
    assert report.ok is False
    assert report.failing_stage is Stage.SCRIPT
    assert 'originality' in {check.name for check in report.checks if not check.ok}
