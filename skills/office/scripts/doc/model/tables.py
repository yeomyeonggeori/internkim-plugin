from __future__ import annotations

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from core.units import MILLIMETRES_PER_INCH, TWIPS_PER_INCH


PLAIN_CELL_MARGINS = {"top": 1.0, "left": 1.8, "bottom": 1.0, "right": 1.8}
KEPT_TOGETHER_ROWS_MAXIMUM = 12
TABLE_PROPERTIES_AFTER_INDENT = ("w:tblBorders", "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook")
TABLE_PROPERTIES_AFTER_BORDERS = ("w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook")
TABLE_PROPERTIES_AFTER_MARGINS = ("w:tblLook", "w:tblCaption", "w:tblDescription")
CELL_PROPERTIES_AFTER_BORDERS = ("w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")
CELL_PROPERTIES_AFTER_MARGINS = ("w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")


def format_plain_table(table) -> None:
    table._tbl.tblPr.insert_element_before(margins_element("w:tblCellMar", PLAIN_CELL_MARGINS), *TABLE_PROPERTIES_AFTER_MARGINS)
    for row in table.rows:
        for cell in row.cells:
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
    for cell in table.rows[0].cells:
        for run in cell.paragraphs[0].runs:
            run.bold = True


def set_column_widths(table, widths_points: tuple[float, ...], indent_points: float = 0.0) -> None:
    table.autofit = False
    for column, width in zip(table.columns, widths_points):
        column.width = Pt(width)
        for cell in column.cells:
            cell.width = Pt(width)
    properties = table._tbl.tblPr
    whole = properties.find(qn("w:tblW"))
    whole.set(qn("w:type"), "dxa")
    whole.set(qn("w:w"), str(sum(round(points * 20) for points in widths_points)))
    if indent_points:
        indent = OxmlElement("w:tblInd", attrs={qn("w:w"): str(round(indent_points * 20)), qn("w:type"): "dxa"})
        properties.insert_element_before(indent, *TABLE_PROPERTIES_AFTER_INDENT)


def show_conditions(table, has_total: bool) -> None:
    look = table._tbl.tblPr.find(qn("w:tblLook"))
    if look is None:
        look = OxmlElement("w:tblLook")
        table._tbl.tblPr.append(look)
    look.attrib.clear()
    look.set(qn("w:val"), "0660" if has_total else "0620")
    shown = {"firstRow": True, "lastRow": has_total, "firstColumn": False, "lastColumn": False, "noHBand": True, "noVBand": True}
    for name, is_shown in shown.items():
        look.set(qn(f"w:{name}"), "1" if is_shown else "0")


def repeat_header_row(table) -> None:
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def keep_rows_together(table, maximum: int = KEPT_TOGETHER_ROWS_MAXIMUM) -> None:
    rows = list(table.rows)
    for row in rows:
        row._tr.get_or_add_trPr().insert(0, OxmlElement("w:cantSplit"))
    for row in rows[:-1] if len(rows) <= maximum else rows[:1]:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.keep_with_next = True


def set_cell_margins(cell, **millimetres: float) -> None:
    properties = cell._tc.get_or_add_tcPr()
    properties.insert_element_before(margins_element("w:tcMar", millimetres), *CELL_PROPERTIES_AFTER_MARGINS)


def margins_element(tag: str, millimetres: dict[str, float]):
    margins = OxmlElement(tag)
    for side in ("top", "left", "bottom", "right"):
        if side in millimetres:
            twips = round(millimetres[side] * TWIPS_PER_INCH / MILLIMETRES_PER_INCH)
            margins.append(OxmlElement(f"w:{side}", attrs={qn("w:w"): str(twips), qn("w:type"): "dxa"}))
    return margins
