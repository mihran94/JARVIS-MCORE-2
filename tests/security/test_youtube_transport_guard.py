"""Publication needs the owner approval token, and the transport is unreachable by default.

These tests are the security argument for the official API transport: with the
default wiring no socket is opened, no code path publishes without the single-use
owner approval token, and the transport cannot express any visibility other than
the private one.
"""

from __future__ import annotations

import socket
from pathlib import Path

import httpx
import pytest

from jarvis.core.errors import Refused
from jarvis.storage.db import Database
from jarvis.youtube.models import (
    PUBLISH_SCOPE,
    VISIBILITY_PRIVATE,
    ApprovalRecord,
    BundleStatus,
    SeoMetadata,
    Stage,
)
from jarvis.youtube.studio import build_youtube_studio
from jarvis.youtube.transports import YouTubeDataApiTransport

#: A credential that must never show up in a report or in a repr.
SECRET = 'a-very-secret-credential'


class FakeResponse:
    """A response the transport can read, without a socket."""

    def __init__(self, status_code: int = 200, *, headers=None, body=None) -> None:
        self.status_code = status_code
        self.headers = dict(headers or {})
        self.content = b''
        self._body = body

    def json(self):
        return self._body


class FakeClient:
    """An HTTP client that answers from a script and records every request."""

    def __init__(self) -> None:
        self.requests: list[dict] = []

    def post(self, url, *, params=None, headers=None, json=None):
        self.requests.append({'method': 'POST', 'url': url, 'params': params, 'headers': headers, 'json': json})
        return FakeResponse(200, headers={'location': 'https://upload.example/session/1'})

    def put(self, url, *, headers=None, content=None):
        self.requests.append({'method': 'PUT', 'url': url, 'headers': headers})
        return FakeResponse(200, body={'id': 'vid_123'})

    def get(self, url, *, params=None, headers=None):
        self.requests.append({'method': 'GET', 'url': url, 'params': params, 'headers': headers})
        return FakeResponse(200, body={'rows': []})


class MovableClock:
    """A clock the test can move."""

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value


def studio(tmp_path, *, transport=None, authorised: bool = True):
    db = Database(tmp_path / 'state.sqlite3')
    return build_youtube_studio(
        db=db,
        workspace=tmp_path / 'youtube',
        clock=MovableClock(),
        authorised=authorised,
        transport=transport,
    )


def fill(instance, bundle_id, *, owner_id: str = 'local-owner'):
    """Complete every stage of a bundle with real records."""
    records = (
        (Stage.RESEARCH, 'research.md', '# research\n\n' + 'evidence. ' * 40, 'research', None),
        (Stage.SCRIPT, 'script.md', '# script\n\n' + 'narration. ' * 60, 'script', None),
        (Stage.STORYBOARD, 'storyboard.json', '{"shots": 12}', 'storyboard', None),
        (Stage.VOICEOVER, 'voiceover.wav', 'v' * 2048, 'voiceover', {'duration_seconds': 42.0}),
        (Stage.VIDEO, 'clip.jvid', 'x' * 4096, 'video', {'duration_seconds': 42.0}),
        (Stage.EDITING, 'master.mp4', 'y' * 8192, 'edit', {'duration_seconds': 41.5}),
        (Stage.THUMBNAIL, 'thumbnail.png', 'z' * 4096, 'thumbnail', {'width': 1280}),
    )
    for stage, filename, payload, kind, provenance in records:
        artifact = instance.write_stage_record(
            bundle_id,
            stage,
            filename=filename,
            payload=payload,
            kind=kind,
            provenance=provenance or {},
        )
        instance.complete_stage(bundle_id, stage, artifact)
        if stage is Stage.EDITING:
            subtitles = instance.write_stage_record(
                bundle_id,
                Stage.EDITING,
                filename='subtitles.srt',
                payload='1\n00:00:00,000 --> 00:00:02,000\nfirst line\n',
                kind='subtitles',
            )
            instance.attach_artifact(bundle_id, subtitles)
    seo = instance.write_seo_record(
        bundle_id,
        SeoMetadata(title='Measuring developer time', description='A practical guide.'),
    )
    instance.complete_stage(bundle_id, Stage.SEO, seo)
    instance.verify(bundle_id)
    approval = instance.write_owner_approval_record(bundle_id, owner_id=owner_id)
    instance.complete_stage(bundle_id, Stage.OWNER_APPROVAL, approval, owner_id=owner_id)
    return instance.get(bundle_id)


def approval(*, bundle_id: str = 'bundle_1', consumed_at: float | None = 1.0) -> ApprovalRecord:
    """The owner approval an upload has to carry."""
    return ApprovalRecord(
        approval_id='apr_1',
        bundle_id=bundle_id,
        scope=PUBLISH_SCOPE,
        token_fingerprint='0' * 64,
        owner_id='local-owner',
        issued_at=0.0,
        expires_at=900.0,
        consumed_at=consumed_at,
        decision='approved',
    )


def metadata(**extra) -> dict:
    """The metadata of an authorised upload."""
    return {'title': 'A title', 'bundle_id': 'bundle_1', 'approval': approval(), **extra}


def no_socket(monkeypatch):
    """Make every attempt to open a socket fail loudly."""

    def explode(*args, **kwargs):
        raise AssertionError('a socket was opened')

    monkeypatch.setattr(socket, 'socket', explode)
    monkeypatch.setattr(socket, 'create_connection', explode)
    monkeypatch.setattr(httpx.Client, 'send', explode)


@pytest.fixture(autouse=True)
def credential(monkeypatch):
    """The deployment has a credential; the tests still never leave the machine."""
    monkeypatch.setenv('YOUTUBE_API_TOKEN', SECRET)


def test_no_socket_is_opened_with_the_default_wiring(tmp_path, monkeypatch):
    no_socket(monkeypatch)
    instance = studio(tmp_path)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)
    assert bundle.status is BundleStatus.READY_FOR_REVIEW
    assert instance.api.capability_status().available is False
    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token='anything')
    assert instance.get(bundle.bundle_id).status is BundleStatus.READY_FOR_REVIEW


def test_the_transport_opens_no_socket_without_an_authorisation(tmp_path, monkeypatch):
    no_socket(monkeypatch)
    client = FakeClient()
    transport = YouTubeDataApiTransport(credential=SECRET, client_factory=lambda: client)
    instance = studio(tmp_path, transport=transport, authorised=False)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)
    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token='anything')
    assert client.requests == []
    assert transport.capability_status().status == 'not_authorised'


def test_no_code_path_publishes_without_the_owner_approval_token(tmp_path):
    client = FakeClient()
    transport = YouTubeDataApiTransport(credential=SECRET, authorised=True, client_factory=lambda: client)
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)

    for token in ('', 'not-a-real-token'):
        with pytest.raises(Refused):
            instance.publish(bundle.bundle_id, approval_token=token)
    assert client.requests == []
    assert instance.get(bundle.bundle_id).status is BundleStatus.READY_FOR_REVIEW


def test_a_token_for_another_bundle_does_not_publish(tmp_path):
    client = FakeClient()
    transport = YouTubeDataApiTransport(credential=SECRET, authorised=True, client_factory=lambda: client)
    instance = studio(tmp_path, transport=transport)
    first = fill(instance, instance.create_bundle(title='One').bundle_id)
    second = fill(instance, instance.create_bundle(title='Two').bundle_id)

    token = instance.issue_publish_token(first.bundle_id, owner_id='local-owner')
    with pytest.raises(Refused):
        instance.publish(second.bundle_id, approval_token=token)
    assert client.requests == []


def test_the_publish_path_sends_a_private_upload(tmp_path):
    client = FakeClient()
    transport = YouTubeDataApiTransport(credential=SECRET, authorised=True, client_factory=lambda: client)
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)

    token = instance.issue_publish_token(bundle.bundle_id, owner_id='local-owner')
    result = instance.publish(bundle.bundle_id, approval_token=token)
    assert result.visibility == VISIBILITY_PRIVATE
    session = client.requests[0]
    assert session['method'] == 'POST'
    assert session['params']['uploadType'] == 'resumable'
    assert session['json']['status']['privacyStatus'] == VISIBILITY_PRIVATE


def test_the_transport_package_holds_no_other_visibility():
    package = Path(YouTubeDataApiTransport.__module__.replace('.', '/') + '.py')
    root = package.parent
    for module in sorted(root.glob('*.py')):
        source = module.read_text(encoding='utf-8')
        assert "'public'" not in source
        assert '"public"' not in source
        assert "'unlisted'" not in source
        assert '"unlisted"' not in source


def test_the_transport_only_ever_sends_the_private_visibility(tmp_path):
    client = FakeClient()
    transport = YouTubeDataApiTransport(credential=SECRET, authorised=True, client_factory=lambda: client)
    source = tmp_path / 'master.mp4'
    source.write_bytes(bytes([0, 0, 0, 24]) + b'ftypmp42' + bytes(28))
    transport.upload_private(path=source, metadata=metadata())
    body = client.requests[0]['json']
    assert body['status']['privacyStatus'] == VISIBILITY_PRIVATE
    assert 'visibility' not in body['snippet']


def test_the_transport_refuses_to_upload_without_the_owner_approval(tmp_path):
    client = FakeClient()
    transport = YouTubeDataApiTransport(credential=SECRET, authorised=True, client_factory=lambda: client)
    source = tmp_path / 'master.mp4'
    source.write_bytes(bytes([0, 0, 0, 24]) + b'ftypmp42' + bytes(28))
    with pytest.raises(Refused, match='owner approval'):
        transport.upload_private(path=source, metadata={'title': 'A title', 'bundle_id': 'bundle_1'})
    assert client.requests == []


def test_the_credential_never_shows_up_in_a_report(tmp_path):
    client = FakeClient()
    transport = YouTubeDataApiTransport(credential=SECRET, authorised=True, client_factory=lambda: client)
    status = transport.capability_status()
    assert SECRET not in status.model_dump_json()
    assert SECRET not in repr(transport)
    instance = studio(tmp_path, transport=transport)
    report = instance.capability_report()
    assert SECRET not in str(report)


def test_the_publish_scope_is_the_only_one():
    assert PUBLISH_SCOPE == 'publish_private'
