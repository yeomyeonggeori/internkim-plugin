from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from openpyxl.styles.fonts import DEFAULT_FONT
from openpyxl.utils import get_column_letter

from core.number_format import displayed
from sheet.workbook.display_width import character_width, display_width


MINIMUM_WIDTH = 10
MAXIMUM_WIDTH = 40
CELL_PADDING = 2
INDENT_WIDTH = 2
LINE_POINTS = 15
ONE_LINE_HEADER_WIDTH = 10
TWO_LINE_HEADER_WIDTH = 18
MOST_HEADER_LINES = 3
WIDEST_FONT_SHARE = 1.15


def header_floor(text: str) -> int:
    if display_width(text) <= ONE_LINE_HEADER_WIDTH:
        return display_width(text)
    on_two_lines = narrowest_width(text, 2)
    return on_two_lines if on_two_lines <= TWO_LINE_HEADER_WIDTH else narrowest_width(text, MOST_HEADER_LINES)


def narrowest_width(text: str, lines: int) -> int:
    width = max((display_width(word) for word in str(text).split()), default=0)
    while wrapped_line_count(text, width) > lines:
        width += 1
    return width


def wrapped_line_count(text: str, capacity: int) -> int:
    lines = 0
    for paragraph in str(text).split("\n"):
        lines += wrapped_paragraph_lines(paragraph, max(capacity, 1))
    return max(lines, 1)


def wrapped_paragraph_lines(paragraph: str, capacity: int) -> int:
    lines, used = 1, 0
    for word in paragraph.split(" "):
        for piece in pieces_within(word, capacity):
            size = display_width(piece)
            separator = 1 if used else 0
            if used and used + separator + size > capacity:
                lines, used, separator = lines + 1, 0, 0
            used += separator + size
    return lines


def pieces_within(word: str, capacity: int) -> list[str]:
    pieces, current, size = [], "", 0
    for character in word:
        width = character_width(character)
        if current and size + width > capacity:
            pieces.append(current)
            current, size = "", 0
        current, size = current + character, size + width
    return pieces + [current]


def column_width(sheet, column: int) -> float:
    return sheet.column_dimensions[get_column_letter(column)].width or MINIMUM_WIDTH


def is_formula(value: object) -> bool:
    return isinstance(value, str) and value.startswith("=")


@dataclass(frozen=True)
class FittedCell:
    row: int
    column: int
    content: object
    value: object
    number_format: str | None
    indent: int = 0

    @property
    def shown(self) -> object:
        if self.value is not None:
            return float(self.value) if isinstance(self.value, Decimal) else self.value
        return None if is_formula(self.content) else self.content

    @property
    def shown_width(self) -> float:
        if self.shown is None or isinstance(self.shown, str):
            return display_width(self.shown or "")
        return display_width(displayed(self.shown, self.number_format).text) * WIDEST_FONT_SHARE


@dataclass(frozen=True)
class HeaderFit:
    font_share: float = 1.0
    is_tight: bool = False

    def width(self, text: str) -> float:
        characters = narrowest_width(text, MOST_HEADER_LINES) if self.is_tight else header_floor(text)
        return characters * WIDEST_FONT_SHARE * self.font_share


def fitted_widths(cells: Iterable[FittedCell], header_rows: frozenset | set, header: HeaderFit = HeaderFit()) -> dict[int, float]:
    widths: dict[int, float] = {}
    for cell in cells:
        if cell.content is None and cell.value is None:
            continue
        needed = (header.width(str(cell.content)) if cell.row in header_rows else cell.shown_width) + padding(cell.indent)
        widths[cell.column] = min(max(widths.get(cell.column, MINIMUM_WIDTH), needed), MAXIMUM_WIDTH)
    return widths


def title_width(cell) -> float:
    return display_width(cell.value) * cell.font.size / DEFAULT_FONT.size * WIDEST_FONT_SHARE + CELL_PADDING


def padding(indent: float | None) -> float:
    return CELL_PADDING + INDENT_WIDTH * (indent or 0)


def fit_columns(sheet, overflowing_rows: set, header_rows: frozenset = frozenset(), header: HeaderFit = HeaderFit()) -> None:
    cells = (FittedCell(cell.row, cell.column, cell.value, None, cell.number_format, cell.alignment.indent) for row in sheet.iter_rows() for cell in row if cell.row not in overflowing_rows)
    for column, width in fitted_widths(cells, header_rows, header).items():
        sheet.column_dimensions[get_column_letter(column)].width = width


def fit_row_height(sheet, cells: tuple, spans: dict[int, int]) -> None:
    needed = 1
    for cell in cells:
        if not isinstance(cell.value, str) or is_formula(cell.value) or not cell.alignment.wrap_text:
            continue
        capacity = sum(column_width(sheet, cell.column + offset) for offset in range(spans.get(cell.column, 1))) - padding(cell.alignment.indent)
        needed = max(needed, wrapped_line_count(cell.value, int(capacity * DEFAULT_FONT.size / cell.font.size)))
    if needed > 1:
        sheet.row_dimensions[cells[0].row].height = LINE_POINTS * needed + 3


def fit_table_rows(sheet, first_row: int, last_row: int) -> None:
    for cells in sheet.iter_rows(min_row=first_row, max_row=last_row):
        fit_row_height(sheet, cells, {})
