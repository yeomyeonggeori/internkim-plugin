from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from delivery.data_tables import DataTable, is_number


NAMED_ROWS, NAMING_CELLS = 3, 3


@dataclass(frozen=True)
class DataGap:
    table: str
    column: str
    rows: tuple[str, ...]
    row_count: int

    def __str__(self) -> str:
        more = f" and {len(self.rows) - NAMED_ROWS} more" if len(self.rows) > NAMED_ROWS else ""
        return f"{self.table} has no {self.column} in {len(self.rows)} of its {self.row_count} rows: {'; '.join(self.rows[:NAMED_ROWS])}{more}"


def gaps_in(tables: Iterable[DataTable]) -> list[DataGap]:
    return [gap for table in tables for gap in table_gaps(table)]


def without_gaps(table: DataTable) -> DataTable:
    return table.with_numbers_in(*(gap.column for gap in table_gaps(table)))


def table_gaps(table: DataTable) -> list[DataGap]:
    without = {column: rows_without_a_number(table, place) for place, column in enumerate(table.columns)}
    return [DataGap(table.name, column, tuple(map(row_name, rows)), len(table.rows)) for column, rows in without.items() if 0 < len(rows) < len(table.rows) / 2]


def rows_without_a_number(table: DataTable, place: int) -> list[tuple]:
    return [row for row in table.rows if not is_number(row[place])]


def row_name(row: tuple) -> str:
    return ", ".join([str(cell) for cell in row if cell is not None and not is_number(cell)][:NAMING_CELLS])
