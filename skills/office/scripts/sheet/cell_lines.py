from __future__ import annotations

from collections.abc import Callable
from functools import partial
from unicodedata import category

from openpyxl.styles.fonts import DEFAULT_FONT

from core.text_script import is_breaking_space, is_ideograph
from fonts.preview import FontRequest
from sheet.cell_room import CELL_PADDING_PIXELS, INDENT_PIXELS, drawn_pixels, font_request, raised_row_points


HYPHEN = "-"
OPENING_MARKS = ("Ps", "Pi")
CLOSING_MARKS = ("Pe", "Pf", "Po")


Measure = Callable[[str], float]


def cell_lines(request: FontRequest, text: str, width: float, indent: float | None = None) -> list[str]:
    return wrapped_lines(text, width - 2 * CELL_PADDING_PIXELS - INDENT_PIXELS * (indent or 0), partial(drawn_pixels, request))


def drawn_points(worksheet, cell, wrapped_text: str | None, width: float) -> float:
    lines = 1 if wrapped_text is None else len(cell_lines(font_request(cell.font), wrapped_text, width, cell.alignment.indent))
    return raised_row_points(worksheet, cell.font.sz or DEFAULT_FONT.sz, lines)


def wrapped_lines(text: str, capacity: float, measure: Measure) -> list[str]:
    return [line for paragraph in str(text).split("\n") for line in paragraph_lines(paragraph, max(capacity, 1), measure)]


def paragraph_lines(paragraph: str, capacity: float, measure: Measure) -> list[str]:
    if measure(paragraph) <= capacity:
        return [paragraph]
    lines = [""]
    for piece in (part for piece in breakable_pieces(paragraph) for part in parts_within(piece, capacity, measure)):
        if lines[-1] and measure((lines[-1] + piece).rstrip()) > capacity:
            lines.append(piece)
        else:
            lines[-1] += piece
    return [line.rstrip() for line in lines]


def breakable_pieces(paragraph: str) -> list[str]:
    pieces = [""]
    for character in paragraph:
        if pieces[-1] and can_break_between(pieces[-1][-1], character):
            pieces.append(character)
        else:
            pieces[-1] += character
    return pieces


# Excel for Microsoft 365 ends a line after a space or a hyphen, keeps a Korean word whole and cuts a word wider than its column (developer0hye/office2pdf issues 2715 and 2829)
def can_break_between(before: str, after: str) -> bool:
    if is_breaking_space(after):
        return False
    if is_breaking_space(before) or before == HYPHEN != after:
        return True
    return (is_ideograph(before) or is_ideograph(after)) and category(before) not in OPENING_MARKS and category(after) not in CLOSING_MARKS


def parts_within(piece: str, capacity: float, measure: Measure) -> list[str]:
    if measure(piece.rstrip()) <= capacity:
        return [piece]
    parts = [""]
    for character in piece:
        if parts[-1] and measure((parts[-1] + character).rstrip()) > capacity:
            parts.append(character)
        else:
            parts[-1] += character
    return parts
