"""Explicit first-run setup; ordinary launch never installs dependencies.

Run with Python 3.12+ from setup_jarvis.cmd. Only the checkout's .venv and
HUD build are changed. Credentials, models and owner data are not configured.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def setup(root: Path = PROJECT_ROOT) -> int:
    if sys.version_info < (3, 12):  # noqa: UP036 - this bootstrap runs before product prerequisites
        print('Setup requires Python 3.12 or newer. Install it and rerun setup_jarvis.cmd.')
        return 1
    node = shutil.which('node')
    npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
    if not node or not npm:
        print('Node.js 22 and npm must be on PATH. Install Node.js 22 and reopen CMD.')
        return 1
    try:
        version = subprocess.run([node, '--version'], check=True, capture_output=True, text=True).stdout.strip()
        if int(version.removeprefix('v').split('.')[0]) != 22:
            print(f'Found Node {version}; this setup requires Node.js 22.')
            return 1
        environment = root / '.venv'
        python = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        if not environment.exists():
            subprocess.run([sys.executable, '-m', 'venv', str(environment)], cwd=root, check=True)
        if not python.is_file():
            print(f'Incomplete virtual environment: {environment}. Repair it before retrying setup.')
            return 1
        subprocess.run([str(python), '-c',
                        'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'], check=True)
        subprocess.run([str(python), '-m', 'pip', 'install', '--require-hashes',
                        '-r', str(root / 'requirements.lock')], cwd=root, check=True)
        subprocess.run([npm, 'ci'], cwd=root / 'apps' / 'hud', check=True)
        subprocess.run([npm, 'run', 'build'], cwd=root / 'apps' / 'hud', check=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'Setup stopped: {exc}')
        print('Fix the failed step above, then rerun setup_jarvis.cmd. The server was not started.')
        return 1
    print('Setup complete. Run run_jarvis.cmd doctor, then run_jarvis.cmd serve.')
    print('Open the one-time bootstrap URL printed by serve. Keep CMD open; Ctrl+C stops it.')
    print('Voice, native desktop dependencies and providers still need their own readiness checks.')
    return 0


if __name__ == '__main__':
    raise SystemExit(setup())
