import hashlib
import json

import pytest

from jarvis.core.errors import Refused
from jarvis.studio_episode import StudioRecipe, prepare_studio_episode


def recipe_for(tmp_path):
    media, downloads, capcut = (tmp_path / name for name in ('media', 'downloads', 'capcut'))
    for directory in (media, downloads, capcut):
        directory.mkdir()
    content = b'fixture Flow clip'
    (downloads / 'flow.mp4').write_bytes(content)
    recipe = StudioRecipe(
        title='Episode', media_directory=media, browser_download_directory=downloads,
        capcut_directory=capcut, capcut_draft_id='test-draft', subtitle_filename='captions.srt',
        clips=[{'filename': 'Scene 01.mp4', 'browser_filename': 'flow.mp4',
                'sha256': hashlib.sha256(content).hexdigest(), 'duration_us': 8000000}],
        captions=[{'start_us': 0, 'duration_us': 8000000, 'text': 'தமிழ் வசனம்'}],
    )
    (capcut / 'draft_meta_info.json').write_text('{"draft_id":"test-draft"}', encoding='utf-8')
    segment = {'target_timerange': {'start': 0, 'duration': 8000000}}
    (capcut / 'draft_content.json').write_text(json.dumps({
        'duration': 8000000,
        'materials': {
            'videos': [{'id': 'video', 'path': str(media / 'Scene 01.mp4')}],
            'texts': [{'id': 'text', 'content': json.dumps({'text': 'தமிழ் வசனம்'})}],
        },
        'tracks': [
            {'type': 'video', 'segments': [{**segment, 'material_id': 'video'}]},
            {'type': 'text', 'segments': [{**segment, 'material_id': 'text'}]},
        ],
    }), encoding='utf-8')
    return recipe


def test_resume_restores_verified_download_and_checks_existing_draft_without_repeat(tmp_path):
    recipe = recipe_for(tmp_path)
    draft = recipe.capcut_directory / 'draft_content.json'
    original = draft.read_bytes()
    first = prepare_studio_episode(recipe, lambda: None)
    second = prepare_studio_episode(recipe, lambda: None)
    assert first['status'] == second['status'] == 'draft_verified'
    assert first['restored_clips'] == ['Scene 01.mp4']
    assert second['restored_clips'] == []
    assert 'தமிழ் வசனம்' in (recipe.media_directory / 'captions.srt').read_text(encoding='utf-8')
    assert draft.read_bytes() == original


def test_missing_download_and_changed_draft_are_reported_separately(tmp_path):
    recipe = recipe_for(tmp_path)
    downloaded = recipe.browser_download_directory / 'flow.mp4'
    content = downloaded.read_bytes()
    downloaded.unlink()
    assert prepare_studio_episode(recipe, lambda: None)['status'] == 'flow_download_required'
    downloaded.write_bytes(content)
    (recipe.capcut_directory / 'draft_meta_info.json').write_text('{"draft_id":"another-draft"}', encoding='utf-8')
    assert prepare_studio_episode(recipe, lambda: None)['status'] == 'capcut_edit_required'


def test_changed_download_is_not_copied(tmp_path):
    recipe = recipe_for(tmp_path)
    (recipe.browser_download_directory / 'flow.mp4').write_bytes(b'different asset')
    with pytest.raises(Refused, match='changed'):
        prepare_studio_episode(recipe, lambda: None)
    assert not list(recipe.media_directory.iterdir())
