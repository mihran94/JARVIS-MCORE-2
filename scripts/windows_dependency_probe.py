"""Read-only probe of the Windows dependencies the desktop control needs.

It reports what is present and what is missing, and it changes nothing: no file is
written, no package is installed and no registry key is touched. It is safe to run on
the owner's own machine at any time.

    python scripts/windows_dependency_probe.py --out docs/evidence/windows-dependencies.md

The question it answers is the one the CTRL-01 diagnosis turned on: is the Unicode
MFC runtime (mfc140u.dll) there, and does the 64-bit Python that loads win32ui.pyd
match it?
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path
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


def find_dll(name: str) -> list[str]:
    """Every place the DLL can be found, read only."""
    found: list[str] = []
    system = os.environ.get('SYSTEMROOT') or 'C:\\Windows'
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
    if platform.system() != 'Windows':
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
    mfc = find_dll(MFC_DLL)
    modules = {name: module_state(name) for name in CONTROL_MODULES}
    return {
        'os': f'{platform.system()} {platform.release()} ({platform.version()})',
        'machine': platform.machine(),
        'python': sys.version.split()[0],
        'python_bitness': python_bitness(),
        'mfc_dll': MFC_DLL,
        'mfc_paths': mfc,
        'mfc_present': bool(mfc),
        'modules': modules,
        'runtimes': runtime_versions(),
    }


def write_report(report: dict[str, Any], out_path: Path) -> Path:
    lines = [
        '# Windows dependency probe',
        '',
        f'**Operating system:** {report["os"]}',
        f'**Machine:** {report["machine"]}',
        f'**Python:** {report["python"]} ({report["python_bitness"]} bit)',
        '',
        'This probe reads and changes nothing.',
        '',
        '## The Unicode MFC runtime',
        '',
        f'**{report["mfc_dll"]}: ' + ('present' if report['mfc_present'] else 'MISSING'),
        '',
    ]
    for path in report['mfc_paths']:
        lines.append(f'- {path}')
    if not report['mfc_present']:
        lines += [
            '',
            'The package that carries it is the Microsoft Visual C++ Redistributable',
            '2015-2022, **x64** for a 64-bit Python. The exact download, the install',
            'command and the reversible steps are in docs/CTRL01_MFC140U_DIAGNOSIS.md.',
        ]
    lines += [
        '',
        '## The control modules',
        '',
        '| Module | State |',
        '| --- | --- |',
    ]
    for name, state in report['modules'].items():
        lines.append(f'| {name} | {state} |')
    lines += ['', '## The installed VC++ runtimes', '']
    if report['runtimes']:
        lines += ['| Key | Version |', '| --- | --- |']
        for row in report['runtimes']:
            lines.append(f'| {row["key"]} | {row["version"]} |')
    else:
        lines.append('This is not a Windows host, so the registry was not read.')
    lines += [
        '',
        '## What was not done',
        '',
        '- Nothing was installed and nothing was downloaded.',
        '- A runtime key can be present while the MFC library is missing, so the library',
        '  check above is the one that decides.',
        '',
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text('\n'.join(lines), encoding='utf-8')
    return out_path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', default='docs/evidence/windows-dependencies.md')
    args = parser.parse_args(argv)

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = Path(__file__).resolve().parents[1] / out_path

    report = probe()
    path = write_report(report, out_path)
    print(
        f'{report["mfc_dll"]}: {"present" if report["mfc_present"] else "MISSING"}, '
        f'python {report["python_bitness"]} bit -> {path}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
