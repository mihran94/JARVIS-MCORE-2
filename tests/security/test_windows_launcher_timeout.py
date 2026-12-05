"""Interrupt the real Windows launcher after setup on a disposable Actions runner."""

import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from jarvis.selfdev.isolation_windows import WindowsAppContainerIsolation


def snapshot(paths):
    security = ctypes.windll.advapi32
    kernel = ctypes.windll.kernel32
    descriptors = {}
    for path in paths:
        descriptor = ctypes.c_void_p()
        code = security.GetNamedSecurityInfoW(
            str(path), 1, 4, None, None, None, None, ctypes.byref(descriptor)
        )
        if code:
            raise OSError(code, f'Cannot read DACL for {path}')
        try:
            size = security.GetSecurityDescriptorLength(descriptor)
            assert size > 0
            descriptors[path] = ctypes.string_at(descriptor, size)
        finally:
            kernel.LocalFree(descriptor)
    return descriptors



@pytest.mark.skipif(
    sys.platform != 'win32' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted',
    reason='forced termination is exercised on disposable GitHub Windows runners only',
)
def test_forced_launcher_timeout_preserves_permissions(tmp_path):
    backend = WindowsAppContainerIsolation()
    config = backend.build_probe_config(tmp_path)
    interpreter = Path(sys.executable).resolve()
    paths = {interpreter, *interpreter.parents, tmp_path, *tmp_path.parents}
    before = snapshot(paths)
    ready = tmp_path / 'launcher-ready'
    # Stop at the point where permission setup has finished, before any child executes.
    script = """
import json, sys, time
from pathlib import Path
from jarvis.selfdev import isolation_windows_bootstrap as launcher
def pause(*args):
    Path(sys.argv[2]).touch()
    time.sleep(120)
launcher.create_job = pause
result = launcher.run(json.loads(sys.argv[1]))
raise SystemExit(result['reason'])
"""
    with subprocess.Popen([sys.executable, '-c', script, json.dumps(config), str(ready)]) as process:
        try:
            deadline = time.monotonic() + 30
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            assert ready.exists(), 'launcher failed to reach job setup'
            assert snapshot(paths) == before
            with pytest.raises(subprocess.TimeoutExpired):
                process.wait(timeout=0.1)
        finally:
            process.kill()
            process.wait(timeout=10)
    assert snapshot(paths) == before
    subprocess.run([sys.executable, '-c', 'pass'], check=True, timeout=10)
