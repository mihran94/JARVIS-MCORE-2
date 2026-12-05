"""Report helpers for the business and office assistant (F6-04).

A report is built in memory from sections that the assistant already computed
from local files. Writing a report to disk is opt-in: the writer refuses unless
the owner has explicitly allowed it, it only writes inside the approved root and
it never overwrites an existing file.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import Refused
from ..core.paths import MAX_FILE_BYTES, safe_new_file

LINE_BREAK = chr(10)


class ReportSection(BaseModel):
    """One section of a report."""

    model_config = ConfigDict(extra='forbid')

    title: str
    body: str = ''
    data: dict[str, Any] = Field(default_factory=dict)


class Report(BaseModel):
    """A report built from local sources."""

    model_config = ConfigDict(extra='forbid')

    title: str
    generated_at: float
    sections: list[ReportSection] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    read_only: bool = True

    def describe(self) -> dict[str, Any]:
        """The JSON shape reported to the HUD and the API."""
        return self.model_dump(mode='json')


def build_report(
    *,
    title: str,
    sections: list[ReportSection] | None = None,
    sources: list[str] | None = None,
    clock: Callable[[], float] = now,
) -> Report:
    """Build a report in memory. Nothing is written."""
    if not str(title).strip():
        raise Refused('a report needs a title')
    return Report(
        title=str(title),
        generated_at=clock(),
        sections=list(sections or []),
        sources=list(sources or []),
    )


def render_report(report: Report) -> str:
    """Render a report as plain text."""
    lines = [f'# {report.title}', '']
    for section in report.sections:
        lines.append(f'## {section.title}')
        if section.body:
            lines.append(section.body)
        for key, value in sorted(section.data.items()):
            lines.append(f'- {key}: {value}')
        lines.append('')
    if report.sources:
        lines.append('## Sources')
        lines.extend(f'- {source}' for source in report.sources)
        lines.append('')
    return LINE_BREAK.join(lines).rstrip() + LINE_BREAK


def write_report(
    report: Report,
    *,
    root: Path | str,
    name: str,
    suffix: str = '.md',
    allow_write: bool = False,
) -> Path:
    """Write a report into the approved root.

    Refuses unless writing was explicitly allowed, never overwrites an existing
    file and never writes outside the approved root.
    """
    if not allow_write:
        raise Refused(
            'writing a report is off by default; the owner must allow it explicitly',
            code='write_not_allowed',
        )
    target = safe_new_file(Path(root), name, suffix)
    content = render_report(report)
    if len(content.encode('utf-8')) > MAX_FILE_BYTES:
        raise Refused(f'the report is larger than {MAX_FILE_BYTES} bytes')
    target.write_text(content, encoding='utf-8')
    return target


__all__ = ['LINE_BREAK', 'Report', 'ReportSection', 'build_report', 'render_report', 'write_report']
