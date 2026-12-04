"""The Creative Studio carries a project from a brief to a verified manifest."""

from __future__ import annotations

import pytest
from test_creative_helpers import FixedClock, sample_brief, sample_consistency

from jarvis.core.errors import Refused
from jarvis.creative.models import CorpusEntry, MediaKind
from jarvis.creative.studio import build_creative_studio
from jarvis.creative.thumbnails import ThumbnailSpec


def studio(tmp_path, **kwargs):
    return build_creative_studio(workspace=tmp_path / 'studio', **kwargs)


def prepared_project(tmp_path):
    """A project with a script, a storyboard and its shots."""
    instance = studio(tmp_path, clock=FixedClock())
    project = instance.create_project(sample_brief())
    script = instance.write_script(project.project_id)
    scenes = tuple(
        scene.model_copy(update={'character_ids': ('ana',), 'location_id': 'lab'}) for scene in script.scenes
    )
    script = script.model_copy(update={'scenes': scenes})
    storyboard = instance.write_storyboard(project.project_id, sample_consistency())
    return instance, project, script, storyboard


def test_a_project_is_created_with_its_own_directory(tmp_path):
    instance = studio(tmp_path)
    project = instance.create_project(sample_brief())
    assert project.stage == 'brief'
    assert (tmp_path / 'studio' / project.project_id).is_dir()
    assert instance.project(project.project_id).project_id == project.project_id


def test_an_unknown_project_is_refused(tmp_path):
    instance = studio(tmp_path)
    with pytest.raises(Refused):
        instance.project('crp_missing')


def test_the_script_and_the_storyboard_advance_the_project(tmp_path):
    instance, project, _script, _storyboard = prepared_project(tmp_path)
    assert instance.project(project.project_id).stage == 'storyboard'


def test_every_shot_image_is_written_and_verified(tmp_path):
    instance, project, _script, storyboard = prepared_project(tmp_path)
    artifacts = instance.generate_shot_images(project.project_id, storyboard)
    assert len(artifacts) == len(storyboard.shots)
    for artifact in artifacts:
        assert artifact.kind is MediaKind.IMAGE
        assert artifact.byte_length > 0
        assert artifact.checksum
        assert artifact.path.startswith(str(tmp_path / 'studio'))


def test_the_voiceover_is_written_and_verified(tmp_path):
    instance, project, script, _storyboard = prepared_project(tmp_path)
    artifact = instance.generate_voiceover(project.project_id, script.scenes[0].narration)
    assert artifact.probe.duration_seconds > 0
    assert artifact.path.startswith(str(tmp_path / 'studio'))


def test_the_subtitles_are_written_from_the_script(tmp_path):
    instance, project, script, _storyboard = prepared_project(tmp_path)
    artifact = instance.write_subtitles(project.project_id, script, fmt='srt')
    assert artifact.kind is MediaKind.SUBTITLE
    assert artifact.path.endswith('.srt')


def test_the_thumbnail_is_written(tmp_path):
    instance, project, _script, _storyboard = prepared_project(tmp_path)
    artifact = instance.create_thumbnail(project.project_id, ThumbnailSpec(title='A title', width=320, height=180))
    assert artifact.kind is MediaKind.THUMBNAIL


def test_the_manifest_lists_every_artifact_with_its_checksum(tmp_path):
    instance, project, script, storyboard = prepared_project(tmp_path)
    instance.generate_shot_images(project.project_id, storyboard)
    instance.generate_voiceover(project.project_id, script.scenes[0].narration)
    manifest = instance.manifest(project.project_id)
    payload = manifest.path
    assert payload.endswith('manifest.json')
    import json
    from pathlib import Path

    data = json.loads(Path(manifest.path).read_text(encoding='utf-8'))
    assert data['project_id'] == project.project_id
    assert len(data['artifacts']) == len(storyboard.shots) + 1
    assert all(entry['checksum'] for entry in data['artifacts'])


def test_an_unknown_provider_is_refused(tmp_path):
    instance, project, _script, _storyboard = prepared_project(tmp_path)
    with pytest.raises(Refused):
        instance.provider('no-such-provider')


def test_music_is_refused_by_default(tmp_path):
    instance, project, _script, _storyboard = prepared_project(tmp_path)
    with pytest.raises(Refused):
        instance.generate_music(project.project_id, 'calm')


def test_a_video_is_written_by_the_fixture(tmp_path):
    instance, project, _script, _storyboard = prepared_project(tmp_path)
    artifact = instance.generate_video(project.project_id, 'a workshop at dawn', duration_seconds=2.0)
    assert artifact.kind is MediaKind.VIDEO
    assert artifact.probe.real_media is False


def test_a_copy_blocks_the_progression(tmp_path):
    instance, project, script, _storyboard = prepared_project(tmp_path)
    corpus = (CorpusEntry(corpus_id='c-1', text=script.scenes[0].narration, source='Another Video'),)
    with pytest.raises(Refused):
        instance.check_originality(project.project_id, script.scenes[0].narration, corpus)
    recorded = instance.project(project.project_id).copyright
    assert recorded is not None
    assert recorded.ok is False
    assert recorded.provenance


def test_recovery_an_original_script_passes_after_a_copy_was_refused(tmp_path):
    instance, project, script, _storyboard = prepared_project(tmp_path)
    corpus = (CorpusEntry(corpus_id='c-1', text=script.scenes[0].narration, source='Another Video'),)
    with pytest.raises(Refused):
        instance.check_originality(project.project_id, script.scenes[0].narration, corpus)
    report = instance.check_originality(project.project_id, 'a completely different text about clocks', corpus)
    assert report.ok is True


def test_the_capability_report_is_honest(tmp_path):
    instance = studio(tmp_path)
    report = instance.capability_report()
    assert report['package'] == 'creative'
    assert report['requirement'] == 'CRE-01'
    capabilities = report['capabilities']
    assert capabilities['prompt_engine']['status'] == 'ready'
    assert capabilities['music']['status'] == 'disabled'
    assert capabilities['sound_effects']['status'] == 'disabled'
    assert capabilities['subtitles']['status'] == 'ready'
    assert capabilities['thumbnails']['status'] == 'ready'
    assert capabilities['verification']['status'] == 'ready'
    assert capabilities['copyright_check']['status'] == 'ready'
    assert capabilities['ffmpeg_editing']['installs_anything'] is False
    remote = [state for state in capabilities['image_generation']['providers'] if state['provider_id'] == 'remote-image']
    assert remote and remote[0]['status'] == 'not_authorised'


def test_the_clock_is_injected(tmp_path):
    clock = FixedClock(1_000.0)
    instance = build_creative_studio(workspace=tmp_path / 'studio', clock=clock)
    project = instance.create_project(sample_brief())
    assert project.created_at == 1_000.0
    clock.advance(60.0)
    artifact = instance.generate_voiceover(project.project_id, 'one two three')
    assert artifact.created_at == 1_060.0
