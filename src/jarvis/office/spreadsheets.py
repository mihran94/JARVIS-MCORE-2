"""Read-only spreadsheet helpers (F6-04).

A table is read from a CSV or TSV file inside the owner-approved root. The
assistant can describe a table, compute column statistics and filter rows. It
never writes back to the spreadsheet, and it never guesses a value that the file
does not contain.

Missing values are reported as missing. They are never counted as zero.
"""

from __future__ import annotations

import csv
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ..core.errors import Refused, UnsafePath
from ..core.hashing import digest_bytes
from ..core.paths import MAX_FILE_BYTES, assert_within

#: The spreadsheet types the assistant understands.
SUPPORTED_SUFFIXES: tuple[str, ...] = ('.csv', '.tsv')

#: The comparison operators a filter may use.
OPERATORS: tuple[str, ...] = ('eq', 'ne', 'gt', 'ge', 'lt', 'le', 'contains')

MAX_ROWS = 50_000


class Table(BaseModel):
    """One table read from a file."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    path: str
    name: str
    delimiter: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    sha256: str

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def column_count(self) -> int:
        return len(self.headers)


class ColumnStats(BaseModel):
    """The statistics of one column.

    A value is None when the column holds no numeric value at all. It is never
    reported as zero.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    name: str
    count: int
    numeric_count: int
    missing: int
    minimum: float | None = None
    maximum: float | None = None
    mean: float | None = None
    total: float | None = None


class TableSummary(BaseModel):
    """A description of a table and its columns."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    path: str
    name: str
    row_count: int
    column_count: int
    columns: tuple[ColumnStats, ...]
    read_only: bool = True


def _checked_path(path: Path | str, root: Path | str) -> Path:
    permitted = Path(root)
    candidate = Path(path)
    resolved = assert_within(permitted, candidate)
    if resolved.is_symlink():
        raise UnsafePath(f'a symbolic link is not a spreadsheet: {resolved}')
    if not resolved.is_file():
        raise Refused(f'not a readable spreadsheet: {resolved}')
    return resolved


def _detect_delimiter(sample: str, suffix: str) -> str:
    if suffix == '.tsv':
        return '	'
    try:
        return csv.Sniffer().sniff(sample, delimiters=',;|	').delimiter
    except csv.Error:
        return ','


def read_table(path: Path | str, *, root: Path | str, delimiter: str | None = None) -> Table:
    """Read one table.

    Raises UnsafePath when the file is outside the permitted root or is a
    symbolic link, and Refused when the type is unsupported or the file is too
    large.
    """
    resolved = _checked_path(path, root)
    suffix = resolved.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise Refused(f'unsupported spreadsheet type: {suffix or "no extension"}')
    size = resolved.stat().st_size
    if size > MAX_FILE_BYTES:
        raise Refused(f'the spreadsheet is larger than {MAX_FILE_BYTES} bytes')

    data = resolved.read_bytes()
    text = data.decode('utf-8-sig', 'replace')
    separator = delimiter or _detect_delimiter(text[:4096], suffix)
    reader = csv.reader(text.splitlines(), delimiter=separator)
    rows = [tuple(row) for row in reader]
    if not rows:
        return Table(
            path=str(resolved),
            name=resolved.name,
            delimiter=separator,
            headers=(),
            rows=(),
            sha256=digest_bytes(data),
        )
    if len(rows) > MAX_ROWS:
        raise Refused(f'the spreadsheet has more than {MAX_ROWS} rows')
    headers = tuple(cell.strip() for cell in rows[0])
    body = tuple(row for row in rows[1:])
    return Table(
        path=str(resolved),
        name=resolved.name,
        delimiter=separator,
        headers=headers,
        rows=body,
        sha256=digest_bytes(data),
    )


def _as_number(value: str) -> float | None:
    text = value.strip().replace(',', '')
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def summarise_table(table: Table) -> TableSummary:
    """Compute the per-column statistics of a table."""
    columns: list[ColumnStats] = []
    for index, header in enumerate(table.headers):
        values = [row[index] if index < len(row) else '' for row in table.rows]
        numbers = [number for number in (_as_number(value) for value in values) if number is not None]
        missing = sum(1 for value in values if not value.strip())
        if numbers:
            columns.append(
                ColumnStats(
                    name=header,
                    count=len(values),
                    numeric_count=len(numbers),
                    missing=missing,
                    minimum=min(numbers),
                    maximum=max(numbers),
                    mean=round(sum(numbers) / len(numbers), 6),
                    total=round(sum(numbers), 6),
                )
            )
        else:
            columns.append(
                ColumnStats(
                    name=header,
                    count=len(values),
                    numeric_count=0,
                    missing=missing,
                    minimum=None,
                    maximum=None,
                    mean=None,
                    total=None,
                )
            )
    return TableSummary(
        path=table.path,
        name=table.name,
        row_count=table.row_count,
        column_count=table.column_count,
        columns=tuple(columns),
    )


def filter_rows(table: Table, column: str, operator: str, value: str) -> Table:
    """Filter the rows of a table.

    Raises NotFound-like Refused when the column is unknown or the operator is
    not supported.
    """
    if operator not in OPERATORS:
        raise Refused(f'unsupported filter operator: {operator!r}')
    if column not in table.headers:
        raise Refused(f'unknown column: {column!r}')
    index = table.headers.index(column)
    kept: list[tuple[str, ...]] = []
    for row in table.rows:
        cell = row[index] if index < len(row) else ''
        if _matches(cell, operator, value):
            kept.append(row)
    return table.model_copy(update={'rows': tuple(kept)})


def _matches(cell: str, operator: str, value: str) -> bool:
    left = cell.strip()
    right = str(value).strip()
    if operator == 'eq':
        return left == right
    if operator == 'ne':
        return left != right
    if operator == 'contains':
        return right.lower() in left.lower()
    left_number = _as_number(left)
    right_number = _as_number(right)
    if left_number is None or right_number is None:
        return False
    if operator == 'gt':
        return left_number > right_number
    if operator == 'ge':
        return left_number >= right_number
    if operator == 'lt':
        return left_number < right_number
    return left_number <= right_number


__all__ = [
    'MAX_ROWS',
    'OPERATORS',
    'SUPPORTED_SUFFIXES',
    'ColumnStats',
    'Table',
    'TableSummary',
    'filter_rows',
    'read_table',
    'summarise_table',
]
