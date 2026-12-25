from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from math import ceil

from core.number_format import displayed
from core.office_result import Issue
from sheet.cell_room import SPACE_BESIDE_A_VALUE, column_width, is_hidden_column, needed_width, number_at_its_widest
from sheet.formulas.evaluation import NUMBER
from sheet.sheet_definitions import NUMBER_TOO_WIDE


ValueOf = Callable[[object], object]


def computed_values(evaluation) -> ValueOf:
    def value_of(cell):
        if cell.data_type != "f":
            return cell.value
        value = evaluation.values.get((cell.parent.title, cell.coordinate))
        if value is None:
            return None
        return float(value.text) if value.cell_type == NUMBER else value.text

    return value_of


@dataclass(frozen=True)
class Grid:
    widths: dict[int, float]
    merged: frozenset[tuple[int, int]]
    last_column: int


@dataclass(frozen=True)
class Room:
    grid: Grid
    columns: tuple[int, ...]
    width: float
    is_merged: bool = False
    rows: int = 1


def grid_of(worksheet, spans: dict) -> Grid:
    last_column = worksheet.max_column
    widths = {column: column_width(worksheet, column) for column in range(1, last_column + 1) if not is_hidden_column(worksheet, column)}
    return Grid(widths, frozenset(place for merged in spans.values() for place in merged.cells), last_column)


def rooms(worksheet) -> Iterator[tuple[object, Room]]:
    spans = {(merged.min_row, merged.min_col): merged for merged in worksheet.merged_cells.ranges}
    grid = grid_of(worksheet, spans)
    for place, cell in list(worksheet._cells.items()):
        if cell.value is None or place in grid.merged and place not in spans:
            continue
        merged = spans.get(place)
        columns = tuple(column for column in range(cell.column, (merged.max_col if merged else cell.column) + 1) if column in grid.widths)
        if columns:
            yield cell, Room(grid, columns, sum(grid.widths[column] for column in columns), merged is not None, merged.max_row - merged.min_row + 1 if merged else 1)


def narrow_numbers(worksheet, value_of: ValueOf) -> Iterator[tuple[object, int, Room]]:
    for cell, room in rooms(worksheet):
        value = None if cell.alignment.shrink_to_fit else value_of(cell)
        if value is None or not displayed(value, cell.number_format).is_number:
            continue
        needed = needed_width(cell.font, number_at_its_widest(value, cell.number_format))
        if needed > room.width:
            yield cell, needed, room


def number_width_issues(workbook, evaluation) -> list[Issue]:
    return [issue for worksheet in workbook.worksheets for issue in narrow_column_issues(worksheet, computed_values(evaluation))]


def narrow_column_issues(worksheet, value_of: ValueOf) -> list[Issue]:
    widest = {}
    for cell, needed, room in narrow_numbers(worksheet, value_of):
        if needed - room.width > widest.get(cell.column, (None, 0))[1]:
            widest[cell.column] = (cell, needed - room.width, room)
    return [too_wide_issue(worksheet, *widest[column]) for column in sorted(widest)]


def too_wide_issue(worksheet, cell, shortfall: float, room: Room) -> Issue:
    location = f"{worksheet.title}!{cell.coordinate}"
    width = ceil(column_width(worksheet, cell.column) + shortfall) + SPACE_BESIDE_A_VALUE
    widening = {"op": "set_column_width", "sheet": worksheet.title, "column": cell.column_letter, "width": width}
    return NUMBER_TOO_WIDE.issue(f"{location} needs a width of {room.width + shortfall:.3g} in its font, and it has {room.width:.3g}", location, fix=[widening])
