"""The FFmpeg integration detects, refuses honestly and builds safe argument lists."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from jarvis.core.errors import DeadlineExceeded, Refused, ToolFailed, ValidationFailed
from jarvis.creative.ffmpeg import (
    ALLOWED_EXTRA_FLAGS,
    build_ffmpeg_command,
    compose_video,
    detect_ffmpeg,
    detect_ffprobe,
    run_ffmpeg,
)

#: The characters that would matter if a command were ever turned into a shell string.
SHELL_CHARACTERS = (';', '|', '&', '$', chr(96), '>', '<', '\n')


def test_a_missing_binary_is_reported_honestly():
    status = detect_ffmpeg('definitely-not-a-real-binary-xyz')
    assert status.available is False
    assert status.path is None
    assert 'nothing was installed' in status.detail


def test_the_probe_binary_is_detected_the_same_way():
    status = detect_ffprobe('definitely-not-a-real-binary-xyz')
    assert status.available is False


def test_the_command_is_a_plain_argument_list(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    output = tmp_path / 'out.mp4'
    argv = build_ffmpeg_command(inputs=[source], output=output, extra_args=('-c:v', 'libx264'))
    assert argv[0] == 'ffmpeg'
    assert argv[-1] == str(output)
    assert str(source) in argv
    assert '-i' in argv
    assert isinstance(argv, list)
    assert all(isinstance(item, str) for item in argv)


def test_the_command_never_overwrites(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    argv = build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4')
    assert '-n' in argv
    assert '-y' not in argv


def test_the_command_holds_no_shell_metacharacters(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    argv = build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4')
    assert not any(character in item for item in argv for character in SHELL_CHARACTERS)


def test_a_flag_outside_the_allow_list_is_refused(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4', extra_args=('-y',))
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4', extra_args=('-filter_complex',))


def test_a_value_that_looks_like_a_flag_is_refused(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(
            inputs=[source],
            output=tmp_path / 'out.mp4',
            extra_args=('-metadata', '-title=injected'),
        )


def test_a_relative_path_is_refused(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[source], output=Path('relative.mp4'))
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4', extra_args=('-t', '-5'))


def test_a_missing_input_is_refused(tmp_path):
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[tmp_path / 'nope.mp4'], output=tmp_path / 'out.mp4')


def test_an_empty_input_list_is_refused(tmp_path):
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[], output=tmp_path / 'out.mp4')


def test_a_binary_name_that_is_a_path_is_refused(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4', binary='/usr/bin/ffmpeg')


def test_the_allow_list_only_holds_known_flags():
    assert '-y' not in ALLOWED_EXTRA_FLAGS
    assert '-i' not in ALLOWED_EXTRA_FLAGS
    assert '-c:v' in ALLOWED_EXTRA_FLAGS


def test_composing_refuses_honestly_when_ffmpeg_is_absent(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    with pytest.raises(Refused):
        compose_video(
            inputs=[source],
            output=tmp_path / 'out.mp4',
            binary='definitely-not-a-real-binary-xyz',
        )
    assert not (tmp_path / 'out.mp4').exists()


def test_a_failing_command_raises_a_tool_failure():
    with pytest.raises(ToolFailed):
        run_ffmpeg([sys.executable, '-c', 'raise SystemExit(3)'])


def test_a_command_that_overruns_its_deadline_is_refused():
    with pytest.raises(DeadlineExceeded):
        run_ffmpeg([sys.executable, '-c', 'import time; time.sleep(5)'], timeout=0.2)


def test_an_empty_command_is_refused():
    with pytest.raises(ValidationFailed):
        run_ffmpeg([])


def test_recovery_a_valid_command_is_accepted_after_a_refusal(tmp_path):
    source = tmp_path / 'in.mp4'
    source.write_bytes(b'x')
    with pytest.raises(ValidationFailed):
        build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4', extra_args=('-y',))
    argv = build_ffmpeg_command(inputs=[source], output=tmp_path / 'out.mp4', extra_args=('-c:v', 'libx264'))
    assert argv[-1] == str(tmp_path / 'out.mp4')


def test_ffmpeg_is_used_only_when_it_is_already_installed():
    status = detect_ffmpeg('ffmpeg')
    if not status.available:
        assert status.detail
        return
    result = run_ffmpeg([status.path or 'ffmpeg', '-version'], timeout=30)
    assert result.exit_code == 0
    assert 'ffmpeg' in result.stdout.lower()
