import sys
from pathlib import Path

import pytest

from jarvis import desktop, native_desktop
from jarvis.app import App
from jarvis.core.errors import ValidationFailed
from jarvis.native_creative import caption_plan, episode_report, media_inventory


def test_caption_review_keeps_the_exact_typed_request_and_fresh_destination():
    payload, review = caption_plan('  Sample title ', 'capcut', '0 | 2 | Sample caption')
    assert payload == {'title': 'Sample title', 'target': 'capcut', 'timeline': '0 | 2 | Sample caption'}
    assert '0.000–2.000 s  Sample caption' in review
    assert 'captions.srt' in review
    assert 'No files are changed until you confirm Export' in review
    assert 'editable-captions.jsx' in caption_plan('Another', 'aftereffects', '1 | 2 | Demo')[1]


def test_invalid_or_unbounded_caption_rows_are_refused_before_any_submit():
    with pytest.raises(ValidationFailed, match='Line 1'):
        caption_plan('Sample', 'capcut', '10 | 5 | Time runs backwards')
    with pytest.raises(ValueError):
        caption_plan('Sample', 'notepad', '0 | 1 | Example')


def test_overview_never_turns_a_fixture_or_install_status_into_live_proof():
    overview = media_inventory(
        {'capabilities': {'video_generation': {'status': 'fixture', 'detail': 'Offline only'}}},
        {'apps': [{'app_id': 'capcut', 'installed': True, 'capability_status': 'not_tested'}]},
    )
    assert 'Video Generation: fixture' in overview and 'Offline only' in overview
    assert 'CapCut: Detected · automation: not_tested' in overview
    result = episode_report({'title': 'Example', 'clip_count': 2, 'missing_clips': ['clip.mp4'],
                             'subtitle_status': 'matching', 'timeline_matches': False, 'verified': False})
    assert 'clip.mp4' in result and 'Verified: No' in result and 'did not edit' in result


@pytest.mark.skipif(sys.platform != 'win32', reason='Native Windows shell requires Windows')
def test_native_client_creative_workbench_only_changes_isolated_bookmarks_and_export(tmp_path, monkeypatch):
    profile = tmp_path / 'state'

    def show(port, token):
        client = native_desktop.NativeClient(port, token)
        assert 'capabilities' in client.call('/api/creative/status')
        assert client.call('/api/workbench/projects')['projects'] == []
        bookmark = {'name': 'Only Test', 'folder': 'C:/Project/DoesNotExist', 'editor': 'capcut'}
        saved = client.call('/api/workbench/projects', bookmark, method='PUT')['projects']
        assert saved == [{**bookmark, 'folder': 'C:\\Project\\DoesNotExist'}]
        assert client.call('/api/workbench/projects?name=Only+Test', {}, method='DELETE')['projects'] == []

        payload, _ = caption_plan('Test title', 'capcut', '0 | 2 | Sample caption')
        written = Path(client.call('/api/workbench/media', payload)['path']).resolve()
        assert written.is_relative_to(profile.resolve())
        assert written.name == 'captions.srt'
        assert '00:00:00,000 --> 00:00:02,000' in written.read_text(encoding='utf-8')
        assert 'Sample caption' in written.read_text(encoding='utf-8')
        client.call('/api/emergency-stop', {})
        with pytest.raises(RuntimeError, match='Resume execution'):
            client.call('/api/workbench/media', payload)

    monkeypatch.setattr('jarvis.native_desktop.show', show)
    with App.open(profile, provider='local-workflows') as app:
        assert desktop.run(app, native=True, port=0) == 0
