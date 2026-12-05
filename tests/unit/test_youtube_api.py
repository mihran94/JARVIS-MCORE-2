"""The YouTube API stays disabled until it is authorised, and it is private only."""

from __future__ import annotations

import pytest
from test_youtube_helpers import RecordingTransport

from jarvis.core.errors import Refused
from jarvis.storage.db import Database
from jarvis.youtube.models import VISIBILITY_PRIVATE
from jarvis.youtube.studio import build_youtube_studio
from jarvis.youtube.youtube_api import DisabledTransport, YouTubeApiClient


def test_the_integration_is_not_authorised_by_default():
    client = YouTubeApiClient()
    status = client.capability_status()
    assert status.status == 'not_authorised'
    assert status.available is False
    assert status.visibility == VISIBILITY_PRIVATE


def test_an_authorised_but_unwired_client_is_disabled():
    client = YouTubeApiClient(authorised=True)
    status = client.capability_status()
    assert status.status == 'disabled'
    assert status.available is False
    assert 'never contacts YouTube' in status.detail


def test_a_wired_client_without_a_credential_is_not_ready(monkeypatch):
    monkeypatch.delenv('YOUTUBE_API_TOKEN', raising=False)
    client = YouTubeApiClient(authorised=True, transport=RecordingTransport())
    status = client.capability_status()
    assert status.status == 'no_credential'
    assert status.available is False


def test_an_authorised_wired_client_with_a_credential_is_ready(monkeypatch):
    monkeypatch.setenv('YOUTUBE_API_TOKEN', 'a-token-for-the-test')
    client = YouTubeApiClient(authorised=True, transport=RecordingTransport())
    status = client.capability_status()
    assert status.status == 'ready'
    assert status.available is True
    assert status.analytics_mode == 'read_only'


def test_an_upload_without_authorisation_is_refused(tmp_path):
    client = YouTubeApiClient()
    with pytest.raises(Refused):
        client.upload_private(path=tmp_path / 'video.mp4', metadata={'title': 'A title'})


def test_an_upload_without_a_transport_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv('YOUTUBE_API_TOKEN', 'a-token-for-the-test')
    client = YouTubeApiClient(authorised=True)
    with pytest.raises(Refused):
        client.upload_private(path=tmp_path / 'video.mp4', metadata={'title': 'A title'})


def test_the_disabled_transport_refuses_everything(tmp_path):
    transport = DisabledTransport()
    with pytest.raises(Refused):
        transport.upload_private(path=tmp_path / 'video.mp4', metadata={})
    with pytest.raises(Refused):
        transport.read_analytics(video_id='vid_1')


def test_the_analytics_read_is_refused_without_authorisation():
    client = YouTubeApiClient()
    with pytest.raises(Refused):
        client.read_analytics(video_id='vid_1')


def test_the_analytics_read_works_when_it_is_authorised(monkeypatch):
    monkeypatch.setenv('YOUTUBE_API_TOKEN', 'a-token-for-the-test')
    transport = RecordingTransport()
    client = YouTubeApiClient(authorised=True, transport=transport)
    result = client.read_analytics(video_id='vid_1')
    assert result['video_id'] == 'vid_1'
    assert transport.analytics_calls == ['vid_1']


def test_the_upload_is_private(monkeypatch, tmp_path):
    monkeypatch.setenv('YOUTUBE_API_TOKEN', 'a-token-for-the-test')
    transport = RecordingTransport()
    client = YouTubeApiClient(authorised=True, transport=transport)
    client.upload_private(path=tmp_path / 'video.mp4', metadata={'title': 'A title'})
    assert transport.uploads[0][1]['visibility'] == VISIBILITY_PRIVATE


def test_another_visibility_is_refused(monkeypatch, tmp_path):
    monkeypatch.setenv('YOUTUBE_API_TOKEN', 'a-token-for-the-test')
    transport = RecordingTransport()
    client = YouTubeApiClient(authorised=True, transport=transport)
    with pytest.raises(Refused):
        client.upload_private(path=tmp_path / 'video.mp4', metadata={'title': 'A title', 'visibility': 'unlisted'})
    assert transport.uploads == []


def test_the_studio_capability_report_is_honest(tmp_path):
    db = Database(tmp_path / 'state.sqlite3')
    instance = build_youtube_studio(db=db, workspace=tmp_path / 'youtube')
    report = instance.capability_report()
    assert report['package'] == 'youtube'
    assert report['requirement'] == 'YT-01'
    capabilities = report['capabilities']
    assert capabilities['workflow']['status'] == 'ready'
    assert capabilities['workflow']['stages'] == [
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
    assert capabilities['upload']['status'] == 'not_authorised'
    assert capabilities['upload']['visibility_options'] == [VISIBILITY_PRIVATE]
    assert capabilities['analytics']['mode'] == 'read_only'
    assert capabilities['publishing']['automatic'] is False
    assert capabilities['owner_approval']['required_for_publication'] is True
