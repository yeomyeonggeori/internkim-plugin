from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from core.office_result import Issue
from sheet.declared.assumptions import Assumptions
from sheet.declared.source_tables import SourceTable, exact_number
from sheet.workbook_declaration import TYPED_SUM


FEWEST_ADDED = 3
FEWEST_TELLING_DIGITS = 4
SHOWN_SUMS = 4


def typed_sums(tables: list[SourceTable], assumptions: Assumptions) -> list[Issue]:
    sums = dict(sums_of_columns(tables))
    found = [(label, sums[figure]) for owner, label, figure in typed_figures(tables, assumptions) if figure in sums and sums[figure][0] != owner]
    if not found:
        return []
    listed = "; ".join(f"{label} is sum({table}.{column})" for label, (table, column) in found[:SHOWN_SUMS])
    return [TYPED_SUM.issue(f"typed, and what a column adds up to: {listed}", found[0][0])]


def sums_of_columns(tables: list[SourceTable]) -> Iterator[tuple[Decimal, tuple[str, str]]]:
    for table in tables:
        for column in table.columns if len(table.rows) >= FEWEST_ADDED else ():
            values = table.numbers_in(column, column.unit) if column.holds_numbers and column.adds_up else []
            total = sum(values, Decimal(0))
            if len(values) == len(table.rows) and is_telling(total):
                yield total, (table.name, column.name)


def typed_figures(tables: list[SourceTable], assumptions: Assumptions) -> Iterator[tuple[str, str, Decimal]]:
    yield from (("", name, Decimal(assumptions.value(name))) for name in assumptions.names if isinstance(assumptions.value(name), Decimal))
    for table in (table for table in tables if not table.is_attached):
        for column in (column for column in table.typed_columns if column.holds_numbers):
            index = table.index(column.name)
            yield from ((table.name, f"{table.record_label(row)} {column.name}".strip(), exact_number(row[index])) for row in table.rows if row[index] is not None)


def is_telling(figure: Decimal) -> bool:
    return len(figure.normalize().as_tuple().digits) >= FEWEST_TELLING_DIGITS
