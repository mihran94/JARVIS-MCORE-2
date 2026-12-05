"""The read-only check for the Windows desktop dependencies.

Live desktop control needs the Unicode MFC runtime of the v14 Visual C++
redistributable and the control modules that load it. This module answers whether
they are present, and it changes nothing: no file is written, no package is
installed and no registry key is touched. It is safe to run at any time.

The check is also the honest answer on a machine that is not Windows: it says the
check does not apply here rather than reporting a missing runtime.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import struct
import subprocess
import sys
from typing import Any

#: The Unicode MFC library of the v14 runtime.
MFC_DLL = 'mfc140u.dll'

#: The libraries the desktop control stack needs.
CONTROL_MODULES: tuple[str, ...] = ('pywinauto', 'win32ui', 'pyautogui')

#: The VC++ runtime registry keys, per architecture.
RUNTIME_KEYS: tuple[str, ...] = (
    r'HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64',
    r'HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x86',
)


def python_bitness() -> int:
    """The bitness of this interpreter, in bits."""
    return struct.calcsize('P') * 8


def is_windows() -> bool:
    """True on a Windows host."""
    return platform.system() == 'Windows'


def find_dll(name: str) -> list[str]:
    """Every place the DLL can be found, read only."""
    found: list[str] = []
    system = os.environ.get('SYSTEMROOT') or 'C:\Windows'
    for directory in (
        os.path.join(system, 'System32'),
        os.path.join(system, 'SysWOW64'),
    ):
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate):
            found.append(candidate)
    located = shutil.which(name)
    if located and located not in found:
        found.append(located)
    return found


def module_state(name: str) -> str:
    """Whether a module can be imported, and why not when it cannot."""
    try:
        found = importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return 'not importable'
    if not found:
        return 'not installed'
    try:
        __import__(name)
    except ImportError as exc:
        return f'installed but cannot be imported: {exc}'
    except Exception as exc:  # noqa: BLE001 - the reason is the answer
        return f'installed but failed to load: {type(exc).__name__}: {exc}'
    return 'importable'


def runtime_versions() -> list[dict[str, str]]:
    """The installed VC++ runtime versions, read from the registry."""
    rows: list[dict[str, str]] = []
    if not is_windows():
        return rows
    for key in RUNTIME_KEYS:
        command = [
            'reg',
            'query',
            key,
            '/v',
            'Version',
        ]
        try:
            completed = subprocess.run(  # noqa: S603 - a fixed argument vector
                command, capture_output=True, text=True, timeout=20, check=False
            )
        except (OSError, subprocess.SubprocessError):
            rows.append({'key': key, 'version': 'the registry could not be read'})
            continue
        output = (completed.stdout or '').strip()
        if completed.returncode != 0:
            rows.append({'key': key, 'version': 'not installed'})
            continue
        version = output.split('Version')[-1].strip() if 'Version' in output else output
        rows.append({'key': key, 'version': version})
    return rows


def probe() -> dict[str, Any]:
    """Everything the desktop control needs, as a fact."""
    windows = is_windows()
    mfc = find_dll(MFC_DLL) if windows else []
    modules = {name: module_state(name) for name in CONTROL_MODULES}
    return {
        'os': f'{platform.system()} {platform.release()} ({platform.version()})',
        'machine': platform.machine(),
        'python': sys.version.split()[0],
        'python_bitness': python_bitness(),
        'applicable': windows,
        'mfc_dll': MFC_DLL,
        'mfc_paths': mfc,
        'mfc_present': bool(mfc),
        'modules': modules,
        'runtimes': runtime_versions(),
    }


__all__ = [
    'CONTROL_MODULES',
    'MFC_DLL',
    'RUNTIME_KEYS',
    'find_dll',
    'is_windows',
    'module_state',
    'probe',
    'python_bitness',
    'runtime_versions',
]
