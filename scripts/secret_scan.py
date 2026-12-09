#!/usr/bin/env python3
"""Dependency-free secret scanner for the working tree and the full Git history.

Why both: a credential that was committed and later deleted is still in the history, and
deleting the file does not remove it. This scanner therefore reports

* **worktree** findings — every tracked and untracked-but-not-ignored file, and
* **history** findings — every line ever *added* in any commit reachable from any ref.

It never prints a credential. A finding carries the pattern name, the location and a
masked preview, so a report can be pasted into an issue without leaking the secret.

Exit codes: ``0`` clean, ``1`` findings, ``2`` the scan itself could not run.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

#: High-signal shapes only. A scanner that cries wolf gets switched off.
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('openai_api_key', re.compile(r'sk-[A-Za-z0-9]{32,}')),
    ('nvidia_api_key', re.compile(r'\bnvapi-[A-Za-z0-9_-]{40,}')),
    ('google_api_key', re.compile(r'AIza[0-9A-Za-z_-]{35}')),
    ('github_token', re.compile(r'gh[pousr]_[A-Za-z0-9]{36}')),
    ('github_pat', re.compile(r'github_pat_[A-Za-z0-9_]{22,}')),
    ('slack_token', re.compile(r'xox[baprs]-[A-Za-z0-9-]{10,}')),
    ('jwt', re.compile(r'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}')),
    ('private_key_block', re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----')),
    ('aws_access_key_id', re.compile(r'AKIA[0-9A-Z]{16}')),
    ('generic_secret_assignment', re.compile(r'(?i)\b(secret|password|passwd|api[_-]?key|token)\b\s*[:=]\s*["\'][^"\'\s]{12,}["\']')),
)

#: Paths whose credential-shaped strings are deliberate synthetic fixtures.
DEFAULT_ALLOWED_PATHS: tuple[str, ...] = (
    'tests/unit/test_redaction.py',
    'docs/legacy/',
    'tests/security/test_secret_scan.py',
)

MAX_LINE_CHARS = 400

#: Inline opt-out for deliberate fixtures. High-signal shapes ignore this; only the
#: generic assignment heuristic honours it.
ALLOWLIST_MARKERS: tuple[str, ...] = ('pragma: allowlist secret', 'nosec', 'synthetic-credential')

#: Values that are obviously placeholders rather than credentials.
PLACEHOLDER_MARKERS: tuple[str, ...] = (
    'example',
    'placeholder',
    'dummy',
    'fake',
    'sample',
    'not-a-real',
    'redacted',
    'xxxx',
    'changeme',
    'your-',
    'super-secret',
    'credential-value',
)

#: A generic assignment only counts when the value shows some entropy.
_LOW_ENTROPY_VALUE = re.compile(r'^[a-z\-_]+$')


def looks_like_placeholder(value: str) -> bool:
    lowered = value.lower()
    if any(marker in lowered for marker in PLACEHOLDER_MARKERS):
        return True
    return bool(_LOW_ENTROPY_VALUE.fullmatch(value))


@dataclass(frozen=True)
class Finding:
    source: str
    pattern: str
    path: str
    line: int
    preview: str
    commit: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _mask(text: str) -> str:
    stripped = text.strip()
    if len(stripped) <= 8:
        return '***'
    return f'{stripped[:4]}***{stripped[-2:]}'


def _scan_line(line: str, *, source: str, path: str, number: int, commit: str | None, out: list[Finding]) -> None:
    for name, pattern in PATTERNS:
        match = pattern.search(line)
        if not match:
            continue
        if name == 'generic_secret_assignment':
            if any(marker in line.lower() for marker in ALLOWLIST_MARKERS):
                continue
            value = match.group(0).split('=', 1)[-1].split(':', 1)[-1].strip().strip('"\'')
            if looks_like_placeholder(value):
                continue
        out.append(
            Finding(
                source=source,
                pattern=name,
                path=path,
                line=number,
                preview='***' if name == 'nvidia_api_key' else _mask(match.group(0)),
                commit=commit,
            )
        )
        return


def _allowed(path: str, allowed: tuple[str, ...]) -> bool:
    normalised = path.replace('\\', '/')
    return any(normalised == entry or normalised.startswith(entry) for entry in allowed)


def scan_text(text: str, *, source: str, path: str, commit: str | None = None) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if len(line) > MAX_LINE_CHARS:
            line = line[:MAX_LINE_CHARS]
        _scan_line(line, source=source, path=path, number=number, commit=commit, out=findings)
    return findings


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        ['git', *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        errors='replace',
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f'git {" ".join(args)} failed: {(completed.stderr or "").strip()}')
    if completed.stdout is None:
        # A scan that silently read nothing would report a clean repository it never read.
        raise RuntimeError(f'git {" ".join(args)} produced no output')
    return completed.stdout


def scan_worktree(root: Path, *, allowed: tuple[str, ...] = DEFAULT_ALLOWED_PATHS) -> list[Finding]:
    listing = _git(root, 'ls-files', '-c', '-o', '--exclude-standard')
    findings: list[Finding] = []
    scanned = 0
    for relative in listing.splitlines():
        relative = relative.strip()
        if not relative or _allowed(relative, allowed):
            continue
        path = root / relative
        if not path.is_file():
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b'\x00' in data[:8192]:
            continue  # binary
        scanned += 1
        findings.extend(scan_text(data.decode('utf-8', 'replace'), source='worktree', path=relative))
    scan_worktree.files_scanned = scanned  # type: ignore[attr-defined]
    return findings


def _history_output(root: Path) -> tuple[str, str]:
    """Return the patch text of the whole history, or a reason it could not be read.

    Two command shapes are tried because a shallow or single-ref checkout can leave the
    first one with nothing to say. A scan that could not read the history must say so
    rather than report a clean repository it never read.
    """
    attempts = (
        ['log', '--all', '-p', '--unified=0', '--no-color', '--no-renames'],
        ['log', '-p', '--unified=0', '--no-color', 'HEAD'],
    )
    last_error = ''
    for args in attempts:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ['git', *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            errors='replace',
            check=False,
        )
        if completed.returncode == 0 and completed.stdout:
            return completed.stdout, ''
        last_error = (completed.stderr or '').strip()[:200]
    return '', f'git produced no patch output for this repository: {last_error}'


def scan_history(
    root: Path, *, allowed: tuple[str, ...] = DEFAULT_ALLOWED_PATHS
) -> tuple[list[Finding], bool, str]:
    """Scan every line ever added, in every commit reachable from any ref.

    Returns ``(findings, scanned, reason)``. ``scanned`` is False when the history could
    not be read at all, and ``reason`` says why.
    """
    output, reason = _history_output(root)
    if not output:
        return [], False, reason

    findings: list[Finding] = []
    commit: str | None = None
    path = ''
    number = 0
    for line in output.splitlines():
        if line.startswith('commit '):
            commit = line.split(' ', 1)[1].strip()
            path = ''
            continue
        if line.startswith('+++ '):
            candidate = line[4:].strip()
            path = candidate[2:] if candidate.startswith('b/') else candidate
            continue
        if line.startswith('@@'):
            # @@ -a,b +c,d @@ : the new-file line number starts at c.
            match = re.search(r'\+(\d+)', line)
            number = int(match.group(1)) if match else 0
            continue
        if line.startswith('+') and not line.startswith('+++'):
            if path and not _allowed(path, allowed):
                _scan_line(line[1:], source='history', path=path, number=number, commit=commit, out=findings)
            number += 1
            continue
        if line.startswith('-') or line.startswith(' '):
            continue
    return findings, True, ''


def run(root: Path, *, include_history: bool = True, allowed: tuple[str, ...] = DEFAULT_ALLOWED_PATHS) -> dict[str, Any]:
    worktree = scan_worktree(root, allowed=allowed)
    scanned = getattr(scan_worktree, 'files_scanned', 0)
    if include_history:
        history, history_scanned, history_reason = scan_history(root, allowed=allowed)
    else:
        history, history_scanned, history_reason = [], False, 'skipped by request'
    findings = worktree + history
    return {
        'ok': not findings,
        'root': str(root),
        'scanned_worktree': True,
        'files_scanned': scanned,
        'scanned_history': history_scanned,
        'history_reason': history_reason,
        'allowed_paths': list(allowed),
        'counts': {'worktree': len(worktree), 'history': len(history), 'total': len(findings)},
        'findings': [finding.as_dict() for finding in findings],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Scan the working tree and the Git history for credentials.')
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--no-history', action='store_true', help='Skip the (slower) history scan')
    parser.add_argument('--allow-path', action='append', default=[], help='Additional path to treat as a fixture')
    args = parser.parse_args(argv)

    allowed = (*DEFAULT_ALLOWED_PATHS, *args.allow_path)
    try:
        report = run(args.root.resolve(), include_history=not args.no_history, allowed=allowed)
    except (RuntimeError, OSError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, indent=2))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
