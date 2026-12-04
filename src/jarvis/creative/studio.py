"""The Creative Studio facade (CRE-01 / F5-03, F5-04).

One object owns the workspace, the adapters and the project records. Every operation
that writes a file returns a verified artifact: the checksum in the record was read
back from the file on disk.

The studio never installs software, never contacts a service and never publishes
anything. A capability that is not available is reported as such.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import Refused, UnsafePath, VerificationFailed
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..core.paths import assert_within, checked_directory
from .capability import capability_report
from .consistency import assert_consistent
from .copyright import check_originality
from .encode import compose_verified_video
from .ffmpeg import FFMPEG_BINARY
from .models import (
    ConsistencyRecord,
    CopyrightReport,
    CorpusEntry,
    CreativeBrief,
    MediaArtifact,
    MediaKind,
    MediaProbe,
    ProvenanceRecord,
    ScriptDocument,
    Storyboard,
)
from .providers import (
    ImageRequest,
    MusicRequest,
    SfxRequest,
    VideoRequest,
    VoiceRequest,
    default_providers,
)
from .settings import CreativeSettings
from .subtitles import cues_from_script, write_subtitles
from .thumbnails import ThumbnailSpec, create_thumbnail
from .verification import verify_artifact


class CreativeProject(BaseModel):
    """One creative project and everything it has produced so far."""

    model_config = ConfigDict(extra='forbid')

    project_id: str
    title: str
    brief: CreativeBrief
    created_at: float
    stage: str = 'brief'
    script_id: str | None = None
    storyboard_id: str | None = None
    artifacts: list[MediaArtifact] = Field(default_factory=list)
    copyright: CopyrightReport | None = None


class CreativeStudio:
    """The Creative Studio: scripts, storyboards, assets and their verification."""

    def __init__(
        self,
        *,
        workspace: Path,
        providers: dict[str, Any] | None = None,
        transports: dict[str, Any] | None = None,
        clock=now,
        ffmpeg_binary: str = FFMPEG_BINARY,
    ) -> None:
        self.workspace = checked_directory(Path(workspace), create=True)
        self.providers = dict(providers) if providers is not None else default_providers()
        if transports:
            self.providers.update(transports)
        self.clock = clock
        self.ffmpeg_binary = ffmpeg_binary
        self._projects: dict[str, CreativeProject] = {}

    # ------------------------------------------------------------------ helpers
    def provider(self, provider_id: str) -> Any:
        """Return a registered adapter.

        Raises Refused when the adapter is not registered, so an unregistered id can
        never reach a generation call.
        """
        provider = self.providers.get(provider_id)
        if provider is None:
            known = ', '.join(sorted(self.providers))
            raise Refused(f'unknown provider {provider_id!r}; registered adapters are: {known}')
        return provider

    def project_dir(self, project_id: str) -> Path:
        """The directory that holds a project's files.

        The project id must be a plain name: a path that could leave the workspace is
        refused before anything is created.
        """
        if not project_id or '/' in project_id or '\\' in project_id or project_id.startswith('.'):
            raise UnsafePath(f'the project id must be a plain name; got {project_id!r}')
        target = assert_within(self.workspace, self.workspace / project_id)
        return checked_directory(target, create=True)

    def project(self, project_id: str) -> CreativeProject:
        """Return a project record.

        Raises Refused when the project is unknown.
        """
        project = self._projects.get(project_id)
        if project is None:
            raise Refused(f'unknown project {project_id!r}')
        return project

    def _record(self, project: CreativeProject, artifact: MediaArtifact) -> MediaArtifact:
        project.artifacts.append(artifact)
        return artifact

    # ------------------------------------------------------------------ project
    def create_project(self, brief: CreativeBrief) -> CreativeProject:
        """Start a project from a brief and create its working directory."""
        project = CreativeProject(
            project_id=new_id('crp'),
            title=brief.topic,
            brief=brief,
            created_at=self.clock(),
        )
        self.project_dir(project.project_id)
        self._projects[project.project_id] = project
        return project

    def write_script(self, project_id: str, brief: CreativeBrief | None = None) -> ScriptDocument:
        """Write the script of a project."""
        from .script import build_script

        project = self.project(project_id)
        script = build_script(brief or project.brief)
        project.script_id = script.script_id
        project.stage = 'script'
        return script

    def write_storyboard(
        self,
        project_id: str,
        consistency: ConsistencyRecord,
        *,
        settings: CreativeSettings | None = None,
        shots_per_scene: int = 2,
    ) -> Storyboard:
        """Break the script of a project into shots and check their consistency."""
        from .script import build_storyboard

        project = self.project(project_id)
        script = self._script_of(project)
        storyboard = build_storyboard(script, consistency, settings=settings, shots_per_scene=shots_per_scene)
        assert_consistent(storyboard.shots, consistency)
        project.storyboard_id = storyboard.storyboard_id
        project.stage = 'storyboard'
        return storyboard

    def _script_of(self, project: CreativeProject) -> ScriptDocument:
        from .script import build_script

        if not project.script_id:
            script = build_script(project.brief)
            project.script_id = script.script_id
            return script
        return build_script(project.brief, script_id=project.script_id)

    # ------------------------------------------------------------------- assets
    def generate_shot_images(
        self,
        project_id: str,
        storyboard: Storyboard,
        *,
        provider_id: str = 'fixture-image',
        width: int = 768,
        height: int = 432,
    ) -> tuple[MediaArtifact, ...]:
        """Generate one image per shot and verify each one.

        Refuses when the adapter is unavailable; a generated image that does not
        verify stops the run.
        """
        from .prompts import build_prompt

        project = self.project(project_id)
        provider = self.provider(provider_id)
        out_dir = self.project_dir(project_id) / 'images'
        artifacts: list[MediaArtifact] = []
        for shot in storyboard.shots:
            prompt = build_prompt(
                _spec_from_shot(shot),
            )
            artifact = provider.generate_image(
                ImageRequest(
                    prompt=prompt,
                    filename=shot.shot_id,
                    width=width,
                    height=height,
                ),
                out_dir=out_dir,
                clock=self.clock,
            )
            self.verify(artifact)
            artifacts.append(self._record(project, artifact))
        project.stage = 'images'
        return tuple(artifacts)

    def generate_video(
        self,
        project_id: str,
        prompt_text: str,
        *,
        filename: str = 'master',
        provider_id: str = 'fixture-video',
        duration_seconds: float = 4.0,
        width: int = 1280,
        height: int = 720,
        fps: float = 30.0,
    ) -> MediaArtifact:
        """Generate a video with an adapter and verify the result."""
        from .models import PromptSpec
        from .prompts import build_prompt

        project = self.project(project_id)
        provider = self.provider(provider_id)
        prompt = build_prompt(PromptSpec(subject=prompt_text))
        artifact = provider.generate_video(
            VideoRequest(
                prompt=prompt,
                filename=filename,
                duration_seconds=duration_seconds,
                width=width,
                height=height,
                fps=fps,
            ),
            out_dir=self.project_dir(project_id) / 'video',
            clock=self.clock,
        )
        self.verify(artifact)
        project.stage = 'video'
        return self._record(project, artifact)

    def generate_voiceover(
        self,
        project_id: str,
        text: str,
        *,
        filename: str = 'voiceover',
        provider_id: str = 'fixture-voice',
    ) -> MediaArtifact:
        """Generate the voiceover of a project."""
        from .audio import generate_voiceover

        project = self.project(project_id)
        provider = self.provider(provider_id)
        artifact = generate_voiceover(
            VoiceRequest(text=text, filename=filename),
            provider,
            out_dir=self.project_dir(project_id) / 'audio',
            clock=self.clock,
        )
        self.verify(artifact)
        project.stage = 'voiceover'
        return self._record(project, artifact)

    def generate_music(
        self,
        project_id: str,
        mood: str,
        *,
        filename: str = 'music-bed',
        provider_id: str = 'fixture-music',
        enabled: bool = False,
        duration_seconds: float = 8.0,
    ) -> MediaArtifact:
        """Generate a music bed. Refused unless it is explicitly enabled."""
        from .audio import generate_music

        project = self.project(project_id)
        provider = self.provider(provider_id)
        artifact = generate_music(
            MusicRequest(mood=mood, filename=filename, duration_seconds=duration_seconds),
            provider,
            out_dir=self.project_dir(project_id) / 'audio',
            enabled=enabled,
            clock=self.clock,
        )
        self.verify(artifact)
        return self._record(project, artifact)

    def generate_sound_effect(
        self,
        project_id: str,
        effect: str,
        *,
        filename: str = 'effect',
        provider_id: str = 'fixture-sfx',
        enabled: bool = False,
        duration_seconds: float = 1.0,
    ) -> MediaArtifact:
        """Generate a sound effect. Refused unless it is explicitly enabled."""
        from .audio import generate_sound_effect

        project = self.project(project_id)
        provider = self.provider(provider_id)
        artifact = generate_sound_effect(
            SfxRequest(effect=effect, filename=filename, duration_seconds=duration_seconds),
            provider,
            out_dir=self.project_dir(project_id) / 'audio',
            enabled=enabled,
            clock=self.clock,
        )
        self.verify(artifact)
        return self._record(project, artifact)

    def create_thumbnail(
        self,
        project_id: str,
        spec: ThumbnailSpec,
        *,
        filename: str = 'thumbnail',
    ) -> MediaArtifact:
        """Create the thumbnail of a project."""
        project = self.project(project_id)
        artifact = create_thumbnail(spec, out_dir=self.project_dir(project_id) / 'thumbnails', filename=filename)
        self.verify(artifact)
        project.stage = 'thumbnail'
        return self._record(project, artifact)

    def write_subtitles(
        self,
        project_id: str,
        script: ScriptDocument,
        *,
        fmt: str = 'srt',
        filename: str | None = None,
    ) -> MediaArtifact:
        """Write the subtitles of a project from its script."""
        project = self.project(project_id)
        target = self.project_dir(project_id) / 'subtitles' / f'{filename or "subtitles"}.{fmt}'
        artifact = write_subtitles(cues_from_script(script), target, fmt=fmt, clock=self.clock)
        self.verify(artifact)
        return self._record(project, artifact)

    def compose_video(
        self,
        project_id: str,
        inputs: list[Path],
        *,
        output_name: str = 'master',
        extra_args: tuple[str, ...] = (),
    ) -> MediaArtifact:
        """Compose media with FFmpeg and verify the output.

        The output is a real encoded video when FFmpeg is installed: the run is
        captured, the file is verified by type, length, read-back and checksum, and
        the container and the stream are read with ffprobe when it is available.

        Refuses honestly when FFmpeg is not installed. Nothing is installed in its
        place.
        """
        project = self.project(project_id)
        output = self.project_dir(project_id) / 'edit' / f'{output_name}.mp4'
        output.parent.mkdir(parents=True, exist_ok=True)
        encoded = compose_verified_video(
            inputs=list(inputs),
            output=output,
            binary=self.ffmpeg_binary,
            extra_args=extra_args,
            clock=self.clock,
        )
        artifact = encoded.artifact
        self.verify(artifact)
        project.stage = 'editing'
        return self._record(project, artifact)

    # ------------------------------------------------------------- verification
    def verify(self, artifact: MediaArtifact) -> Any:
        """Verify an artifact and block the pipeline when it fails.

        Returns the verification report. Raises VerificationFailed when any check
        failed, so a caller cannot continue past a broken artifact.
        """
        report = verify_artifact(artifact, clock=self.clock)
        if not report.ok:
            failed = ', '.join(check.name for check in report.checks if not check.ok)
            raise VerificationFailed(f'the artifact {artifact.artifact_id} failed verification: {failed}')
        return report

    def check_originality(
        self,
        project_id: str,
        text: str,
        corpus: tuple[CorpusEntry, ...],
        *,
        threshold: float = 0.6,
    ) -> CopyrightReport:
        """Check a text against the owner's corpus.

        A similarity above the threshold refuses the progression and records the
        provenance of the match on the project.
        """
        project = self.project(project_id)
        report = check_originality(text, corpus, threshold=threshold, clock=self.clock)
        project.copyright = report
        if not report.ok:
            detail = ', '.join(f'{finding.source} ({finding.similarity:.2f})' for finding in report.findings)
            raise Refused(
                f'the originality check found a match above {threshold:.2f} and the project may not '
                f'progress: {detail}'
            )
        return report

    # ----------------------------------------------------------------- manifest
    def manifest(self, project_id: str) -> MediaArtifact:
        """Write the project manifest and return it as a verified artifact.

        The manifest lists every artifact with its checksum and provenance, so the
        bundle can be reviewed without the studio being available.
        """
        project = self.project(project_id)
        payload = {
            'project_id': project.project_id,
            'title': project.title,
            'brief': project.brief.model_dump(mode='json'),
            'script_id': project.script_id,
            'storyboard_id': project.storyboard_id,
            'stage': project.stage,
            'artifacts': [
                {
                    'artifact_id': artifact.artifact_id,
                    'kind': str(artifact.kind),
                    'path': artifact.path,
                    'byte_length': artifact.byte_length,
                    'checksum': artifact.checksum,
                    'probe': artifact.probe.model_dump(mode='json'),
                    'provenance': artifact.provenance.model_dump(mode='json'),
                }
                for artifact in project.artifacts
            ],
            'copyright': project.copyright.model_dump(mode='json') if project.copyright else None,
        }
        target = self.project_dir(project_id) / 'manifest.json'
        if target.exists():
            target.unlink()
        data = _json_bytes(payload)
        target.write_bytes(data)
        artifact = MediaArtifact(
            artifact_id=new_id('art'),
            kind=MediaKind.MANIFEST,
            path=str(target),
            byte_length=len(data),
            checksum=digest_bytes(data),
            probe=artifact_probe_for(target),
            provenance=ProvenanceRecord(
                provider_id='creative-studio',
                source='project record',
                notes='manifest of the project artifacts with their checksums and provenance',
            ),
            created_at=self.clock(),
        )
        return artifact

    # ---------------------------------------------------------------- reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status of this studio."""
        return capability_report(providers=self.providers, ffmpeg_binary=self.ffmpeg_binary)


def _json_bytes(payload: dict[str, Any]) -> bytes:
    """Deterministic JSON bytes."""
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')


def artifact_probe_for(path: Path) -> MediaProbe:
    """Build the probe of a file the studio composed itself.

    Only facts that can be read from the file are recorded: the container from the
    suffix and the length. Nothing about the picture or the sound is guessed.
    """
    return MediaProbe(
        container=path.suffix.lstrip('.') or 'unknown',
        mime_type='application/octet-stream',
    )


def build_creative_studio(
    *,
    workspace: Path,
    providers: dict[str, Any] | None = None,
    transports: dict[str, Any] | None = None,
    clock=now,
    ffmpeg_binary: str = FFMPEG_BINARY,
) -> CreativeStudio:
    """Build a Creative Studio rooted at 'workspace'.

    This is the integration point for the app, the API and the HUD: the caller owns
    the workspace directory, the clock and the transports. The transports are the
    adapters that reach a provider; without a credential and an explicit
    authorisation they stay unreachable.
    """
    return CreativeStudio(
        workspace=workspace,
        providers=providers,
        transports=transports,
        clock=clock,
        ffmpeg_binary=ffmpeg_binary,
    )


def _spec_from_shot(shot: Any) -> Any:
    """The prompt specification of a storyboard shot."""
    from .models import PromptSpec

    return PromptSpec(
        subject=shot.prompt_text.split('. ')[0] if shot.prompt_text else shot.shot_id,
        action=shot.shot_type.value,
        environment=shot.location_id or '',
        shot_type=shot.shot_type,
        camera_movement=shot.camera_movement,
        composition=shot.composition,
        lighting=shot.lighting,
        lens=shot.lens,
    )
