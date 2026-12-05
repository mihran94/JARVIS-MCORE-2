"""FFmpeg editing integration (CRE-01 / F5-04).

Three rules shape this module:

* **Detect, never install.** If FFmpeg is not on PATH the studio says so and refuses.
  Nothing is downloaded, no package manager is called and no substitute is used.
* **No shell, ever.** A command is a list of arguments that is executed directly.
  No value is ever interpolated into a command string.
* **Bounded arguments.** Only an allow-list of FFmpeg flags may be passed, and a value
  that starts with a dash is refused, so an option can never be injected through a
  path or a metadata field.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import DeadlineExceeded, Refused, ToolFailed, ValidationFailed
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT

#: The binary the studio looks for.
FFMPEG_BINARY = 'ffmpeg'

#: The companion binary used for media probing.
FFPROBE_BINARY = 'ffprobe'

#: The only flags a caller may add to a command.
ALLOWED_EXTRA_FLAGS: frozenset[str] = frozenset(
    {
        '-r',
        '-t',
        '-ss',
        '-vf',
        '-af',
        '-c:v',
        '-c:a',
        '-b:v',
        '-b:a',
        '-pix_fmt',
        '-ar',
        '-ac',
        '-metadata',
        '-map',
        '-filter_complex',
        '-shortest',
        '-loop',
        '-framerate',
        '-preset',
        '-crf',
        '-movflags',
    }
)


#: The allow-listed flags that take no value.
BOOLEAN_FLAGS: frozenset[str] = frozenset({'-shortest'})


class FfmpegStatus(BaseModel):
    """Whether FFmpeg is present, and where."""

    model_config = ConfigDict(extra='forbid')

    binary: str
    available: bool
    path: str | None = None
    version: str | None = None
    detail: str = ''


class FfmpegResult(BaseModel):
    """The outcome of one FFmpeg run."""

    model_config = ConfigDict(extra='forbid')

    argv: list[str] = Field(default_factory=list)
    exit_code: int
    stdout: str = ''
    stderr: str = ''
    timed_out: bool = False


def _probe_version(path: str) -> str | None:
    """Read the first line of 'ffmpeg -version'. Never raises."""
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [path, '-version'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    first = (completed.stdout or '').splitlines()
    return first[0].strip() if first else None


def detect_ffmpeg(binary: str = FFMPEG_BINARY) -> FfmpegStatus:
    """Report whether FFmpeg is available.

    Never installs anything and never raises: an absent binary is a status, not an
    error, so the capability report can tell the truth.
    """
    if not binary or '/' in binary or '\\' in binary or binary.startswith('-'):
        return FfmpegStatus(
            binary=binary,
            available=False,
            detail='the binary name is not a plain executable name',
        )
    path = shutil.which(binary)
    if not path:
        return FfmpegStatus(
            binary=binary,
            available=False,
            detail=f'{binary} was not found on PATH; nothing was installed and no substitute was used',
        )
    return FfmpegStatus(
        binary=binary,
        available=True,
        path=path,
        version=_probe_version(path),
        detail=f'{binary} is available at {path}',
    )


def detect_ffprobe(binary: str = FFPROBE_BINARY) -> FfmpegStatus:
    """Report whether ffprobe is available."""
    return detect_ffmpeg(binary)


def _safe_path(value: Path, *, label: str) -> str:
    """Return an absolute path argument that FFmpeg cannot mistake for a flag."""
    text = str(value)
    if not text.startswith('/') and not (len(text) > 2 and text[1] == ':'):
        raise ValidationFailed(f'{label} must be an absolute path; got {text!r}')
    if text.startswith('-'):
        raise ValidationFailed(f'{label} may not start with a dash; got {text!r}')
    return text


def build_ffmpeg_command(
    *,
    inputs: list[Path],
    output: Path,
    binary: str = FFMPEG_BINARY,
    extra_args: tuple[str, ...] = (),
) -> list[str]:
    """Build a safe FFmpeg argument list.

    The list is executed directly with no shell involved. Inputs must exist as regular
    files, the output must be an absolute path, and only allow-listed flags may be
    added. A flag value that starts with a dash is refused so that it cannot turn
    into an option.

    Raises ValidationFailed for any unsafe argument.
    """
    if not inputs:
        raise ValidationFailed('at least one input file is required')
    if not binary or binary.startswith('-') or '/' in binary or '\\' in binary:
        raise ValidationFailed(f'the binary name must be a plain executable name; got {binary!r}')

    index = 0
    while index < len(extra_args):
        flag = extra_args[index]
        if flag not in ALLOWED_EXTRA_FLAGS:
            allowed = ', '.join(sorted(ALLOWED_EXTRA_FLAGS))
            raise ValidationFailed(f'the FFmpeg flag {flag!r} is not allowed; allowed flags are: {allowed}')
        if flag in BOOLEAN_FLAGS:
            index += 1
            continue
        if index + 1 >= len(extra_args):
            raise ValidationFailed(f'the FFmpeg flag {flag!r} needs a value')
        value = extra_args[index + 1]
        if value.startswith('-'):
            raise ValidationFailed(f'the FFmpeg value {value!r} may not start with a dash')
        index += 2

    command: list[str] = [binary, '-hide_banner', '-nostdin', '-n']
    for source in inputs:
        path = Path(source)
        if not path.exists():
            raise ValidationFailed(f'the input {path} does not exist')
        info = path.lstat()
        if not path.is_file() or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValidationFailed(f'the input {path} is not a regular file')
        command += ['-i', _safe_path(path, label='input path')]

    command += list(extra_args)
    command.append(_safe_path(Path(output), label='output path'))
    return command


def run_ffmpeg_capture(
    argv: list[str],
    *,
    timeout: float = 120.0,
    cwd: Path | None = None,
) -> FfmpegResult:
    """Run an FFmpeg argument list and report what happened, whatever the exit code.

    A failed run is not an exception here: the caller is given the exit code and
    the captured stderr, so it can decide what the failure means and refuse
    honestly. Only a run that could not start, or that overran its deadline, raises.
    """
    if not argv:
        raise ValidationFailed('an empty command cannot be run')
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            argv,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            cwd=str(cwd) if cwd else None,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DeadlineExceeded(f'FFmpeg did not finish within {timeout} seconds') from exc
    except OSError as exc:
        raise ToolFailed(f'FFmpeg could not be started: {exc}') from exc

    return FfmpegResult(
        argv=list(argv),
        exit_code=completed.returncode,
        stdout=(completed.stdout or '')[-8000:],
        stderr=(completed.stderr or '')[-8000:],
    )


def run_ffmpeg(
    argv: list[str],
    *,
    timeout: float = 120.0,
    cwd: Path | None = None,
) -> FfmpegResult:
    """Run an FFmpeg argument list directly, with no shell.

    Raises DeadlineExceeded when the run exceeds the timeout and ToolFailed when
    FFmpeg reports a failure.
    """
    result = run_ffmpeg_capture(argv, timeout=timeout, cwd=cwd)
    if result.exit_code != 0:
        raise ToolFailed(f'FFmpeg exited with code {result.exit_code}: {result.stderr.strip()[:400]}')
    return result


def compose_video(
    *,
    inputs: list[Path],
    output: Path,
    binary: str = FFMPEG_BINARY,
    extra_args: tuple[str, ...] = (),
    timeout: float = 120.0,
) -> FfmpegResult:
    """Compose media into a new file with FFmpeg.

    Refuses honestly when FFmpeg is not installed: nothing is installed and no other
    encoder is used in its place.
    """
    status = detect_ffmpeg(binary)
    if not status.available:
        raise Refused(f'FFmpeg is not available: {status.detail}')
    argv = build_ffmpeg_command(inputs=inputs, output=output, binary=binary, extra_args=extra_args)
    return run_ffmpeg(argv, timeout=timeout)


def probe_media(path: Path, *, binary: str = FFPROBE_BINARY, timeout: float = 60.0) -> dict[str, object]:
    """Read the technical metadata of a media file with ffprobe.

    Refuses when ffprobe is not installed. The returned dictionary is the raw ffprobe
    JSON, so no metadata is invented here.
    """
    status = detect_ffprobe(binary)
    if not status.available:
        raise Refused(f'ffprobe is not available: {status.detail}')
    argv = [
        status.path or binary,
        '-v',
        'error',
        '-print_format',
        'json',
        '-show_format',
        '-show_streams',
        _safe_path(Path(path), label='media path'),
    ]
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            argv,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DeadlineExceeded(f'ffprobe did not finish within {timeout} seconds') from exc
    except OSError as exc:
        raise ToolFailed(f'ffprobe could not be started: {exc}') from exc
    if completed.returncode != 0:
        raise ToolFailed(f'ffprobe exited with code {completed.returncode}: {(completed.stderr or "").strip()[:400]}')
    import json

    try:
        return json.loads(completed.stdout or '{}')
    except ValueError as exc:
        raise ToolFailed('ffprobe returned output that is not JSON') from exc
