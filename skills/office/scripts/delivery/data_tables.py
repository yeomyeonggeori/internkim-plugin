from __future__ import annotations

from collections import Counter
import csv
from dataclasses import dataclass
from datetime import date
import io
import operator
import statistics
from typing import Callable

from sheet.workbook.cell_values import typed_text


COUNT = "count"
NO_DIVISOR = "none"
LISTED_MEMBERS = 40

AGGREGATES: dict[str, Callable] = {"sum": sum, "mean": statistics.fmean, "median": statistics.median, "minimum": min, "maximum": max}
COMPARISONS: dict[str, Callable] = {"equals": operator.eq, "notEquals": operator.ne, "above": operator.gt, "atLeast": operator.ge, "below": operator.lt, "atMost": operator.le}


class NotCalculable(Exception):
    pass


@dataclass(frozen=True)
class DataTable:
    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple, ...]

    def cells(self, column: str) -> list:
        index = self.index_of(column)
        return [row[index] for row in self.rows if row[index] is not None]

    def index_of(self, column: str) -> int:
        names = [name.casefold() for name in self.columns]
        if column.strip().casefold() not in names:
            raise NotCalculable(f"{self.name} has no column {column!r}")
        return names.index(column.strip().casefold())

    def where(self, filters: list[dict]) -> "DataTable":
        tests = [(self.index_of(str(test["column"])), str(test["comparison"]), typed(str(test["value"]))) for test in filters]
        return DataTable(self.name, self.columns, tuple(row for row in self.rows if all(passes(row[index], comparison, value) for index, comparison, value in tests)))

    def with_numbers_in(self, *columns: str) -> "DataTable":
        indexes = [self.index_of(column) for column in columns]
        return DataTable(self.name, self.columns, tuple(row for row in self.rows if all(is_number(row[index]) for index in indexes)))

    def described(self) -> dict:
        return {"name": self.name, "rowCount": len(self.rows), "columns": [{"name": column} | described_cells(self.cells(column)) for column in self.columns]}


def parsed_table(name: str, text: str, delimiter: str = ",") -> DataTable | None:
    rows = [row for row in csv.reader(io.StringIO(text), delimiter=delimiter) if any(cell.strip() for cell in row)]
    if len(rows) < 2:
        return None
    width = Counter(len(row) for row in rows).most_common(1)[0][0]
    header = next((index for index, row in enumerate(rows) if len(row) == width and all(cell.strip() for cell in row)), None)
    if width < 2 or header is None:
        return None
    body = tuple(tuple(typed(cell) for cell in row) for row in rows[header + 1:] if len(row) == width)
    return DataTable(name, tuple(cell.strip() for cell in rows[header]), body) if body else None


def typed(text: str) -> object:
    return typed_text(text.strip())[0]


def is_number(cell: object) -> bool:
    return isinstance(cell, (int, float))


def passes(cell: object, comparison: str, value: object) -> bool:
    if comparison not in COMPARISONS:
        raise NotCalculable(f"unknown comparison {comparison!r}")
    if cell is None or value is None:
        return (cell is value) == (comparison == "equals") and comparison in ("equals", "notEquals")
    if (is_number(cell) and is_number(value)) or type(cell) is type(value) is date:
        return COMPARISONS[comparison](cell, value)
    return COMPARISONS[comparison](str(cell).casefold(), str(value).casefold())


def described_cells(cells: list) -> dict:
    if cells and all(is_number(cell) for cell in cells):
        return {"kind": "number", "smallest": min(cells), "largest": max(cells)}
    if cells and all(isinstance(cell, date) for cell in cells):
        return {"kind": "date", "first": min(cells).isoformat(), "last": max(cells).isoformat()}
    members = Counter(str(cell) for cell in cells)
    return {"kind": "text", "memberCount": len(members), "members": [member for member, _ in members.most_common(LISTED_MEMBERS)]}


def aggregated(table: DataTable, aggregate: str, column: str) -> float:
    if aggregate == COUNT:
        return float(len(table.rows))
    if aggregate not in AGGREGATES:
        raise NotCalculable(f"unknown aggregate {aggregate!r}")
    numbers = [cell for cell in table.cells(column) if is_number(cell)]
    if not numbers:
        raise NotCalculable(f"{table.name} holds no number in {column!r} for these rows")
    return float(AGGREGATES[aggregate](numbers))


def measured(table: DataTable, measure: dict) -> float:
    aggregate, column = str(measure["aggregate"]), str(measure["column"])
    divisor, divisor_column = str(measure["dividedByAggregate"]), str(measure["dividedByColumn"])
    if divisor == NO_DIVISOR:
        return aggregated(table, aggregate, column)
    if COUNT in (aggregate, divisor):
        return divided(aggregated(table, aggregate, column), aggregated(table, divisor, divisor_column))
    paired = table.with_numbers_in(column, divisor_column)
    return divided(aggregated(paired, aggregate, column), aggregated(paired, divisor, divisor_column))


def divided(value: float, divisor: float) -> float:
    if divisor == 0:
        raise NotCalculable("the divisor is zero")
    return value / divisor
