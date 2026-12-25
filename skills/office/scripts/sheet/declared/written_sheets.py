from __future__ import annotations

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from sheet.cell_room import column_width
from sheet.column_fit import HeaderFit, fit_columns, fit_row_height, fit_table_rows, title_width
from sheet.declared.hierarchy import DETAIL, LINE, RESULT, SUBTOTAL, TOTAL
from sheet.declared.layout import ViewSheet
from sheet.declared.placed import Finding, Placed, marked_partial
from sheet.declared.source_tables import FIRST_ROW, HEADER_ROW, SourceTable
from sheet.declared import styles
from sheet.declared.styles import dress
from sheet.declared.units import DAY_FORMAT


TITLE_ROW_POINTS = 34
TABLE_ROW_POINTS = 17
LABEL_ROW_POINTS = 17
FIGURE_ROW_POINTS = 25
SPACE_ROW_POINTS = 12
ROWS_BEFORE_NOTE = 2
OPEN_CELL_NOTES = {
    "ko": "색이 든 칸은 값이 없는 칸입니다. 채우면 이 칸을 읽는 계산이 따라 바뀝니다.",
    "en": "A tinted cell has no value yet. Fill it in, and the figures that read it follow.",
}
STYLE_OF_LEVEL = {DETAIL: styles.DETAIL, LINE: styles.LINE, SUBTOTAL: styles.SUBTOTAL, RESULT: styles.SUBTOTAL, TOTAL: styles.TOTAL}
STYLE_OF_LEVEL_TOTAL = {DETAIL: styles.LINE, LINE: styles.SUBTOTAL, SUBTOTAL: styles.SUBTOTAL, RESULT: styles.SUBTOTAL, TOTAL: styles.TOTAL}


def new_sheet(workbook: Workbook, name: str, title: str | None, row_points: float, shows_gridlines: bool):
    sheet = workbook.create_sheet(name)
    sheet.sheet_format.defaultRowHeight = row_points
    sheet.sheet_format.customHeight = True
    sheet.sheet_view.showGridLines = shows_gridlines
    if title:
        dress(sheet.cell(1, 1, title), styles.TITLE)
        sheet.row_dimensions[1].height = TITLE_ROW_POINTS
    return sheet


def write_source_table(workbook: Workbook, table: SourceTable, compiler) -> None:
    sheet = new_sheet(workbook, table.sheet, table.name, TABLE_ROW_POINTS, shows_gridlines=True)
    open_cells = table.blanks_in(compiler.columns_read(table))
    for index, column in enumerate(table.columns, start=1):
        indent = int(index > 1 and not column.holds_numbers and table.columns[index - 2].holds_numbers)
        dress(sheet.cell(HEADER_ROW, index, table.header(column)), styles.HEADER, "right" if column.holds_numbers else "left", indent=indent, wraps=True)
        for position, row in enumerate(table.rows):
            write_source_cell(sheet.cell(FIRST_ROW + position, index, table.content(position, column)), table, position, column, indent, is_open=(position, column.name) in open_cells)
            if row[index - 1] is None and not column.is_computed and (position, column.name) not in table.left_empty:
                compiler.blanks.append({"field": f"{table.sheet}!{get_column_letter(index)}{FIRST_ROW + position}", "label": f"{table.record_label(row)} {column.name}"})
    sheet.freeze_panes = f"A{FIRST_ROW}"
    sheet.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(len(table.columns))}{table.last_row}"
    fit_table_columns(sheet, table.computed_values)
    fit_source_rows(sheet, table.last_row)
    if open_cells:
        table.note_row = table.last_row + ROWS_BEFORE_NOTE
        dress(sheet.cell(table.note_row, 1, OPEN_CELL_NOTES[table.language]), styles.NOTE)


def write_source_cell(cell, table: SourceTable, position: int, column, indent: int, is_open: bool) -> None:
    style = styles.INPUT if is_open else styles.LINE
    if column.holds_numbers:
        shown_as = table.cell_format(position, column)
        shown_as = shown_as if table.has_mixed_units(column) else shown_as.bare
        dress(cell, style, "right", (marked_partial(shown_as) if (position, column.name) in table.partial else shown_as).code)
    else:
        dress(cell, style, number_format=DAY_FORMAT.code if column.type == "date" and column.is_computed else None, indent=indent, wraps=isinstance(cell.value, str) and not column.is_computed)


def fit_table_columns(sheet, computed: dict[tuple[int, int], object] | None = None) -> None:
    fit_columns(sheet, {1}, frozenset({HEADER_ROW}), HeaderFit(styles.HEADER_POINTS / styles.BODY_POINTS, is_tight=True), computed)
    shortfall = title_width(sheet.cell(1, 1)) - sum(column_width(sheet, column) for column in range(1, sheet.max_column + 1))
    if shortfall > 0:
        sheet.column_dimensions["A"].width += shortfall


def write_assumptions(workbook: Workbook, compiler) -> None:
    assumptions = compiler.assumptions
    if not assumptions.entries:
        return
    sheet = new_sheet(workbook, assumptions.sheet, assumptions.sheet, styles.ROW_POINTS, shows_gridlines=False)
    for column, name in enumerate(("name", "value", *(["note"] if assumptions.has_notes else [])), start=1):
        dress(sheet.cell(HEADER_ROW, column, assumptions.words[name]), styles.HEADER, "right" if name == "value" else "left", indent=int(name == "note"))
    for entry in assumptions.entries.values():
        dress(sheet.cell(entry.row, 1, entry.name), styles.LINE, wraps=True)
        dress(sheet.cell(entry.row, 2, entry.cell_value), styles.INPUT, "right", assumptions.number_format(entry.name))
        if assumptions.has_notes:
            dress(sheet.cell(entry.row, 3, entry.note), styles.DETAIL, indent=1, wraps=True)
    offer_periods(sheet, compiler)
    sheet.freeze_panes = f"A{FIRST_ROW}"
    fit_table_columns(sheet)
    fit_source_rows(sheet, sheet.max_row)


def offer_periods(sheet, compiler) -> None:
    choices = {name: periods for placed in reversed(compiler.views) for name, periods in placed.period_choices.items()}
    for name, periods in choices.items():
        offered = DataValidation(type="list", formula1=f"={periods}", allow_blank=True, showErrorMessage=True)
        offered.add(sheet.cell(compiler.assumptions.entries[name].row, 2))
        sheet.add_data_validation(offered)


def write_view_sheet(workbook: Workbook, view_sheet: ViewSheet, views: list[Placed]):
    sheet = new_sheet(workbook, view_sheet.name, view_sheet.title, styles.ROW_POINTS, shows_gridlines=False)
    for placed in views:
        write_view(sheet, placed)
    return sheet


def write_view(sheet, placed: Placed) -> None:
    for (row, column), content in placed.cells.items():
        sheet.cell(row, column, content)
    if placed.spot.has_heading:
        dress(sheet.cell(placed.spot.row, placed.first_column), styles.HEADING)
    if placed.caption:
        write_note(sheet, placed, placed.spot.caption_row)
    dress_findings(sheet, placed)
    dress_headers(sheet, placed)
    for row in placed.rows_with_total:
        for column in range(placed.first_column, placed.last_column + 1):
            dress_line_cell(sheet.cell(row, column), placed)
    for row in placed.note_rows:
        write_note(sheet, placed, row)


def write_note(sheet, placed: Placed, row: int) -> None:
    dress(sheet.cell(row, placed.first_column), styles.NOTE, wraps=True)
    merge_across(sheet, row, placed.first_column, placed.last_column)


def merge_across(sheet, row: int, first_column: int, last_column: int) -> None:
    if last_column > first_column:
        sheet.merge_cells(start_row=row, start_column=first_column, end_row=row, end_column=last_column)


def dress_findings(sheet, placed: Placed) -> None:
    for position, finding in enumerate(placed.findings):
        dress_finding(sheet, placed, finding, is_leading=position == 0)
    if placed.findings:
        spaces = {placed.spot.caption_row + 1, *(finding.detail[0] + 1 for finding in placed.findings)}
        for row in spaces:
            sheet.row_dimensions[row].height = SPACE_ROW_POINTS


def dress_finding(sheet, placed: Placed, finding: Finding, is_leading: bool) -> None:
    for place, style, points in ((finding.label, styles.NOTE, LABEL_ROW_POINTS), (finding.figure, styles.LEADING_FIGURE if is_leading else styles.FIGURE, FIGURE_ROW_POINTS), (finding.detail, styles.FIGURE_NOTE, LABEL_ROW_POINTS)):
        cell = sheet.cell(*place)
        dress(cell, style, number_format=placed.formats[place].code if place in placed.formats else None)
        merge_across(sheet, place[0], place[1], finding.last_column)
        sheet.row_dimensions[place[0]].height = points
    for condition in finding.problem_conditions:
        sheet.conditional_formatting.add(sheet.cell(*finding.figure).coordinate, FormulaRule([condition], font=Font(bold=True, color=styles.painted("negative"))))


def dress_headers(sheet, placed: Placed) -> None:
    for column in range(placed.first_column, placed.last_column + 1):
        dress(sheet.cell(placed.header_row, column), styles.HEADER, "left" if column in placed.label_columns or column in placed.text_columns else "right", indent=placed.text_indent(column), wraps=True)
    for group in placed.groups:
        for column in range(group["first"], group["last"] + 1):
            dress(sheet.cell(placed.group_row, column), styles.HEADER, "center", wraps=True)
        merge_across(sheet, placed.group_row, group["first"], group["last"])


def dress_line_cell(cell, placed: Placed) -> None:
    level = placed.level_at(cell.row, cell.column)
    if cell.column in placed.label_columns:
        dress(cell, styles.DETAIL if placed.repeats_label(cell.row, cell.column) else STYLE_OF_LEVEL[level], indent=level.indent, wraps=isinstance(cell.value, str))
    elif cell.column in placed.text_columns:
        dress(cell, STYLE_OF_LEVEL[level], number_format=placed.display_format(cell.row, cell.column), indent=placed.text_indent(cell.column))
    else:
        dress(cell, (STYLE_OF_LEVEL_TOTAL if cell.column == placed.total_column else STYLE_OF_LEVEL)[level], "right", placed.display_format(cell.row, cell.column))
    if placed.level_at(cell.row + 1, cell.column) == TOTAL and level != TOTAL and cell.row + 1 in placed.rows_with_total:
        styles.rule_off(cell)


def fit_view_rows(sheet, views: list[Placed]) -> None:
    spans: dict[int, dict[int, int]] = {}
    for merged in sheet.merged_cells.ranges:
        spans.setdefault(merged.min_row, {})[merged.min_col] = merged.max_col - merged.min_col + 1
    rows = {row for placed in views for row in (placed.spot.caption_row, placed.group_row, placed.header_row, *placed.rows_with_total, *placed.note_rows) if row}
    for row in sorted(rows):
        sheet.row_dimensions[row].height = None
        fit_row_height(sheet, sheet[row], spans.get(row, {}))
    for row in {placed.header_row for placed in views}:
        seat_header(sheet, row)


def fit_source_rows(sheet, last_row: int) -> None:
    for row in range(HEADER_ROW, last_row + 1):
        sheet.row_dimensions[row].height = None
    fit_table_rows(sheet, HEADER_ROW, last_row)
    seat_header(sheet, HEADER_ROW)


def seat_header(sheet, row: int) -> None:
    vertical = "center" if sheet.row_dimensions[row].height is None else "bottom"
    for cell in sheet[row]:
        if cell.style == styles.HEADER:
            cell.alignment = Alignment(horizontal=cell.alignment.horizontal, vertical=vertical, indent=cell.alignment.indent, wrap_text=True)
