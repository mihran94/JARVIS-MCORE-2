"""Media metadata and artifact verification (CRE-01 / F5-04).

A verification report is the evidence that an artifact is what it claims to be: the
right type, the right length, the right checksum, and a header that agrees with the
recorded probe metadata. A failed verification blocks the pipeline: the caller raises
jarvis.core.errors.VerificationFailed instead of moving on.
"""

from __future__ import annotations

from pathlib import Path

from ..core.clock import now
from ..core.hashing import digest_bytes
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT
from .media_types import EBML_MAGIC, ISO_BMFF_BRAND, read_jpeg_size, sniff_container
from .models import MediaArtifact, MediaKind, MediaProbe, VerificationCheck, VerificationReport
from .png import PNG_SIGNATURE, read_png_size
from .providers import VIDEO_MAGIC
from .wav import read_wav_header


def _check(name: str, ok: bool, detail: str) -> VerificationCheck:
    return VerificationCheck(name=name, ok=ok, detail=detail)


def _image_checks(probe: MediaProbe, data: bytes) -> list[VerificationCheck]:
    """Checks that tie an image file to its recorded probe metadata."""
    if data.startswith(PNG_SIGNATURE):
        try:
            width, height = read_png_size(data)
        except ValueError as exc:
            return [_check('png_header', False, str(exc))]
        expected = (probe.width, probe.height)
        actual = (width, height)
        return [
            _check('png_header', True, f'a valid PNG of {width}x{height} pixels'),
            _check(
                'png_dimensions',
                expected == actual or expected == (None, None),
                f'the file is {width}x{height} and the probe records {probe.width}x{probe.height}',
            ),
        ]
    if data[:3] == b'\xff\xd8\xff':
        size = read_jpeg_size(data)
        complete = size is not None and data[-2:] == b'\xff\xd9'
        checks = [
            _check(
                'jpeg_header',
                complete,
                'a valid JPEG stream' if complete else 'the JPEG stream carries no complete frame',
            )
        ]
        if size is not None:
            expected = (probe.width, probe.height)
            checks.append(
                _check(
                    'jpeg_dimensions',
                    expected == size or expected == (None, None),
                    f'the file is {size[0]}x{size[1]} and the probe records {probe.width}x{probe.height}',
                )
            )
        return checks
    name = 'png_header' if probe.container == 'png' else 'image_header'
    return [_check(name, False, 'the file is neither a PNG nor a JPEG image')]


def _video_checks(probe: MediaProbe, data: bytes) -> list[VerificationCheck]:
    """Checks that the bytes carry the header of the container they claim."""
    container = probe.container
    if container == 'jarvis_fixture':
        ok = data.startswith(VIDEO_MAGIC)
        return [
            _check(
                'video_container',
                ok,
                'the fixture container header is present' if ok else 'the fixture container header is missing',
            )
        ]
    if container in ('mp4', 'm4v', 'mov'):
        ok = len(data) >= 12 and data[4:8] == ISO_BMFF_BRAND
        detail = 'the ISO base media file header is present' if ok else 'the ISO base media file header is missing'
        return [_check('video_container', ok, detail)]
    if container in ('webm', 'matroska', 'mkv'):
        ok = data.startswith(EBML_MAGIC)
        detail = 'the EBML header is present' if ok else 'the EBML header is missing'
        return [_check('video_container', ok, detail)]
    if container == 'avi':
        ok = data[:4] == b'RIFF' and data[8:12] == b'AVI '
        detail = 'the AVI header is present' if ok else 'the AVI header is missing'
        return [_check('video_container', ok, detail)]
    if container == 'gif':
        ok = data[:6] in (b'GIF87a', b'GIF89a')
        detail = 'the GIF header is present' if ok else 'the GIF header is missing'
        return [_check('video_container', ok, detail)]
    return [_check('video_container', False, f'no verifier exists for the container {container!r}')]


def _format_checks(artifact: MediaArtifact, data: bytes) -> list[VerificationCheck]:
    """Checks that tie the bytes on disk to the recorded probe metadata."""
    probe = artifact.probe
    if artifact.kind in (MediaKind.IMAGE, MediaKind.THUMBNAIL):
        return _image_checks(probe, data)
    if artifact.kind is MediaKind.AUDIO:
        container = sniff_container(data)
        if container == 'wav':
            try:
                header = read_wav_header(data)
            except ValueError as exc:
                return [_check('wav_header', False, str(exc))]
            ok = probe.sample_rate is None or header['sample_rate'] == probe.sample_rate
            return [
                _check('wav_header', True, f'a valid RIFF/WAVE stream at {header["sample_rate"]} Hz'),
                _check(
                    'wav_sample_rate',
                    ok,
                    f'the file is {header["sample_rate"]} Hz and the probe records {probe.sample_rate} Hz',
                ),
            ]
        if container in ('mp3', 'ogg', 'flac'):
            return [_check('audio_container', True, f'a valid {container} audio stream')]
        return [_check('audio_container', False, 'the file is not a recognised audio stream')]
    if artifact.kind is MediaKind.VIDEO:
        return _video_checks(probe, data)
    if artifact.kind is MediaKind.SUBTITLE:
        try:
            text = data.decode('utf-8')
        except UnicodeDecodeError as exc:
            return [_check('subtitle_text', False, f'the subtitle file is not valid UTF-8: {exc}')]
        ok = text.startswith('WEBVTT') if probe.container == 'vtt' else '-->' in text
        return [_check('subtitle_text', ok, f'the subtitle file is a {probe.container} stream')]
    return [_check('format', True, f'no format-specific check exists for {artifact.kind}')]


def verify_artifact(
    artifact: MediaArtifact,
    *,
    expected_checksum: str | None = None,
    expected_length: int | None = None,
    clock=now,
) -> VerificationReport:
    """Verify one artifact on disk.

    Every check is recorded, including the ones that pass, so the report is evidence
    rather than a verdict. The report's 'ok' is true only when every check passed.
    """
    checks: list[VerificationCheck] = []
    path = Path(artifact.path)

    if not path.exists():
        checks.append(_check('file_exists', False, f'{path} does not exist'))
        return VerificationReport(artifact_id=artifact.artifact_id, ok=False, checks=tuple(checks), observed_at=clock())

    checks.append(_check('file_exists', True, f'{path} exists'))

    info = path.lstat()
    regular = path.is_file() and not getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT
    checks.append(_check('regular_file', regular, 'a regular, non-reparse file' if regular else 'not a regular file'))
    if not regular:
        return VerificationReport(artifact_id=artifact.artifact_id, ok=False, checks=tuple(checks), observed_at=clock())

    data = path.read_bytes()
    actual_checksum = digest_bytes(data)
    actual_length = len(data)

    length_ok = actual_length == artifact.byte_length
    checks.append(
        _check(
            'length_matches',
            length_ok,
            f'the file holds {actual_length} bytes and the artifact records {artifact.byte_length}',
        )
    )

    checksum_ok = actual_checksum == artifact.checksum
    checks.append(
        _check(
            'checksum_matches',
            checksum_ok,
            f'the file hashes to {actual_checksum[:12]} and the artifact records {artifact.checksum[:12]}',
        )
    )

    if expected_checksum is not None:
        expected_ok = actual_checksum == expected_checksum
        checks.append(
            _check(
                'expected_checksum',
                expected_ok,
                f'the file matches the expected checksum {expected_checksum[:12]}'
                if expected_ok
                else f'the file does not match the expected checksum {expected_checksum[:12]}',
            )
        )
    if expected_length is not None:
        expected_length_ok = actual_length == expected_length
        checks.append(
            _check(
                'expected_length',
                expected_length_ok,
                f'the file holds the expected {expected_length} bytes'
                if expected_length_ok
                else f'the file holds {actual_length} bytes, not the expected {expected_length}',
            )
        )

    probe = artifact.probe
    if probe.duration_seconds is not None:
        duration_ok = probe.duration_seconds > 0
        checks.append(
            _check(
                'probe_duration',
                duration_ok,
                f'the probe records a duration of {probe.duration_seconds} seconds',
            )
        )

    checks.extend(_format_checks(artifact, data))

    return VerificationReport(
        artifact_id=artifact.artifact_id,
        ok=all(check.ok for check in checks),
        checks=tuple(checks),
        checksum=actual_checksum,
        byte_length=actual_length,
        observed_at=clock(),
    )


def verify_artifacts(
    artifacts: tuple[MediaArtifact, ...],
    *,
    clock=now,
) -> tuple[VerificationReport, ...]:
    """Verify a set of artifacts and return one report for each."""
    return tuple(verify_artifact(artifact, clock=clock) for artifact in artifacts)
