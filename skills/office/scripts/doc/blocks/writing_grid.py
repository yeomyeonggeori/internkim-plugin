from __future__ import annotations

from dataclasses import replace
from itertools import accumulate

from doc.blocks.markdown import Table
from doc.model.table_columns import write_in_columns


ROWS_MINIMUM = 8
TURNS_MAXIMUM = 6
KEY_COLUMNS = 2


def is_a_sheet_to_fill(blocks: list) -> bool:
    return any(isinstance(block, Table) and len(block.rows) > ROWS_MINIMUM and bool(block.write_in_columns) for block in blocks)


def crossed(table: Table) -> Table:
    header, *rows = filled_down(table.rows or [[]])
    if len(rows) < ROWS_MINIMUM or any(len(row) != len(header) for row in rows) or not is_open_after_its_keys(table.rows):
        return table
    outer, inner = (list(dict.fromkeys(row[column] for row in rows)) for column in range(KEY_COLUMNS))
    is_every_pair = [tuple(row[:KEY_COLUMNS]) for row in rows] == [(first, second) for first in outer for second in inner]
    if not is_every_pair or len(outer) == 1:
        return table
    if len(header) - KEY_COLUMNS < len(inner) <= TURNS_MAXIMUM:
        return replace(table, rows=turns_side_by_side(header, rows, outer, inner), alignments=())
    return replace(table, rows=[header, *([row[0] if row[1] == inner[0] else "", *row[1:]] for row in rows)])


def turns_side_by_side(header: list[str], rows: list[list[str]], outer: list[str], inner: list[str]) -> list[list[str]]:
    asked = header[KEY_COLUMNS:]
    marks = {tuple(row[:KEY_COLUMNS]): row[KEY_COLUMNS:] for row in rows}
    if len(asked) == 1:
        return [[header[0], *(f"{turn} {asked[0]}".strip() for turn in inner)], *([first, *(marks[first, turn][0] for turn in inner)] for first in outer)]
    return [[header[0], "", *inner], *([first if position == 0 else "", name, *(marks[first, turn][position] for turn in inner)] for first in outer for position, name in enumerate(asked))]


def filled_down(rows: list[list[str]]) -> list[list[str]]:
    outer = list(accumulate((row[0] if row else "" for row in rows), lambda above, cell: cell if cell.strip() else above))
    return [[key, *row[1:]] for key, row in zip(outer, rows)]


def is_open_after_its_keys(rows: list[list[str]]) -> bool:
    return set(range(KEY_COLUMNS, len(rows[0]))) <= set(write_in_columns(rows))
