import hashlib
import json
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.studio_episode import StudioRecipe, check_studio_episode, prepare_studio_episode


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



def test_read_only_api_reports_missing_assets_without_restoring_or_creating(tmp_path, app, api_factory):
    recipe = recipe_for(tmp_path)
    (Path(app.root) / 'studio-episode.json').write_text(recipe.model_dump_json(), encoding='utf-8')
    path = '/api/workbench/episode/check'
    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.get(path).status_code == 401

    client, csrf = api_factory()
    def fixture_files():
        directories = (recipe.media_directory, recipe.browser_download_directory, recipe.capcut_directory)
        return {p: p.read_bytes() for directory in directories for p in directory.iterdir()}

    original = fixture_files()
    response = client.get(path)
    assert response.status_code == 200
    assert response.json() == {
        'title': 'Episode',
        'clip_count': 0,
        'missing_clips': ['Scene 01.mp4'],
        'subtitle_status': 'missing',
        'timeline_matches': True,
        'verified': False,
    }
    assert fixture_files() == original

    response = client.post('/api/workbench/episode/prepare', headers={'X-Jarvis-CSRF': csrf})
    assert response.status_code == 200
    assert response.json()['restored_clips'] == ['Scene 01.mp4']
    assert client.get(path).json()['verified'] is True


def test_check_distinguishes_an_existing_mismatched_subtitle(tmp_path):
    recipe = recipe_for(tmp_path)
    prepare_studio_episode(recipe, lambda: None)
    subtitle = recipe.media_directory / 'captions.srt'
    subtitle.write_text('different subtitle', encoding='utf-8')
    result = check_studio_episode(recipe)
    assert result['subtitle_status'] == 'mismatch'
    assert result['verified'] is False
    assert subtitle.read_text(encoding='utf-8') == 'different subtitle'
