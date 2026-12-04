#!/usr/bin/env python3
"""Dependency licence policy and vulnerability check.

Two independent questions, answered separately and honestly:

1. **Licence** — for every package in the lockfile, read the licence from the installed
   distribution and classify it as ``allowed``, ``review`` or ``denied``. A package that
   is not installed, or whose licence cannot be determined, is ``review`` — never
   silently ``allowed``.
2. **Vulnerability** — run ``pip-audit`` against the lockfile when it is available. When
   it is not, the report says ``not_run`` with the reason. A scan that did not run is
   never reported as clean.

Exit codes: ``0`` no denied licence and no known vulnerability, ``1`` findings,
``2`` the audit could not run at all.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCK = PROJECT_ROOT / 'requirements.lock'

#: Licences this project may depend on without further review.
ALLOWED_LICENCE_PATTERNS: tuple[str, ...] = (
    'mit',
    'bsd',
    'apache',
    'isc',
    'psf',
    'python software foundation',
    'mozilla public license 2.0',
    'mpl-2.0',
    'unlicense',
    'cc0',
    'public domain',
    'zlib',
    'historical permission notice',
)

#: Licences that must never enter the dependency tree of this project.
DENIED_LICENCE_PATTERNS: tuple[str, ...] = (
    r'\bagpl\b',
    r'affero',
    r'\bgpl\b',
    r'\bsspl\b',
    r'server side public license',
    r'proprietary',
    r'commercial',
)

PACKAGE_LINE = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\]+)')


def parse_lock(path: Path) -> list[tuple[str, str]]:
    packages: list[tuple[str, str]] = []
    for raw in path.read_text(encoding='utf-8').splitlines():
        if not raw.strip() or raw.lstrip().startswith('#') or raw[0].isspace():
            continue
        match = PACKAGE_LINE.match(raw.rstrip())
        if match:
            packages.append((match.group(1), match.group(2)))
    return packages


def classify(licence: str | None) -> str:
    if not licence:
        return 'review'
    text = licence.lower()
    if any(re.search(pattern, text) for pattern in DENIED_LICENCE_PATTERNS):
        return 'denied'
    if any(pattern in text for pattern in ALLOWED_LICENCE_PATTERNS):
        return 'allowed'
    return 'review'


def _installed_licence(name: str) -> str | None:
    try:
        from importlib import metadata
    except ImportError:  # pragma: no cover - Python < 3.8
        return None
    try:
        dist = metadata.distribution(name)
    except metadata.PackageNotFoundError:
        return None
    meta = dist.metadata
    expression = meta.get('License-Expression') if meta else None
    if expression:
        return str(expression)
    licence = meta.get('License') if meta else None
    if licence and str(licence).strip() and len(str(licence)) < 200:
        return str(licence).strip()
    for classifier in meta.get_all('Classifier') or []:
        if classifier.startswith('License ::'):
            return classifier.split('::')[-1].strip()
    return None


def licence_report(lock: Path) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for name, version in parse_lock(lock):
        licence = _installed_licence(name)
        rows.append(
            {
                'name': name,
                'version': version,
                'licence': licence,
                'status': classify(licence),
                'installed': licence is not None,
            }
        )
    return {
        'packages': rows,
        'counts': {
            'allowed': sum(1 for row in rows if row['status'] == 'allowed'),
            'review': sum(1 for row in rows if row['status'] == 'review'),
            'denied': sum(1 for row in rows if row['status'] == 'denied'),
            'not_installed': sum(1 for row in rows if not row['installed']),
        },
    }


def vulnerability_report(lock: Path) -> dict[str, Any]:
    executable = shutil.which('pip-audit')
    if executable is None:
        return {
            'status': 'not_run',
            'reason': 'pip-audit is not installed; no vulnerability claim is made',
            'findings': [],
        }
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [executable, '--format', 'json', '--requirement', str(lock), '--strict'],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode not in (0, 1):
        return {
            'status': 'error',
            'reason': completed.stderr.strip()[:500] or f'pip-audit exited {completed.returncode}',
            'findings': [],
        }
    try:
        payload = json.loads(completed.stdout or '{}')
    except ValueError:
        return {'status': 'error', 'reason': 'pip-audit produced no parsable JSON', 'findings': []}

    findings: list[dict[str, Any]] = []
    for dependency in payload.get('dependencies', []):
        for vuln in dependency.get('vulns', []):
            findings.append(
                {
                    'name': dependency.get('name'),
                    'version': dependency.get('version'),
                    'id': vuln.get('id'),
                    'fix_versions': vuln.get('fix_versions', []),
                }
            )
    return {'status': 'run', 'reason': '', 'findings': findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Audit dependency licences and known vulnerabilities.')
    parser.add_argument('--lock', type=Path, default=DEFAULT_LOCK)
    parser.add_argument('--skip-vulnerabilities', action='store_true')
    args = parser.parse_args(argv)

    if not args.lock.is_file():
        print(f'lockfile not found: {args.lock}', file=sys.stderr)
        return 2

    licences = licence_report(args.lock)
    vulnerabilities = (
        {'status': 'skipped', 'reason': 'skipped by request', 'findings': []}
        if args.skip_vulnerabilities
        else vulnerability_report(args.lock)
    )

    denied = [row for row in licences['packages'] if row['status'] == 'denied']
    problems: list[str] = []
    if denied:
        problems.append(f'{len(denied)} package(s) use a denied licence')
    if vulnerabilities['findings']:
        problems.append(f'{len(vulnerabilities["findings"])} known vulnerability finding(s)')
    # A scan that did not run is not a clean result. This gate must fail loudly.
    if vulnerabilities['status'] in ('not_run', 'error'):
        problems.append(f'the vulnerability scan did not complete: {vulnerabilities["reason"]}')

    report = {
        'ok': not problems,
        'problems': problems,
        'licences': licences,
        'vulnerabilities': vulnerabilities,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == '__main__':
    raise SystemExit(main())
