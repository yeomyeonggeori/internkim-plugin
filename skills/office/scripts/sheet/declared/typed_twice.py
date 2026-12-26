from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from core.office_result import Issue
from sheet.declared.assumptions import Assumption, Assumptions
from sheet.declared.cases import case_label
from sheet.declared.source_tables import Column, SourceTable, exact_number, invalid, matched_key
from sheet.workbook_declaration import TYPED_SUM


FEWEST_ADDED = 3
FEWEST_OF_ONE_MEMBER = 2
FEWEST_TELLING_DIGITS = 4
FEWEST_SHARED_COLUMNS = 3
SMALLEST_SHARE_OF_RECORDS = 1 / 2
SHOWN_SUMS = 4
WHOLE = ("", ())


def refuse_retyped_records(tables: list[SourceTable]) -> None:
    attached = [table for table in tables if table.is_attached]
    for table in (table for table in tables if not table.is_attached):
        original = next((other for other in attached if holds_its_records(table, other)), None)
        if original is not None:
            raise invalid(
                f"{table.location}.rows: they type out the records of {original.name} again, with figures worked out by hand", f"{table.location}.rows",
                f"leave {table.name} out and give {original.name} a formula column for each figure; previous(column, first value, member) reads the row above of the same member",
            )


def holds_its_records(table: SourceTable, original: SourceTable) -> bool:
    shared = tuple(column.name for column in table.typed_columns if original.named(column.name) is not None and not original.named(column.name).is_computed)
    if len(shared) < FEWEST_SHARED_COLUMNS or len(table.rows) < max(FEWEST_ADDED, SMALLEST_SHARE_OF_RECORDS * len(original.rows)):
        return False
    records = table.rows_by(shared)
    return len(records) == len(table.rows) and records.keys() <= original.rows_by(shared).keys()


def typed_sums(tables: list[SourceTable], assumptions: Assumptions) -> list[Issue]:
    sums = dict(sums_of_columns(tables))
    found = [(label, sums[key]) for owner, label, keys in typed_figures(tables, assumptions) for key in keys if key in sums and sums[key][0] != owner]
    if not found:
        return []
    listed = "; ".join(f"{label} is sum({table}.{column})" for label, (table, column) in list(dict(found).items())[:SHOWN_SUMS])
    return [TYPED_SUM.issue(f"typed, and what a column adds up to: {listed}", found[0][0])]


def input_raised_by(rate: Assumption, assumptions: Assumptions, cases: list[str]) -> str | None:
    values = {entry.name: entry.value for entry in assumptions.entries.values() if isinstance(entry.value, Decimal)}
    names = [name.removesuffix(case_label("", case)) for case in cases for name in values if name.endswith(case_label("", case))]
    pairs = ((name, values.get(case_label(name, before)), values.get(case_label(name, after))) for name in names for before in cases for after in cases if before != after)
    return next((name for name, before, after in pairs if None not in (before, after) and after == before * (1 + rate.value)), None)


def sums_of_columns(tables: list[SourceTable]) -> Iterator[tuple[tuple, tuple[str, str]]]:
    for table in tables:
        for column in (column for column in table.columns if column.holds_numbers and column.adds_up and not table.has_mixed_units(column)):
            yield from ((key, (table.name, column.name)) for key in sums_of(table, column))


def sums_of(table: SourceTable, column: Column) -> Iterator[tuple]:
    index = table.index(column.name)
    groups = {(*WHOLE, FEWEST_ADDED): range(len(table.rows))} | {(name, matched_key(members), FEWEST_OF_ONE_MEMBER): positions for name in table_dimensions(table) for members, positions in table.rows_by((name,)).items()}
    for (name, members, fewest), positions in groups.items():
        values = [exact_number(table.rows[position][index]) for position in positions if table.rows[position][index] is not None]
        if len(values) >= fewest and is_telling(sum(values)):
            yield name, members, sum(values)


def typed_figures(tables: list[SourceTable], assumptions: Assumptions) -> Iterator[tuple[str, str, list[tuple]]]:
    yield from (("", name, [(*WHOLE, assumptions.value(name))]) for name in assumptions.names if isinstance(assumptions.value(name), Decimal))
    for table in (table for table in tables if not table.is_attached):
        for column in (column for column in table.typed_columns if column.holds_numbers):
            for row in (row for row in table.rows if row[table.index(column.name)] is not None):
                figure = exact_number(row[table.index(column.name)])
                members = [(name, matched_key((row[table.index(name)],))) for name in table_dimensions(table)]
                yield table.name, f"{table.record_label(row)} {column.name}".strip(), [(*place, figure) for place in (WHOLE, *members)]


def table_dimensions(table: SourceTable) -> list[str]:
    return [column.name for column in table.dimensions if column.type == "text"]


def is_telling(figure: Decimal) -> bool:
    return len(figure.normalize().as_tuple().digits) >= FEWEST_TELLING_DIGITS
