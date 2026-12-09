"""One-window Windows Graphics Capture via JARVIS's own source-built WinRT helper.

No fallback to a desktop screenshot, PrintWindow or another target. The helper has no
network or input API, receives an HWND/PID pair, returns one PNG on stdout and exits.
Only the scoped SDK/adapter may invoke it; it does not grant observation permission.
"""

from __future__ import annotations

import json
import os
import struct
import subprocess
from pathlib import Path

from ...core.errors import Refused

TFM = 'net8.0-windows10.0.19041.0'
MAX_PNG_BYTES = 32_000_000
MAX_PIXELS = 16_777_216


def helper_path() -> Path:
    return Path(__file__).resolve().parents[4] / 'native' / 'WindowCapture' / 'bin' / 'Release' / TFM / 'WindowCapture.exe'


def available() -> bool:
    return os.name == 'nt' and helper_path().is_file()


def png_dimensions(payload: bytes) -> tuple[int, int]:
    if not 33 <= len(payload) <= MAX_PNG_BYTES or payload[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR':
        raise Refused('WGC returned invalid image data', code='wgc_invalid_frame')
    width, height = struct.unpack('>II', payload[16:24])
    if not width or not height or width * height > MAX_PIXELS:
        raise Refused('WGC frame dimensions exceed the limit', code='wgc_invalid_frame')
    return width, height


def capture_png(hwnd: int, pid: int) -> tuple[bytes, int, int]:
    if not available():
        raise Refused('Build the JARVIS WindowCapture helper; WGC is unavailable.', code='wgc_unavailable')
    if isinstance(hwnd, bool) or isinstance(pid, bool) or not isinstance(hwnd, int) or not isinstance(pid, int) or hwnd <= 0 or pid <= 0:
        raise Refused('WGC needs a measured HWND and PID', code='wgc_unmeasured_target')
    try:
        result = subprocess.run(
            [str(helper_path()), str(hwnd), str(pid)],
            capture_output=True, timeout=8, check=False,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused('WGC capture could not complete; no frame was accepted.', code='wgc_capture_failed') from exc
    if result.returncode:
        raise Refused('Windows refused the requested WGC capture.', code='wgc_capture_refused')
    width, height = png_dimensions(result.stdout)
    return result.stdout, width, height


def read_ocr(hwnd: int, pid: int) -> dict:
    if not available() or hwnd <= 0 or pid <= 0:
        raise Refused('A measured target and the WGC helper are required', code='wgc_unavailable')
    try:
        result = subprocess.run(
            [str(helper_path()), '--ocr', str(hwnd), str(pid)],
            capture_output=True, timeout=8, check=False,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        if result.returncode or len(result.stdout) > 2_000_000:
            raise ValueError('OCR unavailable')
        report = json.loads(result.stdout)
        if not isinstance(report, dict) or not isinstance(report.get('text'), str) or len(report['text']) > 32000:
            raise ValueError('Invalid OCR report')
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise Refused('Windows local OCR could not verify this window', code='ocr_unavailable') from exc
    report['trusted'] = False
    report['coordinate_mapping_verified'] = False
    return report
