"""The official YouTube transport uploads privately over a resumable session, and reads analytics."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from jarvis.core.errors import Refused, ToolFailed, ValidationFailed
from jarvis.youtube.models import PUBLISH_SCOPE, VISIBILITY_PRIVATE, ApprovalRecord
from jarvis.youtube.transports import YouTubeDataApiTransport

#: The address the fake provider hands back for a resumable session.
SESSION_URL = 'https://upload.example/session/1'

#: The bundle an upload belongs to.
BUNDLE_ID = 'bundle_1'


class FakeResponse:
    """A response the transport can read, without a socket."""

    def __init__(self, status_code: int = 200, *, headers=None, body=None) -> None:
        self.status_code = status_code
        self.headers = dict(headers or {})
        self.content = b''
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError('this response carries no JSON')
        return self._body


class FakeClient:
    """An HTTP client that answers from a script and records every request."""

    def __init__(self, *, session_response=None, chunk_responses=None, analytics_response=None) -> None:
        self.session_response = session_response or FakeResponse(200, headers={'location': SESSION_URL})
        self.chunk_responses = list(chunk_responses or [])
        self.analytics_response = analytics_response or FakeResponse(200, body={'rows': []})
        self.requests: list[dict] = []

    def post(self, url, *, params=None, headers=None, json=None):
        self.requests.append({'method': 'POST', 'url': url, 'params': params, 'headers': headers, 'json': json})
        return self.session_response

    def put(self, url, *, headers=None, content=None):
        self.requests.append({'method': 'PUT', 'url': url, 'headers': headers, 'content': content})
        if self.chunk_responses:
            return self.chunk_responses.pop(0)
        return FakeResponse(200, body={'id': 'vid_123', 'status': {'privacyStatus': VISIBILITY_PRIVATE}})

    def get(self, url, *, params=None, headers=None):
        self.requests.append({'method': 'GET', 'url': url, 'params': params, 'headers': headers})
        return self.analytics_response


def video_file(tmp_path: Path, size: int = 40) -> Path:
    """A file that stands in for an encoded video."""
    source = tmp_path / 'master.mp4'
    source.write_bytes(bytes([0, 0, 0, 24]) + b'ftypmp42' + bytes(max(0, size - 12)))
    return source


def approval(*, bundle_id: str = BUNDLE_ID, scope: str = PUBLISH_SCOPE, consumed_at: float | None = 1.0) -> ApprovalRecord:
    """The owner approval an upload has to carry."""
    return ApprovalRecord(
        approval_id='apr_1',
        bundle_id=bundle_id,
        scope=scope,
        token_fingerprint='0' * 64,
        owner_id='local-owner',
        issued_at=0.0,
        expires_at=900.0,
        consumed_at=consumed_at,
        decision='approved',
    )


def metadata(**extra) -> dict:
    """The metadata of an authorised upload."""
    return {'title': 'A title', 'bundle_id': BUNDLE_ID, 'approval': approval(), **extra}


def transport(client: FakeClient, **kwargs) -> YouTubeDataApiTransport:
    """An authorised transport that talks to a fake client."""
    options = {
        'credential': 'a-credential-for-the-test',
        'authorised': True,
        'client_factory': lambda: client,
    }
    options.update(kwargs)
    return YouTubeDataApiTransport(**options)


def test_the_transport_is_not_authorised_by_default(monkeypatch):
    monkeypatch.delenv('YOUTUBE_API_TOKEN', raising=False)
    unauthorised = YouTubeDataApiTransport()
    status = unauthorised.capability_status()
    assert status.status == 'not_authorised'
    assert status.available is False
    assert status.transport == 'none'
    assert status.visibility == VISIBILITY_PRIVATE
    assert status.analytics_mode == 'read_only'


def test_an_upload_without_a_credential_is_refused(tmp_path, monkeypatch):
    monkeypatch.delenv('YOUTUBE_API_TOKEN', raising=False)
    client = FakeClient()
    unauthorised = YouTubeDataApiTransport(authorised=True, client_factory=lambda: client)
    with pytest.raises(Refused, match='not_authorised'):
        unauthorised.upload_private(path=video_file(tmp_path), metadata=metadata())
    assert client.requests == []


def test_an_upload_without_the_authorisation_flag_is_refused(tmp_path, monkeypatch):
    monkeypatch.delenv('YOUTUBE_API_TOKEN', raising=False)
    client = FakeClient()
    unauthorised = YouTubeDataApiTransport(credential='a-credential-for-the-test', client_factory=lambda: client)
    with pytest.raises(Refused, match='not_authorised'):
        unauthorised.upload_private(path=video_file(tmp_path), metadata=metadata())
    assert client.requests == []


def test_the_credential_may_come_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv('YOUTUBE_API_TOKEN', 'a-token-for-the-test')
    client = FakeClient()
    from_env = YouTubeDataApiTransport(authorised=True, client_factory=lambda: client)
    assert from_env.capability_status().status == 'ready'
    result = from_env.upload_private(path=video_file(tmp_path), metadata=metadata())
    assert result.video_id == 'vid_123'


def test_a_private_resumable_upload(tmp_path):
    client = FakeClient()
    result = transport(client).upload_private(
        path=video_file(tmp_path),
        metadata=metadata(description='A description'),
    )
    assert result.video_id == 'vid_123'
    assert result.visibility == VISIBILITY_PRIVATE

    session = client.requests[0]
    assert session['method'] == 'POST'
    assert session['params'] == {'uploadType': 'resumable', 'part': 'snippet,status'}
    assert session['json']['status']['privacyStatus'] == VISIBILITY_PRIVATE
    assert session['json']['snippet']['title'] == 'A title'
    assert session['headers']['X-Upload-Content-Length'] == '40'

    chunk = client.requests[1]
    assert chunk['method'] == 'PUT'
    assert chunk['url'] == SESSION_URL
    assert chunk['headers']['Content-Range'] == 'bytes 0-39/40'


def test_the_upload_is_sent_in_chunks(tmp_path):
    client = FakeClient(
        chunk_responses=[
            FakeResponse(308),
            FakeResponse(308),
            FakeResponse(200, body={'id': 'vid_123'}),
        ]
    )
    result = transport(client, chunk_size=16).upload_private(
        path=video_file(tmp_path, size=40),
        metadata=metadata(),
    )
    assert result.video_id == 'vid_123'
    ranges = [request['headers']['Content-Range'] for request in client.requests if request['method'] == 'PUT']
    assert ranges == ['bytes 0-15/40', 'bytes 16-31/40', 'bytes 32-39/40']


def test_an_upload_without_an_owner_approval_is_refused(tmp_path):
    client = FakeClient()
    with pytest.raises(Refused, match='owner approval'):
        transport(client).upload_private(
            path=video_file(tmp_path),
            metadata={'title': 'A title', 'bundle_id': BUNDLE_ID},
        )
    assert client.requests == []


def test_an_approval_that_was_not_consumed_is_refused(tmp_path):
    client = FakeClient()
    with pytest.raises(Refused, match='not consumed'):
        transport(client).upload_private(
            path=video_file(tmp_path),
            metadata=metadata(approval=approval(consumed_at=None)),
        )
    assert client.requests == []


def test_an_approval_for_another_bundle_is_refused(tmp_path):
    client = FakeClient()
    with pytest.raises(Refused, match='different bundle'):
        transport(client).upload_private(
            path=video_file(tmp_path),
            metadata=metadata(approval=approval(bundle_id='bundle_2')),
        )
    assert client.requests == []


def test_an_approval_with_another_scope_is_refused(tmp_path):
    client = FakeClient()
    with pytest.raises(Refused, match='scope'):
        transport(client).upload_private(
            path=video_file(tmp_path),
            metadata=metadata(approval=approval(scope='something_else')),
        )
    assert client.requests == []


def test_another_visibility_is_refused(tmp_path):
    client = FakeClient()
    with pytest.raises(Refused):
        transport(client).upload_private(
            path=video_file(tmp_path),
            metadata=metadata(visibility='public'),
        )
    assert client.requests == []


def test_the_visibility_of_the_body_is_always_the_private_one(tmp_path):
    client = FakeClient()
    transport(client).upload_private(path=video_file(tmp_path), metadata=metadata())
    body = client.requests[0]['json']
    assert body['status']['privacyStatus'] == VISIBILITY_PRIVATE
    assert 'visibility' not in body['snippet']


def test_the_owner_approval_never_reaches_the_provider(tmp_path):
    client = FakeClient()
    transport(client).upload_private(path=video_file(tmp_path), metadata=metadata())
    body = client.requests[0]['json']
    assert 'approval' not in body
    assert 'approval' not in body['snippet']


def test_an_upload_without_a_title_is_refused(tmp_path):
    client = FakeClient()
    with pytest.raises(ValidationFailed):
        transport(client).upload_private(
            path=video_file(tmp_path),
            metadata={'bundle_id': BUNDLE_ID, 'approval': approval()},
        )
    assert client.requests == []


def test_a_missing_file_is_refused(tmp_path):
    client = FakeClient()
    with pytest.raises(Refused):
        transport(client).upload_private(path=tmp_path / 'missing.mp4', metadata=metadata())
    assert client.requests == []


def test_an_empty_file_is_refused(tmp_path):
    client = FakeClient()
    empty = tmp_path / 'empty.mp4'
    empty.write_bytes(b'')
    with pytest.raises(Refused):
        transport(client).upload_private(path=empty, metadata=metadata())
    assert client.requests == []


def test_a_refused_session_is_reported(tmp_path):
    client = FakeClient(session_response=FakeResponse(403, body={'error': 'forbidden'}))
    with pytest.raises(ToolFailed):
        transport(client).upload_private(path=video_file(tmp_path), metadata=metadata())


def test_a_session_without_an_address_is_refused(tmp_path):
    client = FakeClient(session_response=FakeResponse(200))
    with pytest.raises(ToolFailed):
        transport(client).upload_private(path=video_file(tmp_path), metadata=metadata())


def test_a_failed_chunk_is_reported(tmp_path):
    client = FakeClient(chunk_responses=[FakeResponse(500, body={'error': 'nope'})])
    with pytest.raises(ToolFailed):
        transport(client).upload_private(path=video_file(tmp_path), metadata=metadata())


def test_a_response_without_a_video_id_is_refused(tmp_path):
    client = FakeClient(chunk_responses=[FakeResponse(200, body={})])
    with pytest.raises(ToolFailed):
        transport(client).upload_private(path=video_file(tmp_path), metadata=metadata())


def test_the_analytics_read_is_read_only():
    client = FakeClient(analytics_response=FakeResponse(200, body={'rows': [{'video': 'vid_123'}]}))
    report = transport(client, today=lambda: datetime(2026, 1, 31, tzinfo=UTC)).read_analytics(video_id='vid_123')
    assert report == {'rows': [{'video': 'vid_123'}]}
    request = client.requests[-1]
    assert request['method'] == 'GET'
    assert request['params']['filters'] == 'video==vid_123'
    assert request['params']['ids'] == 'channel==MINE'
    assert request['params']['startDate'] == '2026-01-03'
    assert request['params']['endDate'] == '2026-01-31'
    assert request['params']['metrics'] == 'views,estimatedMinutesWatched'


def test_an_invalid_video_id_is_refused():
    client = FakeClient()
    with pytest.raises(ValidationFailed):
        transport(client).read_analytics(video_id='vid 123; drop table')
    assert client.requests == []


def test_a_failed_analytics_read_is_reported():
    client = FakeClient(analytics_response=FakeResponse(403, body={'error': 'forbidden'}))
    with pytest.raises(ToolFailed):
        transport(client).read_analytics(video_id='vid_123')


def test_the_transport_has_no_other_write_path():
    writable = {
        name
        for name in dir(YouTubeDataApiTransport)
        if not name.startswith('_') and callable(getattr(YouTubeDataApiTransport, name))
    }
    assert writable == {
        'capability_status',
        'read_analytics',
        'upload_private',
    }


def test_a_repr_never_leaks_the_credential():
    secret = 'a-very-secret-credential'
    provider = YouTubeDataApiTransport(credential=secret, authorised=True)
    assert secret not in repr(provider)
