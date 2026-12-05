"""Shared builders for the YouTube Studio tests.

This module holds no tests. It builds bundles that are complete, incomplete or broken
in a specific way, so each test can state exactly what it is checking.
"""

from __future__ import annotations

from typing import Any

from jarvis.youtube.models import Bundle, SeoMetadata, Stage
from jarvis.youtube.studio import YouTubeStudio
from jarvis.youtube.youtube_api import UploadResult


class RecordingTransport:
    """A transport that records what it was asked to do and never leaves the machine."""

    def __init__(self) -> None:
        self.uploads: list[tuple[str, dict]] = []
        self.analytics_calls: list[str] = []

    def upload_private(self, *, path, metadata):
        self.uploads.append((str(path), dict(metadata)))
        return UploadResult(video_id='vid_fixture', visibility=metadata.get('visibility', 'private'))

    def read_analytics(self, *, video_id):
        self.analytics_calls.append(video_id)
        return {'video_id': video_id, 'views': 0}


def write_and_complete(
    studio: YouTubeStudio,
    bundle_id: str,
    stage: Stage,
    *,
    filename: str,
    payload: str,
    kind: str,
    provenance: dict[str, Any] | None = None,
    replace: bool = False,
) -> Any:
    """Write the record of a stage and complete it."""
    artifact = studio.write_stage_record(
        bundle_id,
        stage,
        filename=filename,
        payload=payload,
        kind=kind,
        provenance=provenance or {},
        replace=replace,
    )
    studio.complete_stage(bundle_id, stage, artifact)
    return artifact


def fill_stages(
    studio: YouTubeStudio,
    bundle_id: str,
    *,
    with_subtitles: bool = True,
    with_seo: bool = True,
    through: Stage = Stage.SEO,
    video_duration: float | None = 42.0,
) -> Bundle:
    """Complete the stages up to 'through' with plausible records.

    The records are real files with real checksums. The voiceover and the video
    carry a duration in their provenance, the thumbnail a width, so the quality
    verification has something true to check.
    """
    records = (
        (Stage.RESEARCH, 'research.md', '# Research\n\n' + 'evidence. ' * 40, 'research', None),
        (Stage.SCRIPT, 'script.md', '# Script\n\n' + 'narration. ' * 60, 'script', None),
        (Stage.STORYBOARD, 'storyboard.json', '{"shots": 12}', 'storyboard', None),
        (Stage.VOICEOVER, 'voiceover.wav', 'v' * 2048, 'voiceover', {'duration_seconds': 42.0}),
        (Stage.VIDEO, 'clip.jvid', 'x' * 4096, 'video', {'duration_seconds': video_duration}),
        (Stage.EDITING, 'master.mp4', 'y' * 8192, 'edit', {'duration_seconds': 41.5}),
        (Stage.THUMBNAIL, 'thumbnail.png', 'z' * 4096, 'thumbnail', {'width': 1280}),
    )
    for stage, filename, payload, kind, provenance in records:
        if stage_index_of(stage) > stage_index_of(through):
            break
        if studio.get(bundle_id).stage(stage).status == 'complete':
            continue
        if stage is Stage.VIDEO and video_duration is None:
            provenance = {}
        write_and_complete(
            studio,
            bundle_id,
            stage,
            filename=filename,
            payload=payload,
            kind=kind,
            provenance=provenance,
            replace=True,
        )
        if stage is Stage.EDITING and with_subtitles:
            subtitles = studio.write_stage_record(
                bundle_id,
                Stage.EDITING,
                filename='subtitles.srt',
                payload='1\n00:00:00,000 --> 00:00:02,000\nfirst line\n',
                kind='subtitles',
                replace=True,
            )
            studio.attach_artifact(bundle_id, subtitles)

    if with_seo and stage_index_of(Stage.SEO) <= stage_index_of(through):
        seo = studio.write_seo_record(
            bundle_id,
            SeoMetadata(title='Measuring developer time', description='A practical guide.'),
            replace=True,
        )
        studio.complete_stage(bundle_id, Stage.SEO, seo)
    return studio.get(bundle_id)


def stage_index_of(stage: Stage) -> int:
    """The position of a stage in the workflow order."""
    from jarvis.youtube.models import STAGE_ORDER

    return STAGE_ORDER.index(stage)


def ready_bundle(studio: YouTubeStudio, *, owner_id: str = 'local-owner') -> Bundle:
    """A bundle that is complete, verified and approved, ready to publish."""
    bundle = studio.create_bundle(title='Measuring developer time', brief='a practical guide')
    fill_stages(studio, bundle.bundle_id)
    studio.verify(bundle.bundle_id)
    approval = studio.write_owner_approval_record(bundle.bundle_id, owner_id=owner_id)
    studio.complete_stage(bundle.bundle_id, Stage.OWNER_APPROVAL, approval, owner_id=owner_id)
    return studio.get(bundle.bundle_id)
