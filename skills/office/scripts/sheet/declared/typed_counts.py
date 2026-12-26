from __future__ import annotations

from collections import Counter
from collections.abc import Iterator

from core.office_result import Issue
from sheet.declared.member_order import is_calendar
from sheet.declared.source_tables import Column, SourceTable, exact_number, invalid
from sheet.workbook_declaration import TYPED_SUM


FEWEST_COUNTED = 3
FEWEST_COLUMNS_ACROSS = 5
MOST_KINDS = 12


def refuse_columns_that_run_across(tables: list[SourceTable]) -> None:
    for table in (table for table in tables if table.spread is None and not table.is_attached):
        names = columns_that_run_across(table)
        if names:
            raise invalid(
                f"{table.location}.columns: {names[0]!r} to {names[-1]!r} are {len(names)} columns that hold one thing", f"{table.location}.columns",
                f'write one column with "across": {{"Day": ["{names[0]}", ..., "{names[-1]}"]}}, dates as 2027-02-01; count(Shift, "E") then counts a row, and beneath each head',
            )


def columns_that_run_across(table: SourceTable) -> list[str]:
    texts = [column.name for column in table.typed_columns if column.type == "text"]
    runs = [texts[first:last] for first in range(len(texts)) for last in range(len(texts), first + FEWEST_COLUMNS_ACROSS - 1, -1)]
    return next((names for names in sorted(runs, key=len, reverse=True) if is_calendar(names)), [])


def typed_counts(tables: list[SourceTable]) -> list[Issue]:
    found = [(f"{table.name} {column.name}", written) for table in tables if not table.is_attached for column in counting_columns(table) if (written := count_like(table, column, tables)) is not None]
    return [TYPED_SUM.issue(f"typed, and what counting gives in every row: {'; '.join(f'{label} is {written}' for label, written in found)}", found[0][0])] if found else []


def counting_columns(table: SourceTable) -> list[Column]:
    spread = table.spread.columns if table.spread is not None else ()
    return [column for column in table.typed_columns if column.type == "quantity" and column.name not in spread]


def count_like(table: SourceTable, column: Column, tables: list[SourceTable]) -> str | None:
    typed = {position: exact_number(value) for position, row in enumerate(table.rows) if (value := row[table.index(column.name)]) is not None}
    if len(typed) < FEWEST_COUNTED or len(set(typed.values())) == 1:
        return None
    counts = [count for other in tables for count in (*counts_in_cells(table, other, tables), *counts_of_records(table, other))]
    return next((written for written, counted, is_worked_out in counts if not is_worked_out and all(counted.get(position) == value for position, value in typed.items())), None)


def counts_in_cells(table: SourceTable, grid: SourceTable, tables: list[SourceTable]) -> Iterator[tuple[str, dict[int, int], bool]]:
    if grid.spread is None or grid.columns_hold_numbers(grid.spread.columns):
        return
    beneath = next((other for other in tables if other.under == grid.name), None)
    cells = [[row[grid.index(name)] for name in grid.spread.columns] for row in grid.rows]
    for lines, positions, owner, where in ((cells, positions_by_row(table, grid), grid, f"in {grid.name}"), (list(zip(*cells)), positions_by_head(table, grid), beneath, f"beneath {grid.name}")):
        for written, counted in counts_along(grid.spread.name, lines):
            yield f"{written} {where}", {position: counted[line] for position, line in positions.items()}, owner is not None and counted in worked_out(owner)


def positions_by_row(table: SourceTable, grid: SourceTable) -> dict[int, int]:
    if table is grid:
        return {position: position for position in range(len(table.rows))}
    names = [name for name in grid.identifying_dimensions if table.named(name) is not None]
    listed = {str(row[grid.index(names[0])]): line for line, row in enumerate(grid.rows)} if names else {}
    return {position: listed[member] for position, row in enumerate(table.rows) if names and (member := str(row[table.index(names[0])])) in listed}


def positions_by_head(table: SourceTable, grid: SourceTable) -> dict[int, int]:
    heads = {str(head): line for line, head in enumerate(grid.spread.heads)}
    for column in table.dimensions:
        members = [str(row[table.index(column.name)]) for row in table.rows]
        if members and all(member in heads for member in members):
            return {position: heads[member] for position, member in enumerate(members)}
    return {}


def counts_along(name: str, lines: list) -> Iterator[tuple[str, list[int]]]:
    codes = list(dict.fromkeys(str(value) for line in lines for value in line if value is not None))
    if len(codes) > MOST_KINDS:
        return
    for counted in (*([code] for code in codes), codes, *([code for code in codes if code != left_out] for left_out in codes)):
        yield f"count({', '.join([name, *(f'{chr(34)}{code}{chr(34)}' for code in counted)])})", [sum(str(value) in counted for value in line if value is not None) for line in lines]


def worked_out(table: SourceTable) -> list[list]:
    return [[row[table.index(column.name)] for row in table.rows] for column in table.columns if column.is_computed]


def counts_of_records(table: SourceTable, records: SourceTable) -> Iterator[tuple[str, dict[int, int], bool]]:
    if records is table or records.spread is not None or len(records.rows) < FEWEST_COUNTED:
        return
    for shared in (column.name for column in records.typed_columns if column.type == "text" and table.named(column.name) is not None):
        members = {position: row[table.index(shared)] for position, row in enumerate(table.rows)}
        of_each = Counter(row[records.index(shared)] for row in records.rows)
        yield f"COUNTIFS({records.name}.{shared}, {shared})", {position: of_each[member] for position, member in members.items()}, False
        for kind in (column.name for column in records.typed_columns if column.type == "text" and column.name != shared and len(records.members(column.name)) <= MOST_KINDS):
            of_kind = Counter((row[records.index(shared)], row[records.index(kind)]) for row in records.rows)
            for value in records.members(kind):
                yield f'COUNTIFS({records.name}.{shared}, {shared}, {records.name}.{kind}, "{value}")', {position: of_kind[(member, value)] for position, member in members.items()}, False
