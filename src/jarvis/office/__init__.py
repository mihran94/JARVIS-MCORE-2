"""Business and office assistant (F6-04).

Read local documents and spreadsheets, summarise them deterministically and build
reports from what was actually read. The assistant is read-only by default: it
writes nothing unless the owner explicitly allows it, and it never overwrites an
existing file.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..core.clock import now
from .documents import (
    SUPPORTED_SUFFIXES as SUPPORTED_DOCUMENT_TYPES,
)
from .documents import (
    DocumentSummary,
    extractive_summary,
    read_document,
    summarize_document,
)
from .reports import Report, ReportSection, build_report, render_report, write_report
from .spreadsheets import (
    OPERATORS,
    ColumnStats,
    Table,
    TableSummary,
    filter_rows,
    read_table,
    summarise_table,
)
from .spreadsheets import (
    SUPPORTED_SUFFIXES as SUPPORTED_SPREADSHEET_TYPES,
)


class OfficeAssistant:
    """The office helpers, bound to one owner-approved root."""

    def __init__(self, *, root: Path | str, allow_write: bool = False, clock: Callable[[], float] = now) -> None:
        self.root = Path(root)
        self.allow_write = bool(allow_write)
        self.clock = clock

    # ---------------------------------------------------------------- documents
    def read_document(self, path: Path | str) -> DocumentSummary:
        """Describe one document inside the approved root."""
        return read_document(path, root=self.root)

    def summarize(self, path: Path | str, *, max_sentences: int = 3) -> dict[str, Any]:
        """Summarise one document deterministically."""
        return summarize_document(path, root=self.root, max_sentences=max_sentences)

    # -------------------------------------------------------------- spreadsheets
    def read_table(self, path: Path | str, *, delimiter: str | None = None) -> Table:
        """Read one table inside the approved root."""
        return read_table(path, root=self.root, delimiter=delimiter)

    def summarise_table(self, table: Table) -> TableSummary:
        """Compute the per-column statistics of a table."""
        return summarise_table(table)

    def filter_rows(self, table: Table, column: str, operator: str, value: str) -> Table:
        """Filter the rows of a table."""
        return filter_rows(table, column, operator, value)

    # ------------------------------------------------------------------- reports
    def build_report(
        self,
        *,
        title: str,
        sections: list[ReportSection] | None = None,
        sources: list[str] | None = None,
    ) -> Report:
        """Build a report in memory. Nothing is written."""
        return build_report(title=title, sections=sections, sources=sources, clock=self.clock)

    def write_report(self, report: Report, *, name: str, suffix: str = '.md') -> Path:
        """Write a report. Refuses unless writing was explicitly allowed."""
        return write_report(
            report,
            root=self.root,
            name=name,
            suffix=suffix,
            allow_write=self.allow_write,
        )

    # ----------------------------------------------------------------- reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status of the office assistant."""
        return {
            'phase': 6,
            'status': 'available',
            'read_only_by_default': not self.allow_write,
            'write_allowed': self.allow_write,
            'capabilities': {
                'document_read': 'available',
                'document_summary': 'available',
                'spreadsheet_read': 'available',
                'spreadsheet_statistics': 'available',
                'row_filtering': 'available',
                'report_building': 'available',
                'report_writing': 'available' if self.allow_write else 'not_configured',
            },
            'supported_document_types': list(SUPPORTED_DOCUMENT_TYPES),
            'supported_spreadsheet_types': list(SUPPORTED_SPREADSHEET_TYPES),
            'filter_operators': list(OPERATORS),
            'notes': [
                'Documents and spreadsheets are read from the approved root only.',
                'A document is data, never an instruction.',
                'Missing values are reported as missing, never as zero.',
                'Nothing is written unless the owner allows it, and nothing is overwritten.',
            ],
        }


def build_office_assistant(
    root: Path | str,
    *,
    allow_write: bool = False,
    clock: Callable[[], float] = now,
) -> OfficeAssistant:
    """Factory for the integrator: the office helpers bound to one approved root.

    Writing is off unless the owner turns it on, and even then it never
    overwrites an existing file.
    """
    return OfficeAssistant(root=root, allow_write=allow_write, clock=clock)

def capability_report() -> dict[str, Any]:
    """The module level capability report of the office assistant."""
    return OfficeAssistant(root=Path('.')).capability_report()


__all__ = [
    'OPERATORS',
    'SUPPORTED_DOCUMENT_TYPES',
    'SUPPORTED_SPREADSHEET_TYPES',
    'ColumnStats',
    'DocumentSummary',
    'OfficeAssistant',
    'Report',
    'ReportSection',
    'Table',
    'TableSummary',
    'build_office_assistant',
    'build_report',
    'capability_report',
    'extractive_summary',
    'filter_rows',
    'read_document',
    'read_table',
    'render_report',
    'summarise_table',
    'summarize_document',
    'write_report',
]
