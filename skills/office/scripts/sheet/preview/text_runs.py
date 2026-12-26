from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from core.excel_limits import MAXIMUM_COLUMN
from core.number_format import displayed
from sheet.cell_room import CELL_PADDING_PIXELS, drawn_pixels, font_request, on_one_line
from sheet.operations.fitting import is_drawn_at_size


INDENT_PIXELS = 9
VISIBLE_PIXELS = 0.5
SPILL_SIDES = {None: "left", "general": "left", "left": "left", "center": "center", "right": "right"}


@dataclass(frozen=True)
class TextRun:
    row: int
    column: int
    start: float
    first_column: int
    last_column: int

    def is_seen_in(self, columns: list[int]) -> bool:
        return any(self.first_column <= column <= self.last_column for column in columns)


@dataclass(frozen=True)
class RowGround:
    row: int
    taken: set[int]
    covered: set[tuple[int, int]]
    column_width: Callable[[int], float]

    def is_open(self, column: int) -> bool:
        return 1 <= column <= MAXIMUM_COLUMN and column not in self.taken and (self.row, column) not in self.covered

    def reached_column(self, column: int, step: int, length: float) -> int:
        while length > VISIBLE_PIXELS and self.is_open(column + step):
            column += step
            length -= self.column_width(column)
        return column


def text_runs(worksheet, sheet_values, covered: set[tuple[int, int]], column_width: Callable[[int], float]) -> Iterator[TextRun]:
    for cells in sheet_values.iter_rows():
        filled = [cell for cell in cells if cell.value not in (None, "")]
        ground = RowGround(cells[0].row, {cell.column for cell in filled}, covered, column_width)
        for held in filled:
            run = text_run(worksheet.cell(row=held.row, column=held.column), held, ground) if is_text(held) else None
            if run is not None:
                yield run


def is_text(held) -> bool:
    return isinstance(held.value, str) and held.data_type != "f"


def text_run(cell, held, ground: RowGround) -> TextRun | None:
    own, column = ground.column_width(held.column), held.column
    side = SPILL_SIDES.get(cell.alignment.horizontal)
    has_open_ground = ground.is_open(column - 1) or ground.is_open(column + 1)
    if not own or side is None or not has_open_ground or (held.row, column) in ground.covered or cell.alignment.wrap_text or not is_drawn_at_size(cell):
        return None
    needed = drawn_pixels(font_request(cell.font), on_one_line(displayed(held.value, cell.number_format).text))
    start = run_start(side, own, needed, CELL_PADDING_PIXELS + INDENT_PIXELS * (cell.alignment.indent or 0))
    first, last = ground.reached_column(column, -1, -start), ground.reached_column(column, 1, start + needed - own)
    return TextRun(held.row, column, start, first, last) if first < last else None


def run_start(side: str, own: float, needed: float, margin: float) -> float:
    return {"left": margin, "center": (own - needed) / 2, "right": own - margin - needed}[side]
