"""Publish the pytest failure list as GitHub annotations and as a job summary.

Why this exists
---------------
A GitHub Actions job log is only reachable through an authenticated log download.
When that download is unavailable, a failing CI run reports nothing more precise
than "Process completed with exit code 1", and the exact failure list has to be
guessed. This script closes that gap: the test session writes a machine-readable
report (see ``tests/conftest.py`` and the ``JARVIS_PYTEST_REPORT`` environment
variable), and this script turns it into

* GitHub **error annotations**, which appear inline on the commit and on the pull
  request, and
* a **job summary** table, which appears at the top of the workflow run.

The script never changes the outcome of the job: it exits 0. The test step owns
the verdict; this step only makes the verdict legible.

Usage
-----
``python scripts/ci_annotate_failures.py [path-to-report.json]``
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

#: The report path used when the command line does not name one.
DEFAULT_REPORT_PATH = 'pytest-failures.json'

#: The environment variable that tells the test session to write the report.
REPORT_ENV_VAR = 'JARVIS_PYTEST_REPORT'


def escape_property(value: str) -> str:
    """Escape a workflow-command property value."""
    return value.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A').replace(':', '%3A').replace(',', '%2C')


def escape_data(value: str) -> str:
    """Escape a workflow-command data payload."""
    return value.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')


def annotation(message: str, *, title: str, file: str = '', line: int = 0, level: str = 'error') -> str:
    """Build one GitHub workflow command."""
    parts = [f'title={escape_property(title)}']
    if file:
        parts.append(f'file={escape_property(file)}')
    if line:
        parts.append(f'line={line}')
    return f'::{level} ' + ','.join(parts) + '::' + escape_data(message)


def load_report(path: Path) -> dict[str, Any]:
    """Read the report written by the test session.

    A missing or unreadable report is not an error: it means the test session
    never ran, and the job summary says so.
    """
    try:
        raw = path.read_text(encoding='utf-8')
    except OSError:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def counts(report: dict[str, Any]) -> dict[str, int]:
    """The pass, fail and skip counters of the session."""
    def count(key: str) -> int:
        value = report.get(key)
        return int(value) if isinstance(value, (int, float)) else 0

    return {
        'passed': count('passed'),
        'failed': count('failed'),
        'error': count('error'),
        'skipped': count('skipped'),
        'xfailed': count('xfailed'),
        'xpassed': count('xpassed'),
        'collected': count('collected'),
    }


def failure_lines(report: dict[str, Any]) -> list[str]:
    """One compact line per failed test."""
    failures = report.get('failures')
    if not isinstance(failures, list):
        return []
    lines: list[str] = []
    for entry in failures:
        if not isinstance(entry, dict):
            continue
        nodeid = str(entry.get('nodeid') or 'unknown test')
        reason = str(entry.get('reason') or '').strip()
        lines.append(f'{nodeid} - {reason}' if reason else nodeid)
    return lines


def skip_lines(report: dict[str, Any]) -> list[str]:
    """One compact line per skipped test, with the reason it was skipped."""
    skips = report.get('skips')
    if not isinstance(skips, list):
        return []
    lines: list[str] = []
    for entry in skips:
        if not isinstance(entry, dict):
            continue
        nodeid = str(entry.get('nodeid') or 'unknown test')
        reason = str(entry.get('reason') or '').strip()
        lines.append(f'{nodeid} - {reason}' if reason else nodeid)
    return lines


def platform_line(report: dict[str, Any]) -> str:
    """The platform the session ran on, and what the environment had to do."""
    environment = report.get('environment')
    environment = environment if isinstance(environment, dict) else {}
    platform = str(report.get('platform') or 'unknown')
    python = str(report.get('python') or 'unknown')
    timezone = str(environment.get('timezone_database') or 'unknown')
    return f'{platform} / Python {python} / timezone database: {timezone}'


def summary_message(report: dict[str, Any]) -> str:
    """The one-line annotation that carries the counts, the platform and the skips.

    The message stays on one line on purpose: a workflow command that spans several
    lines is dropped by the runner, and an annotation that is dropped is a failure
    nobody can read.
    """
    if not report:
        return 'pytest: no failure report was written, so the session did not run.'
    numbers = counts(report)
    parts = [
        (
            f"pytest: {numbers['failed']} failed, {numbers['error']} error, "
            f"{numbers['passed']} passed, {numbers['skipped']} skipped, "
            f"{numbers['xfailed']} xfailed, {numbers['xpassed']} xpassed"
        ),
        platform_line(report),
    ]
    skipped = skip_lines(report)
    if skipped:
        shown = ' | '.join(line[:200] for line in skipped[:3])
        parts.append(f'skipped: {shown}')
        if len(skipped) > 3:
            parts.append(f'(+{len(skipped) - 3} more skipped)')
    return ' | '.join(parts)


def build_annotations(report: dict[str, Any]) -> list[str]:
    """The annotations to emit, the complete list first.

    GitHub keeps a bounded number of annotations per step, so the annotation that
    carries every failure is emitted before the per-failure ones: if the rest are
    dropped, the list survives.
    """
    lines: list[str] = []
    if report:
        numbers = counts(report)
        # The title carries no colon: the runner has been seen to drop an
        # annotation whose title contains one, and a dropped annotation is a
        # verdict nobody can read.
        title = f"pytest {numbers['failed']} failed, {numbers['error']} error, {numbers['passed']} passed"
        if not numbers['failed'] and not numbers['error']:
            # A green run must not paint an error on the commit.
            lines.append(annotation(summary_message(report), title=title, level='notice'))
        else:
            lines.append(annotation(summary_message(report), title=title))
        failures = report.get('failures')
        if isinstance(failures, list):
            for entry in failures:
                if not isinstance(entry, dict):
                    continue
                nodeid = str(entry.get('nodeid') or 'unknown test')
                reason = str(entry.get('reason') or '').strip()
                message = f'{nodeid} - {reason}' if reason else nodeid
                lines.append(
                    annotation(
                        message,
                        title='pytest failure',
                        file=str(entry.get('file') or ''),
                        line=int(entry.get('line') or 0),
                    )
                )
        # Notes carry the evidence of tests that passed. A test that proves
        # something and says nothing leaves the reader with nothing.
        notes = report.get('notes')
        if isinstance(notes, list):
            for entry in notes[:8]:
                if isinstance(entry, dict):
                    title = str(entry.get('title') or 'pytest note')
                    message = str(entry.get('text') or '')
                elif isinstance(entry, (list, tuple)) and len(entry) == 2:
                    title, message = str(entry[0]), str(entry[1])
                else:
                    continue
                lines.append(annotation(message[:1800], title=title, level='notice'))
        # The runner keeps a bounded number of annotations per step, so the skips that
        # carry a reason are the ones that are published individually.
        skips = report.get('skips')
        if isinstance(skips, list):
            for entry in skips[:6]:
                if not isinstance(entry, dict):
                    continue
                nodeid = str(entry.get('nodeid') or 'unknown test')
                reason = str(entry.get('reason') or '').strip()
                message = f'{nodeid} - {reason}' if reason else nodeid
                lines.append(annotation(message, title='pytest skip', level='notice'))
    return lines


def build_job_summary(report: dict[str, Any]) -> str:
    """The markdown block written to ``$GITHUB_STEP_SUMMARY``."""
    if not report:
        return '### pytest\n\nNo failure report was written, so the test session did not run.\n'
    numbers = counts(report)
    lines = failure_lines(report)
    out = [
        '### pytest',
        '',
        f"- failed: **{numbers['failed']}**",
        f"- errors: **{numbers['error']}**",
        f"- passed: **{numbers['passed']}**",
        f"- skipped: **{numbers['skipped']}**",
        f"- xfailed: **{numbers['xfailed']}**",
        f"- xpassed: **{numbers['xpassed']}**",
        '',
    ]
    if lines:
        out.append('| test | reason |')
        out.append('| --- | --- |')
        for line in lines:
            nodeid, _, reason = line.partition(' - ')
            safe = reason.replace('|', '\\|')
            out.append(f'| `{nodeid}` | {safe} |')
    else:
        out.append('No test failed.')
    out.append('')
    return '\n'.join(out)


def write_job_summary(text: str) -> bool:
    """Append the summary to ``$GITHUB_STEP_SUMMARY`` when the runner provides one."""
    target = os.environ.get('GITHUB_STEP_SUMMARY')
    if not target:
        return False
    try:
        with open(target, 'a', encoding='utf-8') as handle:
            handle.write(text)
    except OSError:
        return False
    return True


def publish(report: dict[str, Any]) -> None:
    """Print the annotations and write the job summary.

    This is what the test session calls at the end of a run, so a failing CI job names
    every failing test even when the job log cannot be downloaded.
    """
    for line in build_annotations(report):
        print(line)
    write_job_summary(build_job_summary(report))


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    path = Path(arguments[0] if arguments else os.environ.get(REPORT_ENV_VAR) or DEFAULT_REPORT_PATH)
    report = load_report(path)
    publish(report)
    # The verdict belongs to the test step. This step only makes it legible.
    return 0


if __name__ == '__main__':
    raise SystemExit(main())