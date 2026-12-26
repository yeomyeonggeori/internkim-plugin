from __future__ import annotations

from dataclasses import replace
from itertools import accumulate

from doc.blocks.markdown import Table
from doc.model.table_columns import columns_to_fill, name_of


ROWS_MINIMUM = 8
TURNS_MAXIMUM = 6
KEY_COLUMNS = 2


def is_a_sheet_to_fill(blocks: list) -> bool:
    return any(isinstance(block, Table) and len(block.rows) > ROWS_MINIMUM and bool(block.write_in_columns) for block in blocks)


def crossed(table: Table) -> Table:
    header, *rows = table.rows or [[]]
    if len(rows) < ROWS_MINIMUM or any(len(row) != len(header) for row in rows):
        return table
    names = filled_down([[name_of(cell) for cell in row] for row in rows])
    keys = tuple(column for column in range(len(header)) if tells_rows_apart([row[column] for row in names]))
    asked = [column for column in range(len(header)) if column not in keys]
    if not asked or not set(asked) <= set(columns_to_fill(table.rows)):
        return table
    if len(keys) == 1:
        return in_groups_of(len(dict.fromkeys(row[keys[0]] for row in names)), table) if is_a_cycle([row[keys[0]] for row in names]) else table
    if len(keys) != KEY_COLUMNS or not is_every_pair([(row[keys[0]], row[keys[1]]) for row in names]):
        return table
    turns = list(dict.fromkeys(row[keys[1]] for row in names))
    if keys == (0, 1) and len(asked) < len(turns) <= TURNS_MAXIMUM:
        turned = replace(table, rows=turns_side_by_side(header, rows, turns), alignments=(), widths_points=())
        return in_groups_of(len(asked), turned)
    return in_groups_of(len(turns), replace(table, rows=[header, *named_once(rows, keys[0], len(turns))]))


def tells_rows_apart(names: list[str]) -> bool:
    return len(set(names)) > 1 and all(names)


def is_a_cycle(names: list[str]) -> bool:
    turns = list(dict.fromkeys(names))
    return len(names) > len(turns) and names == turns * (len(names) // len(turns))


def is_every_pair(pairs: list[tuple[str, str]]) -> bool:
    outer, inner = (dict.fromkeys(pair[position] for pair in pairs) for position in range(KEY_COLUMNS))
    return pairs == [(first, second) for first in outer for second in inner]


def in_groups_of(size: int, table: Table) -> Table:
    return replace(table, group_ends=tuple(range(size, len(table.rows) - 1, size)) if size > 1 else ())


def named_once(rows: list[list[str]], column: int, size: int) -> list[list[str]]:
    return [row if index % size == 0 else [*row[:column], "", *row[column + 1 :]] for index, row in enumerate(rows)]


def turns_side_by_side(header: list[str], rows: list[list[str]], turns: list[str]) -> list[list[str]]:
    asked = header[KEY_COLUMNS:]
    days = [rows[start : start + len(turns)] for start in range(0, len(rows), len(turns))]
    if len(asked) == 1:
        return [[header[0], *(f"{turn} {asked[0]}".strip() for turn in turns)], *([day[0][0], *(row[KEY_COLUMNS] for row in day)] for day in days)]
    return [[header[0], "", *turns], *([day[0][0] if position == 0 else "", name, *(row[KEY_COLUMNS + position] for row in day)] for day in days for position, name in enumerate(asked))]


def filled_down(rows: list[list[str]]) -> list[list[str]]:
    outer = accumulate((row[0] if row else "" for row in rows), lambda above, cell: cell or above)
    return [[key, *row[1:]] for key, row in zip(outer, rows)]
