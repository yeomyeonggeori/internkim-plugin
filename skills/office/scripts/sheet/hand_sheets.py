from __future__ import annotations

from collections.abc import Iterator
from copy import copy
from itertools import groupby

from core.office_result import OfficeFailure
from sheet.column_fit import HeaderFit, fit_columns, fit_row_height
from sheet.declared import styles
from sheet.declared.page_plan import page_plan
from sheet.declared.pages import KEY_COLUMNS, MOST_ROWS_WITHOUT_FREEZING, columns_on_pages, set_page
from sheet.declared.written_sheets import merge_across, title_row_points
from sheet.formulas.dependencies import Region, cell_region
from sheet.formulas.references import formula_function_names, formula_references
from sheet.operations.styling import holds_numbers, is_filled, is_number
from sheet.preview.pages import sheet_row_pixels
from sheet.sheet_definitions import CELL_STYLES, LOOK_FIXED


UNDRESSED = "Normal"
GENERAL = "General"
LONGEST_HEADING = 60
ADDING_FUNCTIONS = frozenset(("SUM", "SUBTOTAL"))
LOOK_FIELDS = ("bold", "italic", "underline", "fontSize", "fontName", "fontColor", "fill", "border", "borderStyle", "borderColor")
Row = list


def hand_made_sheets(workbook, compiled: frozenset[str], known: frozenset[str]) -> list:
    return [sheet for sheet in workbook.worksheets if sheet.title not in compiled and (sheet.title not in known or any(cell.style in CELL_STYLES.values() for cell in sheet._cells.values()))]


def refuse_own_look(sheet, operation: dict, location: str) -> None:
    own = next((name for name in LOOK_FIELDS if name in operation), None)
    if own is not None:
        raise OfficeFailure(LOOK_FIXED.issue(f"{location}: {sheet.title!r} takes the look of the workbook it stands in, so {own} cannot be set there", f"{location}.{own}", f'leave it out, or name what the cells are: "style": {" | ".join(CELL_STYLES)}'))


def dress_sheet(sheet, model) -> None:
    blocks = list(filled_blocks(sheet))
    if not blocks:
        return
    for index, block in enumerate(blocks):
        dress_block(sheet, block, is_first=index == 0, stands_over_table=index + 1 < len(blocks) and is_table(blocks[index + 1]))
    set_up(sheet, model, header_row=next((block[0][0].row for block in blocks if is_table(block)), 0))


def filled_blocks(sheet) -> Iterator[list[Row]]:
    rows = [[cell for cell in row if is_filled(cell.value)] for row in sheet.iter_rows()]
    for has_cells, group in groupby(rows, key=bool):
        block = list(group) if has_cells else []
        while block and len(block) > 1 and len(block[0]) == 1:
            yield [block.pop(0)]
        if block:
            yield block


def is_table(block: list[Row]) -> bool:
    return len(block) > 1 and max(map(len, block)) > 1


def dress_block(sheet, block: list[Row], is_first: bool, stands_over_table: bool) -> None:
    if is_table(block):
        dress_table(sheet, block)
        return
    for row in block:
        text = row[0]
        if is_first and text.row == block[0][0].row and len(row) == 1:
            dress(text, styles.TITLE)
            sheet.row_dimensions[text.row].height = title_row_points(text)
        elif stands_over_table and len(str(text.value)) <= LONGEST_HEADING:
            dress(text, styles.HEADING)
        else:
            dress(text, styles.NOTE, wraps=True)
            merge_across(sheet, text.row, text.column, sheet.max_column)


def dress_table(sheet, block: list[Row]) -> None:
    columns = [cell.column for row in block for cell in row]
    first_row, last_row = block[0][0].row, block[-1][0].row
    read = [region for row in sheet.iter_rows() for cell in row if cell.data_type == "f" for region in regions_read(cell)]
    for row in sheet.iter_rows(min_row=first_row, max_row=last_row, min_col=min(columns), max_col=max(columns)):
        style = styles.HEADER if row[0].row == first_row else styles.TOTAL if row[0].row == last_row and adds_up(row) else styles.LINE
        for cell in row:
            stands_right = holds_numbers(sheet.cell(first_row + 1, cell.column) if style == styles.HEADER else cell)
            is_input = style == styles.LINE and is_number(cell.value) and any(region.contains(sheet.title.casefold(), cell.row, cell.column) for region in read)
            dress(cell, styles.INPUT if is_input else style, "right" if stands_right else "left", own_format(cell), wraps=not stands_right)


def adds_up(row: tuple) -> bool:
    return any(cell.data_type == "f" and ADDING_FUNCTIONS.intersection(formula_function_names(cell.value)) for cell in row)


def regions_read(cell) -> Iterator[Region]:
    return (region for reference in formula_references(cell.value) if (region := cell_region(reference, cell.parent.title)) is not None)


def own_format(cell) -> str | None:
    if cell.data_type != "f" or cell.number_format != GENERAL:
        return None
    sheets = {sheet.title.casefold(): sheet for sheet in cell.parent.parent.worksheets}
    formats = (sheets[region.sheet].cell(region.min_row, region.min_column).number_format for region in regions_read(cell) if region.sheet in sheets)
    return next((shown_as for shown_as in formats if shown_as != GENERAL), None)


def dress(cell, style: str, horizontal: str = "left", number_format: str | None = None, wraps: bool = False) -> None:
    if cell.style == UNDRESSED:
        styles.dress(cell, style, horizontal, number_format, wraps=wraps)


def set_up(sheet, model, header_row: int) -> None:
    last_row, last_column = sheet.max_row, sheet.max_column
    texts_across = {row for row in range(1, last_row + 1) if any(cell.style in (styles.TITLE, styles.HEADING, styles.NOTE) for cell in sheet[row])}
    sheet.sheet_view.showGridLines = False
    sheet.sheet_format.defaultRowHeight, sheet.sheet_format.customHeight = styles.ROW_POINTS, True
    fit_columns(sheet, texts_across, frozenset({header_row}), HeaderFit(styles.HEADER_POINTS / styles.BODY_POINTS, is_tight=True))
    spans = {merged.min_row: {merged.min_col: merged.max_col - merged.min_col + 1} for merged in sheet.merged_cells.ranges}
    for cells in sheet.iter_rows(min_row=2):
        fit_row_height(sheet, cells, spans.get(cells[0].row, {}))
    if header_row and last_row - header_row > MOST_ROWS_WITHOUT_FREEZING and not sheet.freeze_panes:
        sheet.freeze_panes = f"A{header_row + 1}"
    columns = columns_on_pages(sheet, last_column, KEY_COLUMNS)
    heights = {row: sheet_row_pixels(sheet, row) for row in range(1, last_row + 1)}
    set_page(sheet, page_plan(columns.width, [(1, last_row)], heights, pages_wide=columns.count), last_column, last_row, columns)
    sheet.oddFooter = copy(model.oddFooter)
