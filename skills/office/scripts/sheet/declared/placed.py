from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cached_property

from openpyxl.utils import get_column_letter

from core.number_format import displayed
from core.units import PIXELS_PER_CENTIMETRE
from sheet.cell_room import column_pixels
from sheet.column_fit import MAXIMUM_WIDTH, MINIMUM_WIDTH, FittedCell, HeaderFit, fitted_widths, is_formula
from sheet.declared.grids import Grid
from sheet.declared.hierarchy import LINE, TOTAL, LineLevel
from sheet.declared.places import Place
from sheet.declared.plots import Mark, Point, Series
from sheet.declared.styles import BODY_POINTS, HEADER_POINTS
from sheet.declared.units import NumberFormat, Unit
from sheet.declared.vocabulary import COUNTED, PARTIAL_MARK, SUMMED
from sheet.workbook.display_width import display_width


TOTAL_WORDS = {
    "ko": {SUMMED: "합계", COUNTED: "합계", "average": "평균", "minimum": "최소", "maximum": "최대", "several": "전체"},
    "en": {SUMMED: "Total", COUNTED: "Total", "average": "Average", "minimum": "Minimum", "maximum": "Maximum", "several": "Overall"},
}
UNIT_WORDS = {"ko": "단위: {unit}", "en": "Unit: {unit}"}
MORE_LABELS = {"ko": " 외 {count}개", "en": " and {count} more"}
SHOWN_LABELS = 6
NARROWEST_BESIDE_A_GRID = 6
ROWS_BETWEEN_PARTS = 1


@dataclass(frozen=True)
class Spot:
    sheet: str = ""
    row: int = 1
    column: int = 1
    has_heading: bool = True
    sentences_apart: int | None = None
    sentence_count: int = 0
    rows_for_charts: int = 0
    closing_row: int | None = None
    label_columns_more: int = 0

    @property
    def first_sentence_row(self) -> int:
        return self.sentences_apart or self.row + int(self.has_heading)

    @property
    def rows_above(self) -> int:
        own_sentences = 0 if self.sentences_apart else self.sentence_count
        return int(self.has_heading) + own_sentences + int(own_sentences > 0)

    @property
    def caption_row(self) -> int:
        return self.row + self.rows_above

    def header_row(self, has_caption: bool) -> int:
        return self.caption_row + int(has_caption) + self.rows_for_charts


@dataclass
class Placed:
    spot: Spot
    title: str
    unit: str
    header_row: int
    body_rows: list
    total_row: int | None
    label_count: int
    base_columns: list
    total_column: int | None
    group_row: int | None = None
    cells: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)
    texts: dict = field(default_factory=dict)
    formats: dict = field(default_factory=dict)
    partial: set = field(default_factory=set)
    note_rows: list = field(default_factory=list)
    closing_rows: list = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
    groups: list = field(default_factory=list)
    has_even_columns: bool = False
    has_header: bool = True
    table_place: Place | None = None
    sentences: list = field(default_factory=list)
    row_levels: dict[int, LineLevel] = field(default_factory=dict)
    column_levels: dict[int, LineLevel] = field(default_factory=dict)
    plot: Callable | None = None
    limit_named: Callable[[str], Series | None] = lambda name: None
    period_choices: dict = field(default_factory=dict)
    text_columns: set[int] = field(default_factory=set)
    text_cells: set[tuple[int, int]] = field(default_factory=set)
    input_cells: set[tuple[int, int]] = field(default_factory=set)
    added_columns: dict[str, int] = field(default_factory=dict)
    units: dict[int, Unit] = field(default_factory=dict)
    language: str = "en"
    grid: Grid | None = None
    beneath_place: Place | None = None

    def __post_init__(self):
        if self.spot.has_heading:
            self.cells[(self.spot.row, self.spot.column)] = self.title
        if self.unit:
            self.cells[(self.spot.caption_row, self.spot.column)] = UNIT_WORDS[self.language].format(unit=self.unit)

    @property
    def sheet(self) -> str:
        return self.spot.sheet

    @property
    def first_column(self) -> int:
        return self.spot.column

    @property
    def last_column(self) -> int:
        return max(column for _, column in self.cells)

    @property
    def column_count(self) -> int:
        return self.last_column - self.first_column + 1

    @property
    def first_row(self) -> int:
        return min(row for row, _ in self.cells)

    @property
    def last_row(self) -> int:
        return max(row for row, _ in self.cells)

    @property
    def last_row_before_closing(self) -> int:
        return max(row for row, _ in self.cells if row not in self.closing_rows)

    @property
    def first_chart_row(self) -> int:
        if self.spot.rows_for_charts:
            return (self.group_row or self.header_row) - self.spot.rows_for_charts
        return self.last_row_before_closing + 1 + ROWS_BETWEEN_PARTS

    @property
    def spanning_rows(self) -> set[int]:
        return {*range(self.spot.row, self.header_row + int(not self.has_header)), *self.note_rows}

    @property
    def first_figure_column(self) -> int:
        return next((column for column in self.base_indexes if column not in self.text_columns), self.base_indexes.start)

    @property
    def label_columns(self) -> range:
        return range(self.first_column, self.first_column + self.label_count)

    @property
    def base_indexes(self) -> range:
        first = self.first_column + self.label_count
        return range(first, first + len(self.base_columns))

    @property
    def shown_values(self) -> dict:
        return self.values | self.texts

    @property
    def widths(self) -> dict[int, float]:
        return self.widths_fitting(is_tight=False)

    def widths_fitting(self, is_tight: bool) -> dict[int, float]:
        cells = (self.fitted_cell(row, column) for row, column in self.cells if row not in self.spanning_rows)
        narrowest = NARROWEST_BESIDE_A_GRID if self.grid is not None and is_tight else MINIMUM_WIDTH
        widths = fitted_widths(cells, {self.header_row}, HeaderFit(HEADER_POINTS / BODY_POINTS, is_tight), narrowest=narrowest)
        if self.grid is not None:
            widths |= dict.fromkeys(self.grid.columns, self.grid.width(self.grid_texts, is_tight))
        if self.has_even_columns and not is_tight:
            widths |= dict.fromkeys(self.base_indexes, max(widths.get(column, 0) for column in self.base_indexes))
        return widths

    @property
    def grid_texts(self) -> list[str]:
        return [self.shown_text(row, column) for row, column in self.cells if column in self.grid.columns and row not in self.spanning_rows]

    def shown_text(self, row: int, column: int) -> str:
        content, value = self.cells[(row, column)], self.shown_values.get((row, column))
        shown = value if value is not None else None if is_formula(content) else content
        code = self.formats[(row, column)].code if (row, column) in self.formats else "General"
        return "" if shown is None else displayed(float(shown) if isinstance(shown, Decimal) else shown, code).text

    @property
    def centimetres(self) -> float:
        return centimetres_across(self.widths.values())

    @property
    def has_long_text(self) -> bool:
        return any(isinstance(text, str) and display_width(text) > MAXIMUM_WIDTH for (_, column), text in self.texts.items() if column not in self.grid_columns)

    @property
    def grid_columns(self) -> range:
        return self.grid.columns if self.grid is not None else range(0)

    @property
    def rows_above_header(self) -> list[int]:
        return sorted({row for row, _, _ in self.grid.group_rows} | {self.grid.weekday_row} - {None} if self.grid is not None else {self.group_row} - {None})

    @property
    def shown_rows(self) -> list[int]:
        return [*self.rows_above_header, *([self.header_row] if self.has_header else []), *self.rows_with_total, *(self.grid.lines.values() if self.grid is not None else [])]

    @property
    def rows_with_total(self) -> list[int]:
        return self.body_rows + ([self.total_row] if self.total_row else [])

    def fitted_cell(self, row: int, column: int) -> FittedCell:
        number_format = self.formats.get((row, column))
        return FittedCell(row, column, self.cells[(row, column)], self.shown_values.get((row, column)), number_format.code if number_format else None, self.level_at(row, column).indent if column in self.label_columns else self.text_indent(column))

    def text_indent(self, column: int) -> int:
        return int(column in self.text_columns and column - 1 not in self.text_columns and column - 1 not in self.label_columns)

    def level_at(self, row: int, column: int) -> LineLevel:
        return self.row_levels.get(row) or self.column_levels.get(column) or LINE

    def repeats_label(self, row: int, column: int) -> bool:
        if self.label_count < 2 or column == self.label_columns[-1] or row not in self.body_rows[1:]:
            return False
        return all(self.cells[(row, label)] == self.cells[(row - 1, label)] for label in range(self.first_column, column + 1))

    @cached_property
    def rows_with_symbols(self) -> set[int]:
        money = [row for (row, _), shown_as in self.formats.items() if shown_as.symbol and row in self.rows_with_total]
        return {*sorted(money)[:1], self.total_row, *(row for row, level in self.row_levels.items() if level == TOTAL)}

    def display_format(self, row: int, column: int) -> str | None:
        shown_as = self.formats.get((row, column))
        if shown_as is None:
            return None
        return (shown_as if row in self.rows_with_symbols else shown_as.bare).code

    def put(self, row: int, column: int, content, number_format: NumberFormat | None = None, value: Decimal | None = None) -> None:
        self.cells[(row, column)] = content
        if number_format:
            self.formats[(row, column)] = number_format
        if value is not None:
            self.values[(row, column)] = value

    def point(self, row: int, column: int) -> Point:
        if self.cells.get((row, column)) is None:
            return Point()
        return Point(cell_name(row, column), self.values.get((row, column)), self.formats.get((row, column)), (row, column) in self.partial)


def centimetres_across(widths: Iterable[float]) -> float:
    return sum(column_pixels(width) for width in widths) / PIXELS_PER_CENTIMETRE


def cell_name(row: int, column: int) -> str:
    return f"{get_column_letter(column)}{row}"


def marked_partial(number_format: NumberFormat) -> NumberFormat:
    return number_format.marked(PARTIAL_MARK)


def shortened_list(labels: list[str], language: str) -> str:
    hidden = len(labels) - SHOWN_LABELS
    return ", ".join(labels[:SHOWN_LABELS]) + (MORE_LABELS[language].format(count=hidden) if hidden > 0 else "")
