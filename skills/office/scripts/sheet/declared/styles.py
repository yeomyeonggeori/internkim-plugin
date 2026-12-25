from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from sheet.operations.rules import HIGHLIGHT_FILL, HIGHLIGHT_FONT
from sheet.operations.styling import BORDER_COLOR, HEADER_FILL_COLOR, HEADING_FONT_SIZE, TOTAL_FILL_COLOR, TOTAL_RULE_COLOR


INPUT_FILL_COLOR = "FFF2CC"
INPUT_FONT_COLOR = "0000FF"
VIEW_TITLE_FONT_SIZE = 12
NOTE_FONT_SIZE = 9


def side(color: str) -> Side:
    return Side(style="thin", color=color)


def ruled(top: str = BORDER_COLOR) -> Border:
    plain = side(BORDER_COLOR)
    return Border(left=plain, right=plain, top=side(top), bottom=plain)


def filled(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def style_title(cell, size: int = HEADING_FONT_SIZE) -> None:
    cell.font = Font(bold=True, size=size)
    cell.alignment = Alignment(vertical="center")


def style_header(cell, horizontal: str, indent: int = 0) -> None:
    cell.font = Font(bold=True)
    cell.fill = filled(HEADER_FILL_COLOR)
    cell.border = ruled()
    cell.alignment = Alignment(horizontal=horizontal, vertical="center", wrap_text=True, indent=indent)


def style_label(cell, indent: int = 0) -> None:
    cell.border = ruled()
    cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=isinstance(cell.value, str), indent=indent)


def style_number(cell, number_format_text: str | None) -> None:
    cell.border = ruled()
    cell.alignment = Alignment(horizontal="right", vertical="top")
    if number_format_text:
        cell.number_format = number_format_text


def style_total(cell, starts_block: bool) -> None:
    cell.font = Font(bold=True)
    cell.fill = filled(TOTAL_FILL_COLOR)
    cell.border = ruled(TOTAL_RULE_COLOR if starts_block else BORDER_COLOR)


def style_input(cell) -> None:
    cell.fill = filled(INPUT_FILL_COLOR)
    cell.font = Font(color=INPUT_FONT_COLOR)


def style_blank_input(cell) -> None:
    cell.fill = filled(INPUT_FILL_COLOR)


def style_note(cell) -> None:
    cell.font = Font(italic=True, size=NOTE_FONT_SIZE)
    cell.alignment = Alignment(vertical="top", wrap_text=True)


def style_mark_legend(cell) -> None:
    cell.font = Font(size=NOTE_FONT_SIZE, color=HIGHLIGHT_FONT)
    cell.fill = filled(HIGHLIGHT_FILL)
    cell.alignment = Alignment(horizontal="left")
