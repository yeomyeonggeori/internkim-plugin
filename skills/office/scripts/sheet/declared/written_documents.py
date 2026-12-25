from __future__ import annotations

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from core.number_format import displayed
from sheet.declared import styles
from sheet.declared.document_page import DocumentPage
from sheet.declared.pages import set_page
from sheet.declared.source_tables import SourceTable
from sheet.declared.written_sheets import merge_across, new_sheet, within_sheet


def write_document(workbook: Workbook, page: DocumentPage, legend: str) -> None:
    sheet = new_sheet(workbook, page.sheet, None, styles.ROW_POINTS, shows_gridlines=False)
    for block in page.blocks():
        for column in range(block.first, block.last + 1):
            styles.dress(sheet.cell(block.row, column), block.style, block.horizontal, block.number_format, block.indent, block.wraps, block.vertical)
        sheet.cell(block.row, block.first).value = within_sheet(block.content, page.sheet)
        merge_across(sheet, block.row, block.first, block.last)
    for column, width in enumerate(page.widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    for row, height in page.heights().items():
        sheet.row_dimensions[row].height = height
    plan = page.plan
    set_page(sheet, plan, page.last_column, page.last_row)
    if plan.pages.count > 1:
        sheet.print_title_rows = f"{page.header_row}:{page.header_row}"
    if legend:
        styles.dress(sheet.cell(page.last_row + 2, 1, legend), styles.NOTE)


def shown_document(sheet: Worksheet, page: DocumentPage) -> dict:
    def shown(address: str) -> str:
        cell = sheet[address]
        return displayed(cell.value, cell.number_format).text

    def shown_table(table: SourceTable) -> dict:
        names = [column.name for column in table.columns]
        return {"title": table.name, "rows": [names, *([shown(table.cell(name, position)) for name in names] for position in range(len(table.rows)))]}

    totals, notes = page.document.totals, page.notes
    return {
        "title": page.document.title, "sheet": page.sheet,
        "facts": [[fact.name, shown(f"{get_column_letter(block.first)}{block.row}")] for fact, block in zip(page.facts, page.fact_values)],
        **shown_table(page.items), "title": page.document.title,
        "totals": [[step.name, shown(totals.cell(step.name, 0))] for step in page.steps],
        **({"tables": [shown_table(table) for table in page.document.tables]} if page.document.tables else {}),
        **({"notes": notes} if notes else {}),
    }
