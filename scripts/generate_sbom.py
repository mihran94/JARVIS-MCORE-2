#!/usr/bin/env python3
"""Generate a deterministic CycloneDX 1.5 SBOM from the pinned lockfile.

The SBOM is derived from ``requirements.lock`` only, so it is reproducible: the same
lockfile always produces byte-identical output. No timestamp and no environment probing
are involved, which is what makes ``--check`` usable in CI.

Usage::

    python scripts/generate_sbom.py                 # write docs/SBOM.cdx.json
    python scripts/generate_sbom.py --check         # fail if the committed SBOM is stale
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCK = PROJECT_ROOT / 'requirements.lock'
DEFAULT_OUTPUT = PROJECT_ROOT / 'docs' / 'SBOM.cdx.json'

PACKAGE_LINE = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\]+)')
HASH_LINE = re.compile(r'--hash=(sha256:[0-9a-f]{64})')


def normalise(name: str) -> str:
    """PEP 503 normalisation, so the purl is stable regardless of the lockfile spelling."""
    return re.sub(r'[-_.]+', '-', name).lower()


def parse_lock(path: Path) -> list[dict[str, Any]]:
    """Return ``[{name, version, hashes}]`` sorted by normalised name."""
    components: dict[str, dict[str, Any]] = {}
    current: dict[str, Any] | None = None
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if line[0].isspace():
            if current is None:
                continue
            for digest in HASH_LINE.findall(line):
                if digest not in current['hashes']:
                    current['hashes'].append(digest)
            continue
        match = PACKAGE_LINE.match(line)
        if not match:
            current = None
            continue
        name, version = match.group(1), match.group(2)
        current = {'name': name, 'version': version, 'hashes': []}
        components[normalise(name)] = current
    return [components[key] for key in sorted(components)]


def build_sbom(components: list[dict[str, Any]], *, project_name: str, project_version: str) -> dict[str, Any]:
    entries = []
    for component in components:
        name = normalise(component['name'])
        entries.append(
            {
                'type': 'library',
                'name': name,
                'version': component['version'],
                'purl': f'pkg:pypi/{name}@{component["version"]}',
                'hashes': [{'alg': 'SHA-256', 'content': digest.split(':', 1)[1]} for digest in component['hashes']],
            }
        )
    fingerprint = hashlib.sha256(
        json.dumps(entries, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()
    return {
        'bomFormat': 'CycloneDX',
        'specVersion': '1.5',
        'version': 1,
        'serialNumber': f'urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f"jarvis-mcore-2/{project_name}/{fingerprint}")}',
        'metadata': {
            'component': {
                'type': 'application',
                'name': project_name,
                'version': project_version,
                'purl': f'pkg:pypi/{normalise(project_name)}@{project_version}',
            },
            'properties': [
                {'name': 'jarvis:source', 'value': 'requirements.lock'},
                {'name': 'jarvis:deterministic', 'value': 'true'},
            ],
        },
        'components': entries,
    }


def render(sbom: dict[str, Any]) -> str:
    return json.dumps(sbom, indent=2, sort_keys=True) + '\n'


def _project_version() -> tuple[str, str]:
    pyproject = PROJECT_ROOT / 'pyproject.toml'
    name = 'jarvis-mcore-2'
    version = '0.0.0'
    if pyproject.is_file():
        text = pyproject.read_text(encoding='utf-8')
        name_match = re.search(r'^name\s*=\s*"([^"]+)"', text, re.MULTILINE)
        version_match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
        if name_match:
            name = name_match.group(1)
        if version_match:
            version = version_match.group(1)
    return name, version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Generate or verify the CycloneDX SBOM.')
    parser.add_argument('--lock', type=Path, default=DEFAULT_LOCK)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--check', action='store_true', help='Fail when the committed SBOM is stale')
    args = parser.parse_args(argv)

    if not args.lock.is_file():
        print(f'lockfile not found: {args.lock}', file=sys.stderr)
        return 2

    name, version = _project_version()
    sbom = build_sbom(parse_lock(args.lock), project_name=name, project_version=version)
    text = render(sbom)

    if args.check:
        if not args.output.is_file():
            print(f'SBOM is missing: {args.output}', file=sys.stderr)
            return 1
        if args.output.read_text(encoding='utf-8') != text:
            print(f'SBOM is stale: {args.output} does not match {args.lock}', file=sys.stderr)
            return 1
        print(f'SBOM is current: {args.output} ({len(sbom["components"])} components)')
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding='utf-8')
    print(f'wrote {args.output} ({len(sbom["components"])} components)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
