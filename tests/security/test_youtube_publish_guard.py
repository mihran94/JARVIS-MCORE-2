"""Publication is impossible without a separate, explicit owner approval token.

These tests are the security argument for the YouTube Studio: no code path publishes
without a token that the owner minted, the token is single use, and the upload is
always private.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from jarvis.core.errors import Refused, UnsafePath
from jarvis.storage.db import Database
from jarvis.youtube import studio as youtube_studio
from jarvis.youtube.models import PUBLISH_SCOPE, VISIBILITY_PRIVATE, BundleStatus, SeoMetadata, Stage
from jarvis.youtube.studio import build_youtube_studio
from jarvis.youtube.youtube_api import UploadResult


class RecordingTransport:
    """A transport that records what it was asked to do and never leaves the machine."""

    def __init__(self) -> None:
        self.uploads: list[tuple[str, dict]] = []
        self.analytics_calls: list[str] = []

    def upload_private(self, *, path, metadata):
        self.uploads.append((str(path), dict(metadata)))
        return UploadResult(video_id='vid_fixture', visibility=metadata.get('visibility', VISIBILITY_PRIVATE))

    def read_analytics(self, *, video_id):
        self.analytics_calls.append(video_id)
        return {'video_id': video_id}


class MovableClock:
    """A clock the test can move."""

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> float:
        self.value += seconds
        return self.value


def studio(tmp_path, *, transport=None, clock=None, authorised: bool = True):
    db = Database(tmp_path / 'state.sqlite3')
    return build_youtube_studio(
        db=db,
        workspace=tmp_path / 'youtube',
        clock=clock or MovableClock(),
        authorised=authorised,
        transport=transport,
    )


def fill(instance, bundle_id, *, owner_id: str = 'local-owner', approve: bool = True):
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
    if approve:
        approval = instance.write_owner_approval_record(bundle_id, owner_id=owner_id)
        instance.complete_stage(bundle_id, Stage.OWNER_APPROVAL, approval, owner_id=owner_id)
    return instance.get(bundle_id)


@pytest.fixture(autouse=True)
def credential(monkeypatch):
    """The deployment has a credential; the tests still never leave the machine."""
    monkeypatch.setenv('YOUTUBE_API_TOKEN', 'a-token-for-the-test')


def test_publishing_without_a_token_is_refused(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)
    assert bundle.status is BundleStatus.READY_FOR_REVIEW

    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token='')
    assert transport.uploads == []
    assert instance.get(bundle.bundle_id).status is BundleStatus.READY_FOR_REVIEW


def test_publishing_with_an_unknown_token_is_refused(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)

    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token='not-a-real-token')
    assert transport.uploads == []


def test_a_token_for_another_bundle_is_refused(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    first = fill(instance, instance.create_bundle(title='One').bundle_id)
    second = fill(instance, instance.create_bundle(title='Two').bundle_id)

    token = instance.issue_publish_token(first.bundle_id, owner_id='local-owner')
    with pytest.raises(Refused):
        instance.publish(second.bundle_id, approval_token=token)
    assert transport.uploads == []


def test_an_expired_token_is_refused(tmp_path):
    transport = RecordingTransport()
    clock = MovableClock()
    instance = studio(tmp_path, transport=transport, clock=clock)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)

    token = instance.issue_publish_token(bundle.bundle_id, owner_id='local-owner', ttl_seconds=60.0)
    clock.advance(3600.0)
    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token=token)
    assert transport.uploads == []


def test_a_token_cannot_be_used_twice(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)

    token = instance.issue_publish_token(bundle.bundle_id, owner_id='local-owner')
    result = instance.publish(bundle.bundle_id, approval_token=token)
    assert result.video_id == 'vid_fixture'
    assert len(transport.uploads) == 1

    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token=token)
    assert len(transport.uploads) == 1


def test_a_token_with_the_wrong_scope_is_refused(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)

    token = instance.approvals.issue(
        bundle_id=bundle.bundle_id,
        owner_id='local-owner',
        scope='something_else',
    )
    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token=token)
    assert transport.uploads == []


def test_a_bundle_without_the_owner_approval_cannot_be_published(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id, approve=False)
    assert bundle.status is BundleStatus.IN_PROGRESS

    token = instance.issue_publish_token(bundle.bundle_id, owner_id='local-owner')
    with pytest.raises(Refused):
        instance.publish(bundle.bundle_id, approval_token=token)
    assert transport.uploads == []


def test_nothing_publishes_itself(tmp_path):
    """Walking the whole workflow never reaches the transport."""
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)
    assert transport.uploads == []
    assert instance.get(bundle.bundle_id).status is BundleStatus.READY_FOR_REVIEW


def test_the_upload_is_always_private(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)

    token = instance.issue_publish_token(bundle.bundle_id, owner_id='local-owner')
    result = instance.publish(bundle.bundle_id, approval_token=token)
    assert transport.uploads[0][1]['visibility'] == VISIBILITY_PRIVATE
    assert result.visibility == VISIBILITY_PRIVATE
    published = instance.get(bundle.bundle_id)
    assert published.status is BundleStatus.PUBLISHED
    assert published.published_video_id == 'vid_fixture'


def test_the_token_is_never_stored_in_plaintext(tmp_path):
    transport = RecordingTransport()
    instance = studio(tmp_path, transport=transport)
    bundle = fill(instance, instance.create_bundle(title='A title').bundle_id)
    token = instance.issue_publish_token(bundle.bundle_id, owner_id='local-owner')

    database = Path(tmp_path / 'state.sqlite3')
    assert database.exists()
    assert token.encode('utf-8') not in database.read_bytes()

    approvals = instance.approvals.list_for_bundle(bundle.bundle_id)
    assert approvals
    assert all(record.token_fingerprint != token for record in approvals)


def test_the_only_publication_entry_point_is_the_one_that_asks_for_a_token():
    source = inspect.getsource(youtube_studio)
    assert 'def publish(' in source
    assert 'approval_token' in source
    assert source.count('upload_private(') == 1


def test_the_package_holds_no_other_visibility():
    package = Path(youtube_studio.__file__).parent
    for module in sorted(package.glob('*.py')):
        source = module.read_text(encoding='utf-8')
        assert "'public'" not in source
        assert '"public"' not in source
        assert 'unlisted' not in source


def test_a_bundle_id_cannot_escape_the_workspace(tmp_path):
    instance = studio(tmp_path, transport=RecordingTransport())
    with pytest.raises(UnsafePath):
        instance.bundle_dir('../escape')
    assert not (tmp_path / 'escape').exists()


def test_the_publish_scope_is_the_only_one():
    assert PUBLISH_SCOPE == 'publish_private'
