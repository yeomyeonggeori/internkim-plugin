from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from sheet.cell_room import MAXIMUM_DIGIT_PIXELS, column_pixels
from sheet.column_fit import FittedCell, fitted_widths
from sheet.declared.opening import FIRST_SENTENCE_ROW, Opening, free_name
from sheet.declared.page_plan import COMFORTABLE_SCALE
from sheet.declared.placed import ROWS_BETWEEN_PARTS, Placed, Spot, centimetres_across


UPRIGHT_CENTIMETRES = 17.5
STACKED_WIDENING = 1.2
ROWS_ON_A_PAGE = 40
ROWS_ON_A_WIDE_PAGE = 28
READING_CHARACTERS = 84
READING_PIXELS = READING_CHARACTERS * MAXIMUM_DIGIT_PIXELS
NARROWEST_MARGIN_PIXELS = READING_PIXELS / 8


@dataclass(frozen=True)
class Part:
    entry: object
    compile: Callable[[Spot], Placed]
    measured: Placed
    charts: tuple[tuple[str, dict], ...]
    rows: int
    sentence_count: int

    @property
    def title(self) -> str:
        return self.entry.title

    def rows_at(self, spot: Spot) -> int:
        return self.rows - self.measured.spot.rows_above + spot.rows_above

    @property
    def is_figures(self) -> bool:
        return not self.measured.has_header


@dataclass
class ViewSheet:
    name: str
    title: str
    parts: list[Part]
    opening: Opening | None = None
    input_cells: list[FittedCell] = field(default_factory=list)
    note_count: int = 0
    last_column: int = 1
    placed: list[Placed] = field(default_factory=list)

    def __post_init__(self):
        self.lead = self.parts[0] if self.opening is not None else None

    @property
    def spots(self) -> list[Spot]:
        spots, row = [], self.opening.first_part_row if self.opening is not None else FIRST_SENTENCE_ROW
        for part in self.parts:
            spots.append(Spot(self.name, row, has_heading=part.title != self.title, sentence_count=part.sentence_count, sentences_apart=FIRST_SENTENCE_ROW if part is self.lead else None, label_columns_more=self.columns_to_the_figures(part)))
            row = self.row_under(part, spots[-1])
        return [*spots[:-1], replace(spots[-1], closing_row=row if self.opening is not None else None)]

    def columns_to_the_figures(self, part: Part) -> int:
        if part.measured.has_header or self.has_inputs or self.holds_a_grid:
            return 0
        first_figures = [other.measured.first_figure_column for other in self.parts if other.measured.has_header]
        return max(min(first_figures, default=0) - part.measured.base_indexes.start, 0)

    def row_under(self, part: Part, spot: Spot) -> int:
        return spot.row + part.rows_at(spot) + ROWS_BETWEEN_PARTS

    @property
    def holds_a_grid(self) -> bool:
        return any(part.measured.grid is not None for part in self.parts)

    def has_room_for(self, part: Part) -> bool:
        if self.holds_a_grid or part.measured.grid is not None:
            return False
        next_row = self.row_under(self.parts[-1], self.spots[-1])
        if part.is_figures:
            return next_row <= ROWS_ON_A_PAGE
        across = stacked_centimetres([*self.parts, part])
        widest = max(other.measured.centimetres for other in (*self.parts, part))
        return across <= max(UPRIGHT_CENTIMETRES, widest * STACKED_WIDENING) and next_row + part.rows + self.note_count <= rows_on_a_page(across)

    @property
    def longest_view(self) -> Placed | None:
        *others, last = self.placed
        return last if last.has_header and not any(placed.has_header for placed in others) else None

    @property
    def title_count(self) -> int:
        return self.longest_view.label_count if self.longest_view is not None else 0

    @property
    def last_view_column(self) -> int:
        return max(2 if self.has_inputs else 1, *(placed.last_column for placed in self.placed))

    @property
    def has_inputs(self) -> bool:
        return self.opening is not None and self.opening.has_inputs

    @property
    def has_margin_column(self) -> bool:
        return self.last_column > self.last_view_column

    @property
    def texts(self) -> dict[tuple[int, int], object]:
        return {place: text for placed in self.placed for place, text in placed.texts.items()}

    def settle_columns(self, placed: list[Placed]) -> None:
        self.placed = placed
        has_text = (self.has_inputs or any(view.sentences or view.note_rows for view in placed)) and not any(view.has_long_text or view.grid is not None for view in placed)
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


def rows_on_a_page(centimetres: float) -> float:
    is_upright = centimetres * COMFORTABLE_SCALE <= UPRIGHT_CENTIMETRES
    return (ROWS_ON_A_PAGE if is_upright else ROWS_ON_A_WIDE_PAGE) / COMFORTABLE_SCALE


def stacked_centimetres(parts: list[Part]) -> float:
    widths: dict[int, float] = {}
    for column, width in (entry for part in parts for entry in part.measured.widths.items()):
        widths[column] = max(width, widths.get(column, 0))
    return centimetres_across(widths.values())


def view_sheets(parts: list[Part], opening: Opening, taken: set[str], input_cells: list[FittedCell], note_count: int) -> list[ViewSheet]:
    used, sheets = {name.casefold() for name in (*taken, opening.sheet)}, []
    for part in parts:
        if not sheets:
            sheets.append(ViewSheet(opening.sheet, opening.title, [part], opening, input_cells if opening.has_inputs else [], note_count))
        elif sheets[0].has_room_for(part):
            sheets[0].parts.append(part)
        elif sheets[-1].has_room_for(part):
            sheets[-1].parts.append(part)
        elif part.is_figures and sheets[-1] is sheets[0] and not sheets[0].holds_a_grid:
            sheets[0].parts.insert(0, part)
        elif part.is_figures and not sheets[-1].holds_a_grid:
            sheets[-1] = replace(sheets[-1], title=part.title, parts=[part, *sheets[-1].parts])
        else:
            sheets.append(ViewSheet(free_name(part.title, used), part.title, [part]))
            used.add(sheets[-1].name.casefold())
    return sheets
