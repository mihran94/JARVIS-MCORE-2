"""Read-only spreadsheet helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import Refused, UnsafePath
from jarvis.office import filter_rows, read_table, summarise_table

CSV = """region,amount,notes
North,10,first
South,,second
East,20,
"""


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / 'workspace'
    root.mkdir()
    (root / 'sales.csv').write_text(CSV, encoding='utf-8')
    (root / 'sales.tsv').write_text('region\tamount\nNorth\t10\n', encoding='utf-8')
    (root / 'notes.md').write_text('not a table', encoding='utf-8')
    return root


def test_a_table_is_read(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    assert table.headers == ('region', 'amount', 'notes')
    assert table.row_count == 3
    assert table.column_count == 3
    assert table.delimiter == ','


def test_the_numeric_columns_are_summarised(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    summary = summarise_table(table)
    columns = {column.name: column for column in summary.columns}

    assert columns['amount'].numeric_count == 2
    assert columns['amount'].missing == 1
    assert columns['amount'].minimum == 10.0
    assert columns['amount'].maximum == 20.0
    assert columns['amount'].total == 30.0
    assert columns['amount'].mean == 15.0


def test_a_text_column_reports_no_numbers_and_never_zero(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    summary = summarise_table(table)
    columns = {column.name: column for column in summary.columns}

    assert columns['region'].numeric_count == 0
    assert columns['region'].minimum is None
    assert columns['region'].maximum is None
    assert columns['region'].mean is None
    assert columns['region'].total is None


def test_rows_can_be_filtered(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    filtered = filter_rows(table, 'region', 'eq', 'North')

    assert filtered.row_count == 1
    assert filtered.rows[0][0] == 'North'


def test_numeric_filters_work(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    assert filter_rows(table, 'amount', 'gt', '10').row_count == 1
    assert filter_rows(table, 'amount', 'ge', '10').row_count == 2
    assert filter_rows(table, 'amount', 'lt', '20').row_count == 1
    # eq and ne compare the cell text; the comparison operators compare numbers.
    assert filter_rows(table, 'amount', 'ne', '10').row_count == 2
    assert filter_rows(table, 'notes', 'contains', 'first').row_count == 1


def test_an_unknown_column_is_refused(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    with pytest.raises(Refused) as info:
        filter_rows(table, 'nothing', 'eq', 'x')

    assert 'unknown column' in info.value.message


def test_an_unknown_operator_is_refused(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    with pytest.raises(Refused) as info:
        filter_rows(table, 'region', 'like', 'North%')

    assert 'unsupported filter operator' in info.value.message


def test_a_tab_separated_file_is_detected(workspace: Path) -> None:
    table = read_table(workspace / 'sales.tsv', root=workspace)

    assert table.delimiter == '\t'
    assert table.headers == ('region', 'amount')
    assert table.row_count == 1


def test_an_unsupported_type_is_refused(workspace: Path) -> None:
    with pytest.raises(Refused) as info:
        read_table(workspace / 'notes.md', root=workspace)

    assert 'unsupported spreadsheet type' in info.value.message


def test_a_table_outside_the_root_is_refused(workspace: Path, tmp_path: Path) -> None:
    outside = tmp_path / 'outside.csv'
    outside.write_text(CSV, encoding='utf-8')

    with pytest.raises(UnsafePath):
        read_table(outside, root=workspace)


def test_filtering_keeps_the_original_table_unchanged(workspace: Path) -> None:
    table = read_table(workspace / 'sales.csv', root=workspace)

    filter_rows(table, 'region', 'eq', 'North')

    assert table.row_count == 3
