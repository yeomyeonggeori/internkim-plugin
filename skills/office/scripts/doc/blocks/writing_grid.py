from __future__ import annotations

from dataclasses import replace
from itertools import accumulate

from doc.blocks.markdown import Table
from doc.model.table_columns import WRITE_IN_MARK, write_in_columns


ROWS_MINIMUM = 8
TURNS_MAXIMUM = 6
KEY_COLUMNS = 2


def is_a_sheet_to_fill(blocks: list) -> bool:
    return any(isinstance(block, Table) and len(block.rows) > ROWS_MINIMUM and bool(block.write_in_columns) for block in blocks)


def crossed(table: Table) -> Table:
    header, *rows = filled_down(table.rows or [[]])
    if len(rows) < ROWS_MINIMUM or any(len(row) != len(header) for row in rows):
        return table
    keys = tuple(column for column in range(len(header)) if tells_rows_apart([row[column] for row in rows]))
    asked = [column for column in range(len(header)) if column not in keys]
    if len(keys) != KEY_COLUMNS or not asked or not set(asked) <= set(write_in_columns(table.rows)):
        return table
    outer, inner = (list(dict.fromkeys(row[column] for row in rows)) for column in keys)
    if [(row[keys[0]], row[keys[1]]) for row in rows] != [(first, second) for first in outer for second in inner]:
        return table
    if keys == (0, 1) and len(asked) < len(inner) <= TURNS_MAXIMUM:
        return replace(table, rows=turns_side_by_side(header, rows, outer, inner), alignments=())
    return replace(table, rows=[header, *(row if row[keys[1]] == inner[0] else [*row[: keys[0]], "", *row[keys[0] + 1 :]] for row in rows)])


def tells_rows_apart(cells: list[str]) -> bool:
    words = {WRITE_IN_MARK.sub("", cell).strip() for cell in cells}
    return len(words) > 1 and all(words)


def turns_side_by_side(header: list[str], rows: list[list[str]], outer: list[str], inner: list[str]) -> list[list[str]]:
    asked = header[KEY_COLUMNS:]
    marks = {tuple(row[:KEY_COLUMNS]): row[KEY_COLUMNS:] for row in rows}
    if len(asked) == 1:
        return [[header[0], *(f"{turn} {asked[0]}".strip() for turn in inner)], *([first, *(marks[first, turn][0] for turn in inner)] for first in outer)]
    return [[header[0], "", *inner], *([first if position == 0 else "", name, *(marks[first, turn][position] for turn in inner)] for first in outer for position, name in enumerate(asked))]


def filled_down(rows: list[list[str]]) -> list[list[str]]:
    outer = list(accumulate((row[0] if row else "" for row in rows), lambda above, cell: cell if cell.strip() else above))
    return [[key, *row[1:]] for key, row in zip(outer, rows)]
