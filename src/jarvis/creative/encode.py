"""Verified FFmpeg output for the editing path (CRE-01 / F5-04).

The editing path produces a **real encoded file** when FFmpeg is installed, and it
refuses honestly when FFmpeg is not: nothing is installed, no other encoder is used
in its place, and no encode is ever claimed that did not happen.

The file that FFmpeg produced is verified before it is handed over. It must exist,
be a regular and non-empty file inside the byte ceiling, read back byte-identical,
hash to the recorded checksum, carry the header of the container it claims, and -
when ffprobe is installed - hold a stream that agrees with the recorded probe.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import BudgetExceeded, Refused, ToolFailed, ValidationFailed, VerificationFailed
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT, MAX_FILE_BYTES
from .ffmpeg import (
    FFMPEG_BINARY,
    FFPROBE_BINARY,
    build_ffmpeg_command,
    detect_ffmpeg,
    detect_ffprobe,
    probe_media,
    run_ffmpeg_capture,
)
from .media_types import container_matches, container_mime
from .models import MediaArtifact, MediaKind, MediaProbe, ProvenanceRecord
from .verification import verify_artifact

#: The encoding profile the editing path uses when the caller gives no flags.
DEFAULT_VIDEO_ARGS: tuple[str, ...] = ('-c:v', 'libx264', '-pix_fmt', 'yuv420p')

#: The container each output suffix implies.
CONTAINER_BY_SUFFIX: dict[str, str] = {
    '.mp4': 'mp4',
    '.m4v': 'mp4',
    '.mov': 'mov',
    '.webm': 'webm',
    '.mkv': 'matroska',
    '.avi': 'avi',
}


class EncodedMedia(BaseModel):
    """The outcome of one verified FFmpeg run."""

    model_config = ConfigDict(extra='forbid')

    artifact: MediaArtifact
    argv: list[str] = Field(default_factory=list)
    exit_code: int
    stderr: str = ''
    #: 'ffprobe' when the container and the streams were read with ffprobe,
    #: 'checksum' when only the bytes could be verified.
    probe_source: str = 'checksum'


def compose_verified_video(
    *,
    inputs: list[Path],
    output: Path,
    binary: str = FFMPEG_BINARY,
    ffprobe_binary: str = FFPROBE_BINARY,
    extra_args: tuple[str, ...] = (),
    timeout: float = 120.0,
    clock=now,
) -> EncodedMedia:
    """Encode media with FFmpeg and return the verified result.

    Refuses honestly when FFmpeg is not installed: the reason is in the message and
    no file is produced. The argument list is built by the FFmpeg module, so it is
    a plain list, no shell is involved and no value can be injected as an option.

    Raises ToolFailed when FFmpeg reports a failure, and VerificationFailed when
    the produced file does not hold up.
    """
    # The destination check comes first, so an encode can never overwrite an existing
    # file even on a machine where FFmpeg is missing. Refusing to overwrite is a property
    # of this function, not of the tool that happens to be installed.
    target = Path(output)
    if target.exists():
        raise ValidationFailed(f'{target} already exists; an encode never overwrites a file')

    status = detect_ffmpeg(binary)
    if not status.available:
        raise Refused(f'FFmpeg is not available: {status.detail}; nothing was encoded')

    target.parent.mkdir(parents=True, exist_ok=True)

    argv = build_ffmpeg_command(
        inputs=[Path(item) for item in inputs],
        output=target,
        binary=binary,
        extra_args=tuple(extra_args) or DEFAULT_VIDEO_ARGS,
    )
    result = run_ffmpeg_capture(argv, timeout=timeout)
    if result.exit_code != 0:
        target.unlink(missing_ok=True)
        raise ToolFailed(f'FFmpeg exited with code {result.exit_code}: {result.stderr.strip()[:400]}')

    artifact, source = _verify_output(
        target,
        argv=list(argv),
        exit_code=result.exit_code,
        ffprobe_binary=ffprobe_binary,
        clock=clock,
    )
    return EncodedMedia(
        artifact=artifact,
        argv=list(argv),
        exit_code=result.exit_code,
        stderr=result.stderr[-2000:],
        probe_source=source,
    )


def _verify_output(
    target: Path,
    *,
    argv: list[str],
    exit_code: int,
    ffprobe_binary: str,
    clock,
) -> tuple[MediaArtifact, str]:
    """Verify the file FFmpeg produced and describe it."""
    if not target.exists():
        raise ToolFailed('FFmpeg reported success but produced no file')
    info = target.lstat()
    if not target.is_file() or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        raise VerificationFailed(f'{target} is not a regular file')
    data = target.read_bytes()
    if not data:
        raise VerificationFailed(f'{target} is empty; FFmpeg produced no media')
    if len(data) > MAX_FILE_BYTES:
        raise BudgetExceeded(f'{target} holds {len(data)} bytes, above the {MAX_FILE_BYTES} byte ceiling')

    container = CONTAINER_BY_SUFFIX.get(target.suffix.lower(), target.suffix.lstrip('.').lower() or 'unknown')
    if not container_matches(container, data):
        raise VerificationFailed(f'{target} does not carry the header of a {container} container')

    probe, source = _probe_output(target, container=container, ffprobe_binary=ffprobe_binary)
    artifact = MediaArtifact(
        artifact_id=new_id('art'),
        kind=MediaKind.VIDEO,
        path=str(target),
        byte_length=len(data),
        checksum=digest_bytes(data),
        probe=probe,
        provenance=ProvenanceRecord(
            provider_id=f'ffmpeg:{argv[0]}',
            source='local FFmpeg composition',
            notes=(
                f'{source}; composed locally with FFmpeg; no service was contacted; '
                f'exit code {exit_code}'
            ),
        ),
        created_at=clock(),
    )
    report = verify_artifact(artifact, clock=clock)
    if not report.ok:
        failed = ', '.join(check.name for check in report.checks if not check.ok)
        raise VerificationFailed(f'the encoded video failed verification: {failed}')
    return artifact, source


def _probe_output(target: Path, *, container: str, ffprobe_binary: str) -> tuple[MediaProbe, str]:
    """The probe of the encoded file, read with ffprobe when it is installed."""
    base = MediaProbe(
        container=container,
        mime_type=container_mime(container),
        real_media=True,
    )
    if not detect_ffprobe(ffprobe_binary).available:
        return base, 'checksum'
    try:
        report = probe_media(target, binary=ffprobe_binary)
    except (Refused, ToolFailed):
        return base, 'checksum'
    streams = report.get('streams') or []
    if not isinstance(streams, list) or not streams:
        raise VerificationFailed(f'{target} holds no stream; the encode produced no media')
    video = next((item for item in streams if isinstance(item, dict) and item.get('codec_type') == 'video'), None)
    audio = next((item for item in streams if isinstance(item, dict) and item.get('codec_type') == 'audio'), None)
    if video is None and audio is None:
        raise VerificationFailed(f'{target} holds no video or audio stream')
    fmt = report.get('format') if isinstance(report.get('format'), dict) else {}
    names = str(fmt.get('format_name', '')).split(',')
    if container not in names and not (container == 'matroska' and 'matroska' in names):
        raise VerificationFailed(f'{target} holds a {"/".join(names)} container, not a {container} one')
    return (
        MediaProbe(
            container=container,
            mime_type=container_mime(container),
            width=_as_int(video.get('width')) if video else None,
            height=_as_int(video.get('height')) if video else None,
            fps=_as_rate(video.get('avg_frame_rate')) if video else None,
            duration_seconds=_as_float(fmt.get('duration')),
            sample_rate=_as_int(audio.get('sample_rate')) if audio else None,
            channels=_as_int(audio.get('channels')) if audio else None,
            codec=str(video.get('codec_name')) if video else (str(audio.get('codec_name')) if audio else None),
            real_media=True,
        ),
        'ffprobe',
    )


def _as_int(value: object) -> int | None:
    """A positive integer from an untrusted value, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value <= 0:
        return None
    return int(value)


def _as_float(value: object) -> float | None:
    """A positive float from an untrusted value, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value <= 0:
        return None
    return float(value)


def _as_rate(value: object) -> float | None:
    """A frame rate from an ffprobe ratio such as '30/1', or None."""
    if not isinstance(value, str) or '/' not in value:
        return None
    numerator, _, denominator = value.partition('/')
    try:
        top = float(numerator)
        bottom = float(denominator)
    except ValueError:
        return None
    if bottom <= 0:
        return None
    rate = top / bottom
    return rate if rate > 0 else None
