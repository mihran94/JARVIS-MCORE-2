"""Automatic subtitles (CRE-01 / F5-04).

Cues are derived from the script and the scene timings, so the subtitles always match
the narration that was written. Both SubRip (SRT) and WebVTT are produced, and both
are validated: cues must be ordered, must not overlap, and must carry text.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import ValidationFailed
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from .models import LicenseKind, MediaArtifact, MediaKind, MediaProbe, ProvenanceRecord, ScriptDocument

#: The longest line a subtitle may contain.
MAX_LINE_CHARS = 84

#: The most lines one cue may contain.
MAX_CUE_LINES = 2

#: The longest a single cue may stay on screen.
MAX_CUE_SECONDS = 7.0


class SubtitleCue(BaseModel):
    """One subtitle cue."""

    model_config = ConfigDict(extra='forbid')

    index: int = Field(ge=1)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(gt=0.0)
    text: str = Field(min_length=1)


def _wrap(text: str, *, width: int = MAX_LINE_CHARS) -> list[str]:
    """Wrap a narration into lines of at most 'width' characters."""
    lines: list[str] = []
    current = ''
    for word in text.split():
        candidate = f'{current} {word}'.strip()
        if len(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
    if current:
        lines.append(current)
    return lines


def _chunk_lines(lines: list[str], *, per_cue: int = MAX_CUE_LINES) -> list[str]:
    """Group wrapped lines into cues of at most 'per_cue' lines."""
    return ['\n'.join(lines[index : index + per_cue]) for index in range(0, len(lines), per_cue)]


def cues_from_script(script: ScriptDocument) -> tuple[SubtitleCue, ...]:
    """Build the subtitle cues of a script from its scene narrations and timings.

    Each scene's duration is divided between its cues in proportion to the length of
    the text, so a long line is on screen longer than a short one and the scene
    boundaries still line up with the video.
    """
    cues: list[SubtitleCue] = []
    index = 1
    for scene in script.scenes:
        lines = _wrap(scene.narration)
        chunks = _chunk_lines(lines)
        if not chunks:
            continue
        total_chars = sum(len(chunk) for chunk in chunks) or 1
        cursor = scene.start_seconds
        for chunk in chunks:
            share = scene.duration_seconds * (len(chunk) / total_chars)
            end = round(cursor + share, 3)
            if end - cursor > MAX_CUE_SECONDS:
                end = round(cursor + MAX_CUE_SECONDS, 3)
            cues.append(
                SubtitleCue(index=index, start_seconds=round(cursor, 3), end_seconds=end, text=chunk)
            )
            index += 1
            cursor = end
    return validate_cues(tuple(cues))


def validate_cues(cues: tuple[SubtitleCue, ...]) -> tuple[SubtitleCue, ...]:
    """Check that cues are ordered, non-overlapping and carry text.

    Raises ValidationFailed when a cue is invalid.
    """
    previous_end = 0.0
    for cue in cues:
        if cue.end_seconds <= cue.start_seconds:
            raise ValidationFailed(f'cue {cue.index} ends before it starts')
        if cue.start_seconds < previous_end - 1e-6:
            raise ValidationFailed(f'cue {cue.index} overlaps the previous cue')
        if cue.start_seconds < 0:
            raise ValidationFailed(f'cue {cue.index} starts before the beginning of the video')
        for line in cue.text.splitlines():
            if len(line) > MAX_LINE_CHARS:
                raise ValidationFailed(f'cue {cue.index} has a line of {len(line)} characters')
        previous_end = cue.end_seconds
    return cues


def _timestamp(seconds: float, *, separator: str) -> str:
    """Format a timestamp as HH:MM:SS<separator>mmm."""
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f'{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}'


def render_srt(cues: tuple[SubtitleCue, ...]) -> str:
    """Render cues as SubRip text."""
    validate_cues(cues)
    blocks: list[str] = []
    for cue in cues:
        blocks.append(
            f'{cue.index}\n'
            f'{_timestamp(cue.start_seconds, separator=",")} --> {_timestamp(cue.end_seconds, separator=",")}\n'
            f'{cue.text}\n'
        )
    return '\n'.join(blocks)


def render_vtt(cues: tuple[SubtitleCue, ...]) -> str:
    """Render cues as WebVTT text."""
    validate_cues(cues)
    blocks: list[str] = ['WEBVTT\n']
    for cue in cues:
        blocks.append(
            f'{cue.index}\n'
            f'{_timestamp(cue.start_seconds, separator=".")} --> {_timestamp(cue.end_seconds, separator=".")}\n'
            f'{cue.text}\n'
        )
    return '\n'.join(blocks)


def write_subtitles(
    cues: tuple[SubtitleCue, ...],
    path: Path,
    *,
    fmt: str = 'srt',
    clock=now,
) -> MediaArtifact:
    """Write subtitles to a new file and return the verified artifact.

    Refuses an unknown format and refuses to overwrite an existing file.
    """
    if fmt not in ('srt', 'vtt'):
        raise ValidationFailed(f'the subtitle format must be srt or vtt; got {fmt!r}')
    target = Path(path)
    if target.exists():
        raise ValidationFailed(f'the subtitle file {target} already exists; overwrite is never performed')
    text = render_srt(cues) if fmt == 'srt' else render_vtt(cues)
    data = text.encode('utf-8')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    read_back = target.read_bytes()
    if read_back != data:
        raise ValidationFailed(f'the subtitle file {target} does not read back byte-identical')

    return MediaArtifact(
        artifact_id=new_id('art'),
        kind=MediaKind.SUBTITLE,
        path=str(target),
        byte_length=len(read_back),
        checksum=digest_bytes(read_back),
        probe=MediaProbe(
            container=fmt,
            mime_type='application/x-subrip' if fmt == 'srt' else 'text/vtt',
            duration_seconds=round(cues[-1].end_seconds, 3) if cues else 0.0,
            codec='text',
            real_media=True,
        ),
        provenance=ProvenanceRecord(
            provider_id='subtitle-engine',
            source='script narration and scene timings',
            license=LicenseKind.ORIGINAL,
            notes='generated locally from the studio script; no transcription service was called',
        ),
        created_at=clock(),
    )
