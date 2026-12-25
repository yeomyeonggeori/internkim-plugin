from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from openpyxl.utils import get_column_letter

from core.units import PIXELS_PER_CENTIMETRE
from sheet.column_fit import MINIMUM_WIDTH, FittedCell, fitted_widths
from sheet.declared.plots import Point
from sheet.declared.vocabulary import COUNTED, PARTIAL_MARK, SUMMED
from sheet.preview.pages import column_pixels


TOTAL_WORDS = {
    "ko": {SUMMED: "합계", COUNTED: "합계", "average": "평균", "minimum": "최소", "maximum": "최대", "several": "전체"},
    "en": {SUMMED: "Total", COUNTED: "Total", "average": "Average", "minimum": "Minimum", "maximum": "Maximum", "several": "Overall"},
}
MORE_LABELS = {"ko": " 외 {count}개", "en": " and {count} more"}
SHOWN_LABELS = 6


@dataclass(frozen=True)
class Mark:
    text: str
    range: str
    formula: str
    marked: list[str]


@dataclass
class Placed:
    sheet: str
    title: str
    title_row: int
    header_row: int
    body_rows: list
    total_row: int | None
    label_count: int
    base_columns: list
    total_column: int | None
    group_row: int | None = None
    cells: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)
    formats: dict = field(default_factory=dict)
    partial: set = field(default_factory=set)
    note_rows: list = field(default_factory=list)
    mark_rows: list = field(default_factory=list)
    result_lines: set = field(default_factory=set)
    marks: list = field(default_factory=list)
    groups: list = field(default_factory=list)
    has_even_columns: bool = False
    finding_rows: list = field(default_factory=list)
    found: dict = field(default_factory=dict)
    plot: Callable | None = None
    period_choices: dict = field(default_factory=dict)

    @property
    def width(self) -> int:
        return max(column for _, column in self.cells)

    @property
    def last_row(self) -> int:
        return max(row for row, _ in self.cells)

    @property
    def spanning_rows(self) -> set[int]:
        return {row for row in (self.title_row, self.group_row, *self.note_rows, *self.mark_rows) if row}

    @property
    def base_indexes(self) -> range:
        return range(self.label_count + 1, self.label_count + len(self.base_columns) + 1)

    @property
    def shown_values(self) -> dict:
        return self.values | {(row, 2): str(period) for row, period in self.found.items()}

    @property
    def widths(self) -> dict[int, float]:
        cells = (FittedCell(row, column, content, self.shown_values.get((row, column)), self.formats.get((row, column))) for (row, column), content in self.cells.items() if row not in self.spanning_rows)
        widths = fitted_widths(cells, {self.header_row})
        if self.has_even_columns:
            widths |= dict.fromkeys(self.base_indexes, max(widths.get(column, MINIMUM_WIDTH) for column in self.base_indexes))
        return widths

    @property
    def centimetres(self) -> float:
        return centimetres_across(self.widths.values())

    @property
    def rows_with_total(self) -> list[int]:
        return self.body_rows + ([self.total_row] if self.total_row else [])

    def put(self, row: int, column: int, content, number_format_text: str | None = None, value: Decimal | None = None) -> None:
        self.cells[(row, column)] = content
        if number_format_text:
            self.formats[(row, column)] = number_format_text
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


def marked_partial(number_format_text: str) -> str:
    return f'{number_format_text}"{PARTIAL_MARK}"'


def shortened_list(labels: list[str], language: str) -> str:
    hidden = len(labels) - SHOWN_LABELS
    return ", ".join(labels[:SHOWN_LABELS]) + (MORE_LABELS[language].format(count=hidden) if hidden > 0 else "")
