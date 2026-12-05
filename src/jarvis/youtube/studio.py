"""The YouTube Studio facade (YT-01 / F5-05, F5-06).

One object owns the workflow, the approval service, the quality verifier and the API
client. Every stage writes a real file into the bundle directory, so the bundle can
be reviewed, re-verified and audited without the studio being available.

Publication is the one operation that reaches outside. It is impossible without a
separate, explicit owner approval token, the token is single use, and the upload is
always private.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..core.clock import now
from ..core.errors import Refused, UnsafePath
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..core.paths import assert_within, checked_directory
from .approval import ApprovalService
from .capability import capability_report
from .models import (
    PUBLISH_SCOPE,
    VISIBILITY_PRIVATE,
    Bundle,
    BundleStatus,
    PublishResult,
    SeoMetadata,
    Stage,
    StageArtifact,
)
from .quality import QualityVerifier
from .workflow import YouTubeWorkflow
from .youtube_api import UploadTransport, YouTubeApiClient


class YouTubeStudio:
    """The YouTube Studio: one durable workflow from research to owner approval."""

    def __init__(
        self,
        *,
        workflow: YouTubeWorkflow,
        approvals: ApprovalService,
        api: YouTubeApiClient | None = None,
        quality: QualityVerifier | None = None,
        workspace: Path | None = None,
        clock=now,
    ) -> None:
        self.workflow = workflow
        self.approvals = approvals
        self.api = api or YouTubeApiClient(clock=clock)
        self.quality = quality or QualityVerifier(workflow=workflow, clock=clock)
        self.workspace = checked_directory(Path(workspace), create=True) if workspace else None
        self.clock = clock

    # ------------------------------------------------------------------- bundles
    def create_bundle(self, *, title: str, brief: str = '') -> Bundle:
        """Create a bundle at the research stage."""
        return self.workflow.create_bundle(title=title, brief=brief)

    def get(self, bundle_id: str) -> Bundle:
        """Load a bundle."""
        return self.workflow.get(bundle_id)

    def bundle_dir(self, bundle_id: str) -> Path:
        """The directory that holds the files of a bundle.

        The bundle id must be a plain name: a path that could leave the workspace is
        refused before anything is created.
        """
        if self.workspace is None:
            raise Refused('this studio has no workspace directory')
        if not bundle_id or '/' in bundle_id or '\\' in bundle_id or bundle_id.startswith('.'):
            raise UnsafePath(f'the bundle id must be a plain name; got {bundle_id!r}')
        target = assert_within(self.workspace, self.workspace / bundle_id)
        return checked_directory(target, create=True)

    # ------------------------------------------------------------------- stages
    def write_stage_record(
        self,
        bundle_id: str,
        stage: Stage,
        *,
        filename: str,
        payload: str | bytes,
        kind: str,
        provenance: dict[str, Any] | None = None,
        replace: bool = False,
    ) -> StageArtifact:
        """Write the record of a stage and return its artifact.

        The record is a real file whose checksum is read back from disk. An existing
        file is never overwritten, unless 'replace' is true, which is only used for a
        record that is regenerated after a send-back.
        """
        directory = self.bundle_dir(bundle_id)
        target = directory / filename
        if target.exists():
            if not replace:
                raise Refused(f'{target} already exists; overwrite is never performed')
            target.unlink()
        data = payload.encode('utf-8') if isinstance(payload, str) else payload
        target.write_bytes(data)
        read_back = target.read_bytes()
        if read_back != data:
            raise Refused(f'the stage record {target} does not read back byte-identical')
        return StageArtifact(
            artifact_id=new_id('yta'),
            stage=stage,
            kind=kind,
            path=str(target),
            checksum=digest_bytes(read_back),
            byte_length=len(read_back),
            provenance=dict(provenance or {}),
            created_at=self.clock(),
        )

    def complete_stage(
        self,
        bundle_id: str,
        stage: Stage,
        artifact: StageArtifact,
        *,
        owner_id: str | None = None,
    ) -> Bundle:
        """Complete one stage of a bundle."""
        return self.workflow.complete_stage(bundle_id, stage, artifact, owner_id=owner_id)

    def attach_artifact(self, bundle_id: str, artifact: StageArtifact) -> StageArtifact:
        """Record an extra artifact of a stage, such as a subtitle file.

        The artifact does not complete the stage; it is recorded so the quality
        verification can see it.
        """
        self.workflow.record_artifact(bundle_id, artifact)
        return artifact

    def write_seo_record(self, bundle_id: str, metadata: SeoMetadata, *, replace: bool = False) -> StageArtifact:
        """Write the SEO metadata of a bundle."""
        payload = json.dumps(metadata.model_dump(mode='json'), sort_keys=True, indent=2)
        return self.write_stage_record(
            bundle_id,
            Stage.SEO,
            filename='seo.json',
            payload=payload,
            kind='seo',
            provenance={'title': metadata.title, 'tags': len(metadata.tags)},
            replace=replace,
        )

    def write_owner_approval_record(
        self,
        bundle_id: str,
        *,
        owner_id: str,
        decision: str = 'approved',
        note: str = '',
    ) -> StageArtifact:
        """Write the record of the owner's decision on a bundle."""
        payload = json.dumps(
            {'owner_id': owner_id, 'decision': decision, 'note': note, 'decided_at': self.clock()},
            sort_keys=True,
            indent=2,
        )
        return self.write_stage_record(
            bundle_id,
            Stage.OWNER_APPROVAL,
            filename='owner-approval.json',
            payload=payload,
            kind='owner_approval',
            provenance={'decision': decision, 'owner_id': owner_id},
        )

    # ----------------------------------------------------------------- quality
    def verify(self, bundle_id: str, *, complete: bool = True) -> Any:
        """Verify a bundle and send it back when a check fails.

        A failing report names the stage that has to be redone; the bundle is reset to
        that stage and everything after it. When the report is clear and 'complete' is
        true, the quality stage is completed with the report itself as its artifact.
        """
        report = self.quality.verify(bundle_id)
        if not report.ok:
            stage = report.failing_stage or Stage.SCRIPT
            failed = ', '.join(check.name for check in report.checks if not check.ok)
            self.workflow.send_back(bundle_id, stage, reason=f'quality verification failed: {failed}')
            return report
        if complete:
            self.complete_quality_stage(bundle_id, report)
        return report

    def complete_quality_stage(self, bundle_id: str, report: Any) -> Bundle:
        """Complete the quality stage with the verification report as its artifact."""
        payload = json.dumps(report.model_dump(mode='json'), sort_keys=True, indent=2)
        artifact = self.write_stage_record(
            bundle_id,
            Stage.QUALITY,
            filename='quality.json',
            payload=payload,
            kind='quality',
            provenance={'checks': len(report.checks), 'ok': report.ok},
            replace=True,
        )
        return self.workflow.complete_stage(bundle_id, Stage.QUALITY, artifact)

    # --------------------------------------------------------------- publication
    def issue_publish_token(self, bundle_id: str, *, owner_id: str, ttl_seconds: float = 900.0) -> str:
        """Mint the single-use owner approval token that publication requires.

        The token is returned once and is never stored. Only its fingerprint is kept.
        """
        return self.approvals.issue(
            bundle_id=bundle_id,
            owner_id=owner_id,
            scope=PUBLISH_SCOPE,
            ttl_seconds=ttl_seconds,
        )

    def publish(self, bundle_id: str, *, approval_token: str) -> PublishResult:
        """Publish a bundle as a private video.

        Refuses without a valid, unused and unexpired owner approval token that was
        issued for this bundle. The token is consumed before the upload is attempted,
        so a failed upload can never be retried with the same token. The upload is
        always private.
        """
        bundle = self.workflow.get(bundle_id)
        if bundle.status is not BundleStatus.READY_FOR_REVIEW:
            raise Refused(f'the bundle is {bundle.status} and cannot be published')

        status = self.api.capability_status()
        if not status.available:
            raise Refused(status.detail)

        approval = self.approvals.verify(bundle_id=bundle_id, token=approval_token, scope=PUBLISH_SCOPE)
        self.approvals.consume(approval)

        source = self._publish_source(bundle)
        seo = self._seo_of(bundle)
        metadata: dict[str, Any] = {
            'title': seo.title if seo else bundle.title,
            'description': seo.description if seo else bundle.brief,
            'visibility': VISIBILITY_PRIVATE,
            'bundle_id': bundle.bundle_id,
            'approval': approval,
        }
        result = self.api.upload_private(path=Path(source.path), metadata=metadata)

        bundle.status = BundleStatus.PUBLISHED
        bundle.published_video_id = result.video_id
        bundle.visibility = result.visibility
        bundle.updated_at = self.clock()
        self.workflow.save(bundle)

        return PublishResult(
            bundle_id=bundle_id,
            video_id=result.video_id,
            visibility=result.visibility,
            approval_id=approval.approval_id,
            published_at=self.clock(),
        )

    def _publish_source(self, bundle: Bundle) -> StageArtifact:
        """The file that is uploaded: the edit when there is one, else the video."""
        for stage in (Stage.EDITING, Stage.VIDEO):
            artifact = bundle.stage(stage).artifact
            if artifact is not None:
                return artifact
        raise Refused('the bundle holds no video to publish')

    def _seo_of(self, bundle: Bundle) -> SeoMetadata | None:
        """The metadata of the bundle, when it holds any."""
        artifact = bundle.stage(Stage.SEO).artifact
        if artifact is None:
            return None
        try:
            payload = json.loads(Path(artifact.path).read_text(encoding='utf-8'))
            return SeoMetadata.model_validate(payload)
        except (OSError, UnicodeDecodeError, ValueError):
            return None

    # ---------------------------------------------------------------- reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status of this studio."""
        return capability_report(api=self.api)


def build_youtube_studio(
    *,
    db: Any,
    workspace: Path,
    clock=now,
    authorised: bool = False,
    transport: UploadTransport | None = None,
    corpus: tuple = (),
) -> YouTubeStudio:
    """Build a YouTube Studio on the shared database.

    This is the integration point for the app, the API and the HUD. The YouTube
    integration starts unauthorised: the owner has to authorise it and wire a
    transport before an upload is even possible.
    """
    workflow = YouTubeWorkflow(db=db, clock=clock)
    approvals = ApprovalService(db=db, clock=clock)
    quality = QualityVerifier(workflow=workflow, clock=clock, corpus=corpus)
    api = YouTubeApiClient(authorised=authorised, transport=transport, clock=clock)
    return YouTubeStudio(
        workflow=workflow,
        approvals=approvals,
        api=api,
        quality=quality,
        workspace=workspace,
        clock=clock,
    )
