from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from functools import partial
from math import ceil, inf

from openpyxl.styles.fonts import DEFAULT_FONT
from openpyxl.utils import get_column_letter

from core.number_format import displayed
from fonts.preview import keeps_named_widths
from sheet.cell_room import CELL_PADDING_PIXELS, MAXIMUM_DIGIT_PIXELS, column_pixels, column_width, drawn_pixels, font_request
from sheet.workbook.display_width import display_width


MINIMUM_WIDTH = 10
MAXIMUM_WIDTH = 40
CELL_PADDING = 2
INDENT_WIDTH = 2
LINE_POINTS = 15
ONE_LINE_HEADER_WIDTH = 10
TWO_LINE_HEADER_WIDTH = 18
MOST_HEADER_LINES = 3
WIDEST_FONT_SHARE = 1.15
SPACE_BETWEEN_HEADERS = 10
WIDEST_STAND_IN_SHARE = 1.08
WHOLE_PIXEL_SHARE = 1.04


Measure = Callable[[str], float]


def text_characters(text: str) -> float:
    return max(display_width(text), drawn_pixels(font_request(DEFAULT_FONT), text) / MAXIMUM_DIGIT_PIXELS)


def header_floor(text: str) -> int:
    if display_width(text) <= ONE_LINE_HEADER_WIDTH:
        return display_width(text)
    on_two_lines = narrowest_width(text, 2)
    return on_two_lines if on_two_lines <= TWO_LINE_HEADER_WIDTH else narrowest_width(text, MOST_HEADER_LINES)


def narrowest_width(text: str, lines: int) -> int:
    width = max((ceil(text_characters(word)) for word in str(text).split()), default=0)
    while len(wrapped_lines(text, width)) > lines:
        width += 1
    return width


def wrapped_lines(text: str, capacity: float, measure: Measure = text_characters) -> list[str]:
    return [line for paragraph in str(text).split("\n") for line in paragraph_lines(paragraph, max(capacity, 1), measure)]


def paragraph_lines(paragraph: str, capacity: float, measure: Measure) -> list[str]:
    lines = [""]
    for piece in (piece for word in paragraph.split(" ") for piece in pieces_within(word, capacity, measure)):
        joined = f"{lines[-1]} {piece}" if lines[-1] else piece
        if lines[-1] and measure(joined) > capacity:
            lines.append(piece)
        else:
            lines[-1] = joined
    return lines


def pieces_within(word: str, capacity: float, measure: Measure) -> list[str]:
    if measure(word) <= capacity:
        return [word]
    pieces, current = [], ""
    for character in word:
        if current and measure(current + character) > capacity:
            pieces.append(current)
            current = ""
        current += character
    return pieces + [current]


def width_clear_of_the_next(cell, width: float) -> float:
    measure = partial(drawn_pixels, font_request(cell.font))
    room = column_pixels(width) - 2 * CELL_PADDING_PIXELS
    needed = max(map(measure, wrapped_lines(cell.value, room, measure))) + SPACE_BETWEEN_HEADERS
    if needed <= room:
        return width
    return width_clear_of_the_next(cell, ceil(needed + 2 * CELL_PADDING_PIXELS + 1) / MAXIMUM_DIGIT_PIXELS)


def drawn_line_count(font, text: str, pixels: float) -> int:
    return len(drawn_lines(font, text, pixels))


def drawn_lines(font, text: str, pixels: float) -> list[str]:
    request = font_request(font)
    share = WHOLE_PIXEL_SHARE if keeps_named_widths(request, text) else WIDEST_STAND_IN_SHARE
    return wrapped_lines(text, pixels - 2 * CELL_PADDING_PIXELS, lambda part: drawn_pixels(request, part) * share)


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
            return text_characters(self.shown or "")
        return display_width(displayed(self.shown, self.number_format).text) * WIDEST_FONT_SHARE


@dataclass(frozen=True)
class HeaderFit:
    font_share: float = 1.0
    is_tight: bool = False

    def width(self, text: str) -> float:
        characters = narrowest_width(text, MOST_HEADER_LINES) if self.is_tight else header_floor(text)
        return characters * WIDEST_FONT_SHARE * self.font_share


def fitted_widths(cells: Iterable[FittedCell], header_rows: frozenset | set, header: HeaderFit = HeaderFit(), widest: float = MAXIMUM_WIDTH) -> dict[int, float]:
    widths: dict[int, float] = {}
    for cell in cells:
        if cell.content is None and cell.value is None:
            continue
        needed = (header.width(str(cell.content)) if cell.row in header_rows else cell.shown_width) + padding(cell.indent)
        widths[cell.column] = min(max(widths.get(cell.column, MINIMUM_WIDTH), ceil(needed * MAXIMUM_DIGIT_PIXELS) / MAXIMUM_DIGIT_PIXELS), widest)
    return widths


def title_width(cell) -> float:
    return display_width(cell.value) * cell.font.size / DEFAULT_FONT.size * WIDEST_FONT_SHARE + CELL_PADDING


def padding(indent: float | None) -> float:
    return CELL_PADDING + INDENT_WIDTH * (indent or 0)


def written_cells(rows: Iterable[tuple], computed: dict[tuple[int, int], object]) -> Iterable[FittedCell]:
    return (FittedCell(cell.row, cell.column, cell.value, computed.get((cell.row, cell.column)), cell.number_format, cell.alignment.indent) for row in rows for cell in row)


def fit_columns(sheet, overflowing_rows: set, header_rows: frozenset = frozenset(), header: HeaderFit = HeaderFit(), computed: dict[tuple[int, int], object] | None = None) -> None:
    cells = (cell for cell in written_cells(sheet.iter_rows(), computed or {}) if cell.row not in overflowing_rows)
    for column, width in fitted_widths(cells, header_rows, header).items():
        sheet.column_dimensions[get_column_letter(column)].width = width


def unwrapped_widths(rows: Iterable[tuple]) -> dict[int, float]:
    return fitted_widths(written_cells(rows, {}), frozenset(), widest=inf)


def fit_row_height(sheet, cells: tuple, spans: dict[int, int]) -> None:
    needed = 1
    for cell in cells:
        if not isinstance(cell.value, str) or is_formula(cell.value) or not cell.alignment.wrap_text:
            continue
        capacity = sum(column_width(sheet, cell.column + offset) for offset in range(spans.get(cell.column, 1))) - padding(cell.alignment.indent)
        needed = max(needed, len(wrapped_lines(cell.value, capacity * DEFAULT_FONT.size / cell.font.size)))
    if needed > 1:
        sheet.row_dimensions[cells[0].row].height = LINE_POINTS * needed + 3


def fit_table_rows(sheet, first_row: int, last_row: int) -> None:
    for cells in sheet.iter_rows(min_row=first_row, max_row=last_row):
        fit_row_height(sheet, cells, {})
