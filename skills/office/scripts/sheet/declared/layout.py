from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from sheet.cell_room import MAXIMUM_DIGIT_PIXELS, column_pixels
from sheet.column_fit import FittedCell, fitted_widths
from sheet.declared.opening import FIRST_SENTENCE_ROW, Opening, free_name
from sheet.declared.placed import ROWS_BETWEEN_PARTS, Placed, Spot


MOST_COLUMNS_STACKED = 8
WIDEST_STACKED_CENTIMETRES = 17.5
ROWS_ON_A_PAGE = 40
READING_CHARACTERS = 84
READING_PIXELS = READING_CHARACTERS * MAXIMUM_DIGIT_PIXELS
NARROWEST_MARGIN_PIXELS = READING_PIXELS / 4


@dataclass(frozen=True)
class Part:
    title: str
    compile: Callable[[Spot], Placed]
    measured: Placed
    charts: tuple[tuple[str, dict], ...]
    rows: int
    sentence_count: int

    def rows_at(self, spot: Spot) -> int:
        return self.rows - self.measured.spot.rows_above + spot.rows_above

    @property
    def is_small(self) -> bool:
        return self.measured.column_count <= MOST_COLUMNS_STACKED and self.measured.centimetres <= WIDEST_STACKED_CENTIMETRES


@dataclass
class ViewSheet:
    name: str
    title: str
    parts: list[Part]
    first_rows: list[int]
    opening: Opening | None = None
    input_cells: list[FittedCell] = field(default_factory=list)
    last_column: int = 1
    placed: list[Placed] = field(default_factory=list)

    @property
    def spots(self) -> list[Spot]:
        return [
            Spot(self.name, row, has_heading=part.title != self.title, sentence_count=part.sentence_count, sentences_apart=FIRST_SENTENCE_ROW if self.opening is not None and index == 0 else None)
            for index, (part, row) in enumerate(zip(self.parts, self.first_rows))
        ]

    @property
    def next_row(self) -> int:
        return self.first_rows[-1] + self.parts[-1].rows_at(self.spots[-1]) + ROWS_BETWEEN_PARTS

    def has_room_for(self, part: Part) -> bool:
        return all(other.is_small for other in (*self.parts, part)) and self.next_row + part.rows <= ROWS_ON_A_PAGE

    def add(self, part: Part) -> None:
        self.first_rows.append(self.next_row)
        self.parts.append(part)

    @property
    def last_view_column(self) -> int:
        return max(2 if self.has_inputs else 1, *(placed.last_column for placed in self.placed))

    @property
    def has_inputs(self) -> bool:
        return self.opening is not None and self.opening.has_inputs

    @property
    def has_margin_column(self) -> bool:
        return self.last_column > self.last_view_column

    def settle_columns(self, placed: list[Placed]) -> None:
        self.placed = placed
        has_text = self.has_inputs or any(view.sentences or view.note_rows for view in placed)
        self.last_column = self.last_view_column
        self.last_column += int(has_text and self.margin_pixels(self.widths()) >= NARROWEST_MARGIN_PIXELS)

    def widths(self, is_tight: bool = False) -> dict[int, float]:
        widths: dict[int, float] = fitted_widths(self.input_cells, frozenset())
        for view in self.placed:
            for column, width in view.widths_fitting(is_tight).items():
                widths[column] = max(width, widths.get(column, 0))
        if self.has_margin_column:
            widths[self.last_column] = max(self.margin_pixels(widths), NARROWEST_MARGIN_PIXELS) / MAXIMUM_DIGIT_PIXELS
        return widths

    def margin_pixels(self, widths: dict[int, float]) -> float:
        return READING_PIXELS - sum(map(column_pixels, widths.values()))


def view_sheets(parts: list[Part], opening: Opening, taken: set[str], input_cells: list[FittedCell]) -> list[ViewSheet]:
    used, sheets = {name.casefold() for name in (*taken, opening.sheet)}, []
    for part in parts:
        if sheets and sheets[-1].has_room_for(part):
            sheets[-1].add(part)
            continue
        name = free_name(part.title, used) if sheets else opening.sheet
        used.add(name.casefold())
        sheets.append(ViewSheet(name, part.title, [part], [FIRST_SENTENCE_ROW]) if sheets else ViewSheet(name, opening.title, [part], [opening.first_part_row], opening, input_cells if opening.has_inputs else []))
    return sheets
