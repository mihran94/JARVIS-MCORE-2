"""Read-only document helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import Refused, UnsafePath
from jarvis.office import (
    OfficeAssistant,
    build_office_assistant,
    extractive_summary,
    read_document,
    summarize_document,
)
from support import make_file_symlink_or_skip

NOTES = """# Quarterly Review

Revenue grew across every region. The support team closed 412 tickets.
Costs stayed flat because the office move was deferred.
"""


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / 'workspace'
    root.mkdir()
    (root / 'notes.md').write_text(NOTES, encoding='utf-8')
    (root / 'data.txt').write_text('first line' + chr(10) + 'second line' + chr(10), encoding='utf-8')
    (root / 'binary.exe').write_bytes(bytes([0, 1, 2]))
    return root


def test_a_document_is_described(workspace: Path) -> None:
    summary = read_document(workspace / 'notes.md', root=workspace)

    assert summary.name == 'notes.md'
    assert summary.suffix == '.md'
    assert summary.lines == 4
    assert summary.words > 10
    assert summary.headings == ('Quarterly Review',)
    assert len(summary.sha256) == 64


def test_a_summary_only_contains_sentences_from_the_document(workspace: Path) -> None:
    result = summarize_document(workspace / 'notes.md', root=workspace)

    assert result['summary']
    for sentence in result['summary']:
        assert sentence in NOTES
    assert result['read_only'] is True
    assert 'extractive' in result['method']


def test_the_summary_is_deterministic(workspace: Path) -> None:
    first = summarize_document(workspace / 'notes.md', root=workspace)
    second = summarize_document(workspace / 'notes.md', root=workspace)

    assert first['summary'] == second['summary']


def test_a_document_outside_the_root_is_refused(workspace: Path, tmp_path: Path) -> None:
    outside = tmp_path / 'outside.md'
    outside.write_text(NOTES, encoding='utf-8')

    with pytest.raises(UnsafePath):
        read_document(outside, root=workspace)


def test_a_symbolic_link_is_refused(workspace: Path, tmp_path: Path) -> None:
    target = tmp_path / 'target.md'
    target.write_text(NOTES, encoding='utf-8')
    link = workspace / 'link.md'
    make_file_symlink_or_skip(link, target)

    with pytest.raises(UnsafePath):
        read_document(link, root=workspace)


def test_an_unsupported_document_type_is_refused(workspace: Path) -> None:
    with pytest.raises(Refused) as info:
        read_document(workspace / 'binary.exe', root=workspace)

    assert 'unsupported document type' in info.value.message


def test_a_missing_document_is_refused(workspace: Path) -> None:
    with pytest.raises(Refused):
        read_document(workspace / 'nothing.md', root=workspace)


def test_the_assistant_is_read_only_by_default(workspace: Path) -> None:
    assistant = OfficeAssistant(root=workspace)

    report = assistant.capability_report()

    assert report['read_only_by_default'] is True
    assert report['write_allowed'] is False
    assert report['capabilities']['report_writing'] == 'not_configured'


def test_writing_a_report_is_refused_by_default(workspace: Path) -> None:
    assistant = OfficeAssistant(root=workspace)
    report = assistant.build_report(title='Review', sections=[])

    with pytest.raises(Refused) as info:
        assistant.write_report(report, name='review')

    assert info.value.code == 'write_not_allowed'
    assert not (workspace / 'review.md').exists()


def test_writing_a_report_is_allowed_when_the_owner_allows_it(workspace: Path) -> None:
    assistant = OfficeAssistant(root=workspace, allow_write=True)
    report = assistant.build_report(title='Review', sections=[])

    written = assistant.write_report(report, name='review')

    assert written.exists()
    assert 'Review' in written.read_text(encoding='utf-8')


def test_writing_never_overwrites_an_existing_file(workspace: Path) -> None:
    assistant = OfficeAssistant(root=workspace, allow_write=True)
    report = assistant.build_report(title='Review', sections=[])
    assistant.write_report(report, name='review')

    with pytest.raises(UnsafePath):
        assistant.write_report(report, name='review')


def test_the_office_factory_is_read_only_by_default(workspace: Path) -> None:
    assistant = build_office_assistant(workspace)

    assert assistant.allow_write is False
    assert assistant.capability_report()['read_only_by_default'] is True


def test_the_extractive_summary_handles_empty_text() -> None:
    assert extractive_summary('', max_sentences=3) == []
    assert extractive_summary('Only one sentence.', max_sentences=3) == ['Only one sentence.']


def test_a_reported_document_symlink_is_refused_before_reading(workspace, monkeypatch):
    link = workspace / 'link.md'
    original = Path.is_symlink
    monkeypatch.setattr(Path, 'is_symlink', lambda path: path == link or original(path))
    def forbidden(*args, **kwargs):
        pytest.fail('A document reported as a symlink must never be read')
    monkeypatch.setattr(Path, 'read_bytes', forbidden)
    with pytest.raises(UnsafePath):
        read_document(link, root=workspace)
