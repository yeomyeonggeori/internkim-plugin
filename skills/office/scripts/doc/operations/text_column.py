from __future__ import annotations

from docx.oxml.ns import qn
from docx.shared import Twips
from docx.table import Table

from doc.operations.tables import grid_width, resize_table


ROUNDING_TWIPS = 20


def text_column_twips(section) -> int:
    if section.page_width is None:
        return 0
    return round((section.page_width - (section.left_margin or 0) - (section.right_margin or 0)) / Twips(1))


def follow_text_column(document, section, width_before: int) -> None:
    width = text_column_twips(section)
    if width == width_before:
        return
    for block in section.iter_inner_content():
        if isinstance(block, Table) and is_as_wide(grid_width(block), width_before):
            resize_table(block, width)
    if all(text_column_twips(other) == width for other in document.sections):
        move_right_tabs(document.styles.element, width_before, width)


def is_as_wide(width: int, column_width: int) -> bool:
    return abs(width - column_width) <= ROUNDING_TWIPS


def move_right_tabs(styles, width_before: int, width: int) -> None:
    for tab in styles.iter(qn("w:tab")):
        if tab.get(qn("w:val")) == "right" and is_as_wide(int(tab.get(qn("w:pos"), "0")), width_before):
            tab.set(qn("w:pos"), str(width))
