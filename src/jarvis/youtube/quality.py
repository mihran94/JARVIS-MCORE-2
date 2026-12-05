"""Quality verification of a YouTube bundle (YT-01 / F5-05).

The verifier answers one question: is this bundle fit for the owner to approve? It
checks the stages, the artifacts, the durations, the subtitles, the thumbnail, the
metadata and the originality of the script.

When a check fails the report names the stage that has to be redone, so the bundle can
be sent back to exactly that stage instead of being thrown away.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.clock import now
from ..core.hashing import digest_bytes
from .models import (
    STAGE_ORDER,
    Bundle,
    QualityCheck,
    QualityReport,
    SeoMetadata,
    Stage,
    StageArtifact,
)
from .workflow import YouTubeWorkflow

#: The artifact kinds each stage may hold.
EXPECTED_KINDS: dict[Stage, tuple[str, ...]] = {
    Stage.RESEARCH: ('research',),
    Stage.SCRIPT: ('script',),
    Stage.STORYBOARD: ('storyboard',),
    Stage.VOICEOVER: ('voiceover',),
    Stage.VIDEO: ('video',),
    Stage.EDITING: ('edit', 'video'),
    Stage.THUMBNAIL: ('thumbnail', 'image'),
    Stage.SEO: ('seo',),
    Stage.OWNER_APPROVAL: ('owner_approval',),
}

#: A script shorter than this is not a script.
MIN_SCRIPT_BYTES = 100

#: The smallest acceptable thumbnail width.
MIN_THUMBNAIL_WIDTH = 640

#: The stages that must be complete before the quality stage is verified. The owner
#: approval stage comes after the quality stage, so it is not one of them.
STAGES_BEFORE_QUALITY = STAGE_ORDER[: STAGE_ORDER.index(Stage.QUALITY)]


class QualityVerifier:
    """Checks a bundle and names the stage that has to be redone."""

    def __init__(
        self,
        *,
        workflow: YouTubeWorkflow,
        clock=now,
        min_duration_seconds: float = 1.0,
        max_duration_seconds: float = 3600.0,
        corpus: tuple = (),
        similarity_threshold: float = 0.6,
    ) -> None:
        self.workflow = workflow
        self.clock = clock
        self.min_duration_seconds = min_duration_seconds
        self.max_duration_seconds = max_duration_seconds
        self.corpus = tuple(corpus)
        self.similarity_threshold = similarity_threshold

    def verify(self, bundle_id: str) -> QualityReport:
        """Verify a bundle and return the report.

        The report is ok only when every check passed. The caller decides what to do
        with a failing report; the studio sends the bundle back.
        """
        bundle = self.workflow.get(bundle_id)
        checks: list[QualityCheck] = []
        checks.extend(self._check_stages(bundle))
        checks.extend(self._check_kinds(bundle))
        checks.extend(self._check_integrity(bundle))
        checks.extend(self._check_content(bundle))
        checks.extend(self._check_originality(bundle))

        failing = next((check for check in checks if not check.ok and check.stage is not None), None)
        failing_stage = failing.stage if failing is not None else None
        return QualityReport(
            bundle_id=bundle_id,
            ok=all(check.ok for check in checks),
            checks=tuple(checks),
            failing_stage=failing_stage,
            checked_at=self.clock(),
        )

    # ------------------------------------------------------------------- helpers
    @staticmethod
    def _artifact_of(bundle: Bundle, stage: Stage) -> StageArtifact | None:
        return bundle.stage(stage).artifact

    def _check_stages(self, bundle: Bundle) -> list[QualityCheck]:
        """Every stage before the quality stage must be complete.

        The owner approval stage comes after the quality stage, so it is not required
        here: the owner approves what the verification just cleared.
        """
        for stage in STAGES_BEFORE_QUALITY:
            if not bundle.is_complete(stage) or self._artifact_of(bundle, stage) is None:
                return [
                    QualityCheck(
                        name='stages_complete',
                        ok=False,
                        detail=f'the {stage} stage is not complete',
                        stage=stage,
                    )
                ]
        return [QualityCheck(name='stages_complete', ok=True, detail='every stage before the quality stage is complete')]

    def _check_kinds(self, bundle: Bundle) -> list[QualityCheck]:
        """Every completed stage must hold an artifact of the expected kind."""
        for stage in STAGES_BEFORE_QUALITY:
            artifact = self._artifact_of(bundle, stage)
            if artifact is None:
                continue
            if artifact.kind not in EXPECTED_KINDS.get(stage, ()):  # pragma: no cover - defensive
                return [
                    QualityCheck(
                        name='artifact_kinds',
                        ok=False,
                        detail=(
                            f'the {stage} stage holds a {artifact.kind!r} artifact; '
                            f'expected one of {EXPECTED_KINDS.get(stage, ())}'
                        ),
                        stage=stage,
                    )
                ]
        return [QualityCheck(name='artifact_kinds', ok=True, detail='every stage holds an artifact of the expected kind')]

    def _check_integrity(self, bundle: Bundle) -> list[QualityCheck]:
        """Every recorded artifact must still be the file it claims to be."""
        for artifact in self.workflow.artifacts(bundle.bundle_id):
            path = Path(artifact.path)
            if not path.exists():
                return [
                    QualityCheck(
                        name='artifact_integrity',
                        ok=False,
                        detail=f'the {artifact.kind} artifact is missing from disk',
                        stage=artifact.stage,
                    )
                ]
            data = path.read_bytes()
            if len(data) != artifact.byte_length or digest_bytes(data) != artifact.checksum:
                return [
                    QualityCheck(
                        name='artifact_integrity',
                        ok=False,
                        detail=f'the {artifact.kind} artifact no longer matches its recorded checksum',
                        stage=artifact.stage,
                    )
                ]
        return [
            QualityCheck(
                name='artifact_integrity',
                ok=True,
                detail='every recorded artifact still matches its checksum',
            )
        ]

    def _check_content(self, bundle: Bundle) -> list[QualityCheck]:
        """Check the substance of the bundle, not only its shape."""
        checks: list[QualityCheck] = []

        script = self._artifact_of(bundle, Stage.SCRIPT)
        if script is not None:
            size_ok = script.byte_length >= MIN_SCRIPT_BYTES
            checks.append(
                QualityCheck(
                    name='script_size',
                    ok=size_ok,
                    detail=f'the script holds {script.byte_length} bytes',
                    stage=Stage.SCRIPT,
                )
            )

        voice = self._artifact_of(bundle, Stage.VOICEOVER)
        if voice is not None:
            duration = _duration_of(voice)
            ok = duration is not None and duration > 0
            checks.append(
                QualityCheck(
                    name='voiceover_duration',
                    ok=ok,
                    detail=f'the voiceover records a duration of {duration} seconds',
                    stage=Stage.VOICEOVER,
                )
            )

        video = self._artifact_of(bundle, Stage.VIDEO)
        if video is not None:
            duration = _duration_of(video)
            ok = duration is not None and self.min_duration_seconds <= duration <= self.max_duration_seconds
            checks.append(
                QualityCheck(
                    name='video_duration',
                    ok=ok,
                    detail=(
                        f'the video records a duration of {duration} seconds; '
                        f'expected {self.min_duration_seconds} to {self.max_duration_seconds}'
                    ),
                    stage=Stage.VIDEO,
                )
            )

        has_subtitles = any(artifact.kind == 'subtitles' for artifact in self.workflow.artifacts(bundle.bundle_id))
        checks.append(
            QualityCheck(
                name='subtitles_present',
                ok=has_subtitles,
                detail='the bundle carries a subtitle artifact' if has_subtitles else 'the bundle has no subtitles',
                stage=Stage.EDITING,
            )
        )

        thumbnail = self._artifact_of(bundle, Stage.THUMBNAIL)
        if thumbnail is not None:
            width = _width_of(thumbnail)
            ok = width is not None and width >= MIN_THUMBNAIL_WIDTH
            checks.append(
                QualityCheck(
                    name='thumbnail_size',
                    ok=ok,
                    detail=f'the thumbnail is {width} pixels wide; expected at least {MIN_THUMBNAIL_WIDTH}',
                    stage=Stage.THUMBNAIL,
                )
            )

        seo = self._artifact_of(bundle, Stage.SEO)
        if seo is not None:
            ok, detail = _seo_is_valid(seo)
            checks.append(
                QualityCheck(
                    name='seo_metadata',
                    ok=ok,
                    detail=detail,
                    stage=Stage.SEO,
                )
            )

        return checks

    def _check_originality(self, bundle: Bundle) -> list[QualityCheck]:
        """Compare the script with the owner's corpus when one was supplied."""
        if not self.corpus:
            return []
        script = self._artifact_of(bundle, Stage.SCRIPT)
        if script is None:
            return []
        from ..creative.copyright import check_originality

        try:
            text = Path(script.path).read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            return [
                QualityCheck(
                    name='originality',
                    ok=False,
                    detail='the script could not be read for the originality check',
                    stage=Stage.SCRIPT,
                )
            ]
        report = check_originality(text, tuple(self.corpus), threshold=self.similarity_threshold, clock=self.clock)
        detail = 'the script matches no entry of the corpus'
        if not report.ok:
            detail = '; '.join(f'{finding.source} ({finding.similarity:.2f})' for finding in report.findings)
        return [
            QualityCheck(
                name='originality',
                ok=report.ok,
                detail=detail,
                stage=Stage.SCRIPT,
            )
        ]


def _duration_of(artifact: StageArtifact) -> float | None:
    """The duration recorded in the provenance of an artifact."""
    value = artifact.provenance.get('duration_seconds')
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _width_of(artifact: StageArtifact) -> int | None:
    """The width recorded in the provenance of an artifact."""
    value = artifact.provenance.get('width')
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _seo_is_valid(artifact: StageArtifact) -> tuple[bool, str]:
    """Whether the SEO artifact holds usable metadata."""
    try:
        payload = json.loads(Path(artifact.path).read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return False, f'the metadata could not be read: {exc}'
    try:
        metadata = SeoMetadata.model_validate(payload)
    except Exception as exc:  # noqa: BLE001 - any validation problem is a failed check
        return False, f'the metadata is not valid: {exc}'
    if not metadata.title.strip():
        return False, 'the title is empty'
    return True, f'the title is {len(metadata.title)} characters long'
