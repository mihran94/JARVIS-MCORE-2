"""The CI failure publisher must report failures exactly, and never change a verdict."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.ci_annotate_failures import (
    annotation,
    build_annotations,
    build_job_summary,
    escape_data,
    escape_property,
    load_report,
    main,
    summary_message,
)

REPORT = {
    'exit_status': 1,
    'collected': 10,
    'passed': 8,
    'failed': 2,
    'error': 0,
    'skipped': 0,
    'xfailed': 0,
    'xpassed': 0,
    'failures': [
        {
            'nodeid': 'tests/unit/test_one.py::test_alpha',
            'outcome': 'failed',
            'file': 'tests/unit/test_one.py',
            'line': 12,
            'reason': 'AssertionError: 1 != 2',
            'detail': 'traceback',
        },
        {
            'nodeid': 'tests/unit/test_two.py::test_beta',
            'outcome': 'failed',
            'file': 'tests/unit/test_two.py',
            'line': 34,
            'reason': 'Refused: Unknown timezone',
            'detail': 'traceback',
        },
    ],
}


def test_the_escaping_follows_the_workflow_command_rules() -> None:
    assert escape_data('a%b\nc') == 'a%25b%0Ac'
    assert escape_property('a:b,c') == 'a%3Ab%2Cc'


def test_an_annotation_carries_the_file_and_the_line() -> None:
    line = annotation('boom', title='pytest failure', file='tests/unit/test_one.py', line=12)
    assert line.startswith('::error ')
    assert 'file=tests/unit/test_one.py' in line
    assert 'line=12' in line
    assert line.endswith('::boom')


def test_the_first_annotation_carries_the_counts_on_one_line() -> None:
    """A workflow command that spans lines is dropped by the runner.

    The counts and the platform go into the first annotation, on one line, and each
    failure is published on its own.
    """
    lines = build_annotations(REPORT)
    assert len(lines) == 3
    assert '2 failed' in lines[0]
    assert '8 passed' in lines[0]
    assert '\n' not in lines[0]
    assert 'test_alpha' in lines[1]
    assert 'test_beta' in lines[2]
    assert lines[1].startswith('::error ')
    assert lines[2].startswith('::error ')


def test_a_skipped_test_is_published_with_its_reason() -> None:
    report = dict(REPORT)
    report['skips'] = [
        {
            'nodeid': 'tests/security/test_isolation_windows.py::test_the_windows_backend_runs_an_allowlisted_command',
            'outcome': 'skipped',
            'reason': 'this Windows host did not demonstrate the isolation',
        }
    ]
    lines = build_annotations(report)
    assert any('did not demonstrate the isolation' in line for line in lines)
    assert any(line.startswith('::notice ') for line in lines)


def test_the_summary_names_every_failure_and_the_counters() -> None:
    summary = build_job_summary(REPORT)
    assert '2 failed' not in summary  # the counters are listed as table rows
    assert '- failed: **2**' in summary
    assert '- passed: **8**' in summary
    assert 'test_alpha' in summary
    assert 'test_beta' in summary
    assert 'Unknown timezone' in summary


def test_the_skipped_tests_are_named_with_their_reason() -> None:
    report = dict(REPORT)
    report['skips'] = [
        {
            'nodeid': 'tests/security/test_isolation_windows.py::test_the_windows_probe_demonstrates_every_isolation_property',
            'outcome': 'skipped',
            'reason': 'requires Windows',
        }
    ]
    message = summary_message(report)
    assert 'requires Windows' in message
    assert 'test_the_windows_probe_demonstrates_every_isolation_property' in message
    assert 'skipped:' in message


def test_the_platform_is_stated() -> None:
    report = dict(REPORT)
    report['platform'] = 'win32'
    report['python'] = '3.12.9'
    report['environment'] = {'timezone_database': 'installed tzdata==2026.6'}
    message = summary_message(report)
    assert 'win32' in message
    assert '3.12.9' in message
    assert 'installed tzdata==2026.6' in message


def test_a_clean_run_does_not_paint_an_error_on_the_commit() -> None:
    clean = dict(REPORT)
    clean['failed'] = 0
    clean['failures'] = []
    lines = build_annotations(clean)
    assert len(lines) == 1
    assert lines[0].startswith('::notice ')
    assert '::error' not in lines[0]


def test_a_clean_session_is_reported_as_clean() -> None:
    clean = dict(REPORT)
    clean['failed'] = 0
    clean['failures'] = []
    assert 'No test failed.' in build_job_summary(clean)
    assert summary_message(clean).startswith('pytest: 0 failed')


def test_a_missing_report_is_not_an_error(tmp_path: Path) -> None:
    assert load_report(tmp_path / 'nothing.json') == {}
    assert main([str(tmp_path / 'nothing.json')]) == 0


def test_an_unreadable_report_is_not_an_error(tmp_path: Path) -> None:
    broken = tmp_path / 'broken.json'
    broken.write_text('not json at all', encoding='utf-8')
    assert load_report(broken) == {}


def test_the_report_is_read_from_disk(tmp_path: Path) -> None:
    path = tmp_path / 'pytest-failures.json'
    path.write_text(json.dumps(REPORT), encoding='utf-8')
    loaded = load_report(path)
    assert loaded['failed'] == 2
    assert loaded['failures'][1]['reason'] == 'Refused: Unknown timezone'


def test_the_job_summary_is_written_when_the_runner_provides_one(tmp_path: Path, monkeypatch) -> None:
    summary = tmp_path / 'summary.md'
    monkeypatch.setenv('GITHUB_STEP_SUMMARY', str(summary))
    path = tmp_path / 'pytest-failures.json'
    path.write_text(json.dumps(REPORT), encoding='utf-8')
    assert main([str(path)]) == 0
    text = summary.read_text(encoding='utf-8')
    assert 'test_alpha' in text
    assert 'test_beta' in text
