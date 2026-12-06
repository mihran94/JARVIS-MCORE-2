"""Setup ordering/refusal tests; a real CMD launcher check runs on Windows CI."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('setup_runtime', REPO / 'scripts/setup_runtime.py')
setup_runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup_runtime)


@pytest.fixture
def setup_probe(tmp_path, monkeypatch):
    root = tmp_path / 'project with spaces'
    root.mkdir()
    calls = []
    monkeypatch.setattr(setup_runtime.shutil, 'which', lambda name: name)

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        if argv[1:3] == ['-m', 'venv']:
            binary = Path(argv[-1]) / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
            binary.parent.mkdir(parents=True)
            binary.touch()
        return SimpleNamespace(stdout='v22.0.0\n')

    monkeypatch.setattr(setup_runtime.subprocess, 'run', run)
    return root, calls


def test_setup_uses_local_environment_hash_lock_and_locked_hud_build(setup_probe):
    root, calls = setup_probe
    assert setup_runtime.setup(root) == 0
    assert calls[1][0] == [sys.executable, '-m', 'venv', str(root / '.venv')]
    install = calls[3][0]
    assert Path(install[0]).is_relative_to(root / '.venv')
    assert install[1:] == ['-m', 'pip', 'install', '--require-hashes', '-r', str(root / 'requirements.lock')]
    assert calls[4][0][1:] == ['ci']
    assert calls[5][0][1:] == ['run', 'build']
    assert calls[4][1]['cwd'] == root / 'apps' / 'hud'
    assert all(call[1]['check'] for call in calls)


def test_setup_stops_before_writing_if_node_is_missing(setup_probe, monkeypatch):
    root, calls = setup_probe
    monkeypatch.setattr(setup_runtime.shutil, 'which', lambda name: None)
    assert setup_runtime.setup(root) == 1
    assert not calls
    assert not (root / '.venv').exists()


def test_setup_refuses_old_python_without_running_commands(setup_probe, monkeypatch):
    root, calls = setup_probe
    monkeypatch.setattr(setup_runtime.sys, 'version_info', (3, 11))
    assert setup_runtime.setup(root) == 1
    assert not calls


def test_setup_refuses_wrong_node_before_creating_environment(setup_probe, monkeypatch):
    root, calls = setup_probe
    monkeypatch.setattr(setup_runtime.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout='v20.0.0'))
    assert setup_runtime.setup(root) == 1
    assert not (root / '.venv').exists()


def test_failed_install_never_builds_or_starts_server(setup_probe, monkeypatch):
    root, calls = setup_probe
    original = setup_runtime.subprocess.run

    def fail_install(argv, **kwargs):
        if 'install' in argv:
            raise subprocess.CalledProcessError(23, argv)
        return original(argv, **kwargs)

    monkeypatch.setattr(setup_runtime.subprocess, 'run', fail_install)
    assert setup_runtime.setup(root) == 1
    assert not any('ci' in argv or 'serve' in argv for argv, _ in calls)


def test_incomplete_environment_is_not_overwritten(setup_probe):
    root, calls = setup_probe
    (root / '.venv').mkdir()
    assert setup_runtime.setup(root) == 1
    assert len(calls) == 1


@pytest.mark.skipif(os.name != 'nt', reason='Requires the real Windows CMD interpreter')
@pytest.mark.parametrize(('command', 'expected'), [
    ('run_jarvis.cmd --root "data with spaces" status', ['--root', 'data with spaces', 'status']),
    ('start_jarvis.cmd --root "data with spaces"', ['--root', 'data with spaces', 'desktop']),
])
def test_cmd_uses_local_venv_forwards_arguments_and_preserves_exit_code(tmp_path, command, expected):
    root = tmp_path / 'project with spaces'
    root.mkdir()
    shutil.copyfile(REPO / 'run_jarvis.cmd', root / 'run_jarvis.cmd')
    shutil.copyfile(REPO / 'start_jarvis.cmd', root / 'start_jarvis.cmd')
    venv.create(root / '.venv', with_pip=False)
    package = root / 'src' / 'jarvis'
    package.mkdir(parents=True)
    (package / '__main__.py').write_text(
        'import json,sys; print(json.dumps([sys.prefix,sys.argv[1:]])); sys.exit(19)', encoding='utf-8',
    )
    result = subprocess.run(
        'cmd.exe /d /c ' + command,
        cwd=root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 19, result.stderr
    prefix, args = json.loads(result.stdout)
    assert Path(prefix) == root / '.venv'
    assert args == expected
