"""The editing path produces a real encoded video - and refuses honestly when it cannot.

The two halves of this file are deliberately symmetric: when FFmpeg is installed the
test encodes a real file and verifies it, and when it is not the test proves the
refusal is honest. Both outcomes are decided by what is on the machine, and neither
depends on the wall clock.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import Refused, ToolFailed, ValidationFailed
from jarvis.core.hashing import digest_bytes
from jarvis.creative.encode import EncodedMedia, compose_verified_video
from jarvis.creative.ffmpeg import FFMPEG_BINARY, detect_ffmpeg, detect_ffprobe
from jarvis.creative.models import MediaKind
from jarvis.creative.png import encode_png
from jarvis.creative.studio import build_creative_studio
from jarvis.creative.verification import verify_artifact

#: A binary name that is not on any machine.
ABSENT_BINARY = 'definitely-not-a-real-binary-xyz'

#: The characters that would matter if a command were ever turned into a shell string.
SHELL_CHARACTERS = (';', '|', '&', '$', chr(96), '>', '<', '\n')


def fixed_clock() -> float:
    return 1_700_000_000.0


def png_input(tmp_path: Path, name: str = 'frame.png', width: int = 64, height: int = 48) -> Path:
    """A real PNG on disk, ready to be encoded."""
    pixels = bytes([(index * 7) % 256 for index in range(width * height * 3)])
    source = tmp_path / name
    source.write_bytes(encode_png(width, height, pixels))
    return source


def ffmpeg_available() -> bool:
    return detect_ffmpeg(FFMPEG_BINARY).available


def test_a_real_mp4_is_produced_and_verified(tmp_path):
    if not ffmpeg_available():
        pytest.skip('FFmpeg is not installed on this machine')
    source = png_input(tmp_path)
    output = tmp_path / 'edit' / 'master.mp4'
    encoded = compose_verified_video(
        inputs=[source],
        output=output,
        binary=FFMPEG_BINARY,
        clock=fixed_clock,
    )
    assert isinstance(encoded, EncodedMedia)
    assert encoded.exit_code == 0
    assert output.exists()
    data = output.read_bytes()
    assert data
    assert len(data) == encoded.artifact.byte_length
    assert encoded.artifact.checksum == digest_bytes(data)
    assert encoded.artifact.kind is MediaKind.VIDEO
    assert encoded.artifact.probe.container == 'mp4'
    assert encoded.artifact.probe.real_media is True
    assert encoded.argv[0] == FFMPEG_BINARY
    assert encoded.argv[-1] == str(output)
    report = verify_artifact(encoded.artifact, clock=fixed_clock)
    assert report.ok is True
    assert all(check.ok for check in report.checks)


def test_the_probe_reports_the_container_and_the_stream(tmp_path):
    if not ffmpeg_available():
        pytest.skip('FFmpeg is not installed on this machine')
    source = png_input(tmp_path, width=96, height=64)
    output = tmp_path / 'edit' / 'master.mp4'
    encoded = compose_verified_video(inputs=[source], output=output, binary=FFMPEG_BINARY, clock=fixed_clock)
    if detect_ffprobe().available:
        assert encoded.probe_source == 'ffprobe'
        assert encoded.artifact.probe.codec == 'h264'
        assert encoded.artifact.probe.width == 96
        assert encoded.artifact.probe.height == 64
    else:
        assert encoded.probe_source == 'checksum'
        assert encoded.artifact.probe.container == 'mp4'


def test_the_refusal_is_honest_when_ffmpeg_is_absent(tmp_path):
    source = png_input(tmp_path)
    output = tmp_path / 'edit' / 'master.mp4'
    with pytest.raises(Refused) as caught:
        compose_verified_video(inputs=[source], output=output, binary=ABSENT_BINARY, clock=fixed_clock)
    message = str(caught.value)
    assert 'not available' in message
    assert 'nothing was encoded' in message
    assert not output.exists()


def test_a_missing_binary_is_reported_honestly():
    status = detect_ffmpeg(ABSENT_BINARY)
    assert status.available is False
    assert 'nothing was installed' in status.detail


def test_the_command_is_built_without_a_shell(tmp_path):
    source = png_input(tmp_path)
    output = tmp_path / 'edit' / 'master.mp4'
    if not ffmpeg_available():
        pytest.skip('FFmpeg is not installed on this machine')
    encoded = compose_verified_video(inputs=[source], output=output, binary=FFMPEG_BINARY, clock=fixed_clock)
    assert not any(character in item for item in encoded.argv for character in SHELL_CHARACTERS)
    assert '-y' not in encoded.argv
    assert '-n' in encoded.argv


def test_a_failing_encode_is_refused_and_leaves_nothing_behind(tmp_path):
    if not ffmpeg_available():
        pytest.skip('FFmpeg is not installed on this machine')
    broken = tmp_path / 'not-media.jvid'
    broken.write_bytes(b'JARVISVID1\n{"container": "jarvis_fixture"}\n' + b'0' * 64)
    output = tmp_path / 'edit' / 'master.mp4'
    with pytest.raises(ToolFailed):
        compose_verified_video(inputs=[broken], output=output, binary=FFMPEG_BINARY, clock=fixed_clock)
    assert not output.exists()


def test_an_existing_output_is_never_overwritten(tmp_path):
    source = png_input(tmp_path)
    output = tmp_path / 'edit' / 'master.mp4'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(b'the file that was already there')
    with pytest.raises(ValidationFailed):
        compose_verified_video(inputs=[source], output=output, binary=FFMPEG_BINARY, clock=fixed_clock)
    assert output.read_bytes() == b'the file that was already there'


def test_the_studio_composes_a_real_video(tmp_path):
    if not ffmpeg_available():
        pytest.skip('FFmpeg is not installed on this machine')
    studio = build_creative_studio(workspace=tmp_path / 'studio', clock=fixed_clock)
    project = studio.create_project(_brief())
    source = png_input(tmp_path)
    artifact = studio.compose_video(project.project_id, [source])
    assert artifact.kind is MediaKind.VIDEO
    assert artifact.path.endswith('.mp4')
    assert artifact.probe.container == 'mp4'
    assert artifact.probe.real_media is True
    assert artifact.byte_length > 0
    assert verify_artifact(artifact, clock=fixed_clock).ok is True


def test_the_studio_refuses_honestly_when_ffmpeg_is_absent(tmp_path):
    studio = build_creative_studio(workspace=tmp_path / 'studio', ffmpeg_binary=ABSENT_BINARY, clock=fixed_clock)
    project = studio.create_project(_brief())
    source = png_input(tmp_path)
    with pytest.raises(Refused):
        studio.compose_video(project.project_id, [source])
    assert not list((tmp_path / 'studio').rglob('*.mp4'))


def _brief():
    from jarvis.creative.models import CreativeBrief

    return CreativeBrief(topic='measuring developer time', target_duration_seconds=30.0)
