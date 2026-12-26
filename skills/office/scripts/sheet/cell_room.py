from __future__ import annotations

import functools
import math
import re

from openpyxl.styles.fonts import DEFAULT_FONT
from openpyxl.utils import column_index_from_string

from core.excel_limits import MAXIMUM_ROW_POINTS
from core.number_format import displayed
from fonts.preview import FontRegistry, FontRequest
from fonts.registry import OFFICE_KOREAN_FAMILY, shipped_family


MAXIMUM_DIGIT_PIXELS = 7
CELL_PADDING_PIXELS = 2
INDENT_PIXELS = 9
SPACE_BESIDE_A_VALUE = 1
# ECMA-376 Part 1, 18.3.1.81 sheetFormatPr: a column without a width holds eight characters, and Excel rounds that up to 64 pixels
DEFAULT_COLUMN_PIXELS = 64
DEFAULT_ROW_POINTS = 15
DIGIT = re.compile(r"[0-9]")
WIDEST_DIGIT = "0"
FONTS = FontRegistry()


def column_pixels(characters: float) -> float:
    return int(((256 * characters + int(128 / MAXIMUM_DIGIT_PIXELS)) / 256) * MAXIMUM_DIGIT_PIXELS)


def default_column_width(worksheet) -> float:
    return worksheet.sheet_format.defaultColWidth or DEFAULT_COLUMN_PIXELS / MAXIMUM_DIGIT_PIXELS


def row_points(worksheet) -> float:
    return worksheet.sheet_format.defaultRowHeight or DEFAULT_ROW_POINTS


def raised_row_points(worksheet, font_points: float, lines: int = 1) -> float:
    return min(max(row_points(worksheet), DEFAULT_ROW_POINTS * font_points / DEFAULT_FONT.sz * lines), MAXIMUM_ROW_POINTS)


def column_span(dimension) -> tuple[int, int]:
    first = dimension.min or column_index_from_string(dimension.index)
    return first, dimension.max or first


def covering_dimensions(worksheet, column: int) -> list:
    spans = ((dimension, column_span(dimension)) for dimension in worksheet.column_dimensions.values())
    return [dimension for dimension, (first, last) in spans if first <= column <= last]


def column_width(worksheet, column: int) -> float:
    return next((dimension.width for dimension in covering_dimensions(worksheet, column) if dimension.width), default_column_width(worksheet))


def is_hidden_column(worksheet, column: int) -> bool:
    return any(dimension.hidden for dimension in covering_dimensions(worksheet, column))


def font_request(font, scale: float = 1.0) -> FontRequest:
    name = font.name or DEFAULT_FONT.name
    return FontRequest(name, name if shipped_family(name) is not None else OFFICE_KOREAN_FAMILY, (font.sz or DEFAULT_FONT.sz) * scale, bool(font.b))


@functools.lru_cache(maxsize=65536)
def drawn_pixels(request: FontRequest, text: str) -> float:
    return FONTS.width(request, text)


def on_one_line(text: str) -> str:
    return text.replace("\n", "")


def needed_width(font, text: str) -> int:
    return math.ceil((drawn_pixels(font_request(font), text) + 2 * CELL_PADDING_PIXELS) / MAXIMUM_DIGIT_PIXELS)


def is_general(number_format: str) -> bool:
    return number_format.strip().casefold() in ("general", "")


def widest_number(value, number_format: str) -> str | None:
    is_rounded_to_fit = is_general(number_format) and isinstance(value, float)
    shown = displayed(round(value) if is_rounded_to_fit else value, number_format)
    return DIGIT.sub(WIDEST_DIGIT, shown.text) if shown.is_number else None


def style_key(cell) -> bytes:
    return cell._style.tobytes() if cell._style else b""
