from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from sheet.cell_room import column_pixels, column_width
from sheet.column_fit import LINE_POINTS, HeaderFit, drawn_line_count, fit_columns, fit_row_height, fit_table_rows, is_formula, title_width
from sheet.declared.array_text import written_content
from sheet.declared.hierarchy import DETAIL, LINE, RESULT, SUBTOTAL, TOTAL
from sheet.declared.layout import ViewSheet
from sheet.declared.moments import is_moment
from sheet.declared.offered_values import offer_members
from sheet.declared.opening import legend
from sheet.declared.placed import Placed, cell_name, marked_partial
from sheet.declared.places import FIRST_ROW, HEADER_ROW
from sheet.declared.source_tables import SourceTable, quoted
from sheet.declared import styles
from sheet.declared.styles import dress
from sheet.declared.written_grids import dress_grid


TITLE_LINE = 1.25
SPACE_UNDER_A_TITLE = 15
TABLE_ROW_POINTS = 17
HEADER_GAP_POINTS = 3
NOTE_GAP_POINTS = 5
SENTENCE_LINE_POINTS = 18
SENTENCE_GAP_POINTS = 4
NARROWEST_TEXT_TO_WRITE, NARROWEST_FIGURE_TO_WRITE = 18, 12
OPEN_CELL_NOTES = {
    "ko": "색이 든 칸은 입력값이고, 비어 있는 칸은 아직 값이 없습니다. 채우면 이 칸을 읽는 계산이 따라 바뀝니다.",
    "en": "Tinted cells are inputs, and an empty one has no value yet. Fill it in, and the figures that read it follow.",
}
STYLE_OF_LEVEL = {DETAIL: styles.DETAIL, LINE: styles.LINE, SUBTOTAL: styles.SUBTOTAL, RESULT: styles.SUBTOTAL, TOTAL: styles.TOTAL}
STYLE_OF_LEVEL_TOTAL = {DETAIL: styles.LINE, LINE: styles.SUBTOTAL, SUBTOTAL: styles.SUBTOTAL, RESULT: styles.SUBTOTAL, TOTAL: styles.TOTAL}


def within_sheet(content: object, sheet_name: str) -> object:
    is_formula = isinstance(content, str) and content.startswith("=")
    return type(content)(content.replace(f"{quoted(sheet_name)}!", "")) if is_formula else content


def new_sheet(workbook: Workbook, name: str, title: str | None, row_points: float, shows_gridlines: bool):
    sheet = workbook.create_sheet(name)
    sheet.sheet_format.defaultRowHeight = row_points
    sheet.sheet_format.customHeight = True
    sheet.sheet_view.showGridLines = shows_gridlines
    if title:
        dress(sheet.cell(1, 1, title), styles.TITLE)
        sheet.row_dimensions[1].height = title_row_points(sheet.cell(1, 1))
    return sheet


def title_row_points(cell) -> float:
    return round(cell.font.sz * TITLE_LINE + SPACE_UNDER_A_TITLE)


def write_source_table(workbook: Workbook, table: SourceTable, compiler) -> None:
    sheet = new_sheet(workbook, table.sheet, compiler.declaration.get("title") or table.name if table is compiler.opening_table else table.name, TABLE_ROW_POINTS, shows_gridlines=True)
    open_cells = table.blanks_in(compiler.columns_read(table))
    inputs = compiler.input_columns(table)
    for index, column in enumerate(table.columns, start=1):
        indent = int(index > 1 and not column.holds_numbers and table.columns[index - 2].holds_numbers)
        dress(sheet.cell(table.header_row, index, table.header(column)), styles.HEADER, "right" if column.holds_numbers else "left", indent=indent, wraps=True)
        for position in range(table.row_count):
            place = sheet.cell(table.first_row + position, index)
            place.value = written_content(within_sheet(table.content(position, column), sheet.title), place.coordinate)
            write_source_cell(place, table, position, column, indent, is_input=column.name in inputs or (position, column.name) in open_cells)
    for row in range(HEADER_ROW, table.header_row):
        dress(sheet.cell(row, 1, compiler.notes_of_the_whole[row - HEADER_ROW]), styles.NOTE, wraps=True)
        merge_across(sheet, row, 1, len(table.shown_columns))
    sheet.freeze_panes = f"A{table.first_row}"
    sheet.auto_filter.ref = f"A{table.header_row}:{get_column_letter(len(table.shown_columns))}{table.last_row}"
    fit_table_columns(sheet, table.header_row, table.computed_values)
    for name in table.working:
        sheet.column_dimensions[table.place.letters[name]].hidden = True
    if table.blank_rows:
        leave_room_to_write(sheet, table)
    offer_members(sheet, table, compiler)
    fit_source_rows(sheet, table.last_row, table.header_row)
    table.notes = [OPEN_CELL_NOTES[table.language]] if open_cells else []
    for row, note in zip(table.note_rows, table.notes):
        dress(sheet.cell(row, 1, note), styles.NOTE)


def write_source_cell(cell, table: SourceTable, position: int, column, indent: int, is_input: bool) -> None:
    style = styles.INPUT if is_input else styles.LINE
    if column.holds_numbers:
        shown_as = table.cell_format(position, column)
        shown_as = shown_as if table.has_mixed_units(column) else shown_as.bare
        dress(cell, style, "right", (marked_partial(shown_as) if (position, column.name) in table.partial else shown_as).code)
    else:
        shown_as = table.moment_format(column)
        dress(cell, style, number_format=shown_as.code if shown_as else None, indent=indent, wraps=isinstance(cell.value, str) and not column.is_computed)


def leave_room_to_write(sheet, table: SourceTable) -> None:
    for index, column in enumerate(table.columns, start=1):
        needed = NARROWEST_FIGURE_TO_WRITE if column.holds_numbers or column.is_computed or table.moment_format(column) else NARROWEST_TEXT_TO_WRITE
        dimension = sheet.column_dimensions[get_column_letter(index)]
        dimension.width = max(dimension.width, needed)


def fit_table_columns(sheet, header_row: int = HEADER_ROW, computed: dict[tuple[int, int], object] | None = None) -> None:
    fit_columns(sheet, set(range(1, header_row)), frozenset({header_row}), HeaderFit(styles.HEADER_POINTS / styles.BODY_POINTS, is_tight=True), computed)
    shortfall = title_width(sheet.cell(1, 1)) - sum(column_width(sheet, column) for column in range(1, sheet.max_column + 1))
    if shortfall > 0:
        sheet.column_dimensions["A"].width += shortfall


def write_assumptions(workbook: Workbook, compiler) -> None:
    assumptions = compiler.assumptions
    if not compiler.input_sheets:
        return
    sheet = new_sheet(workbook, assumptions.sheet, assumptions.sheet, styles.ROW_POINTS, shows_gridlines=False)
    for column, name in enumerate(("name", "value", *(["note"] if assumptions.has_notes else [])), start=1):
        dress(sheet.cell(HEADER_ROW, column, assumptions.words[name]), styles.HEADER, "right" if name == "value" else "left", indent=int(name == "note"))
    write_inputs(sheet, compiler)
    sheet.freeze_panes = f"A{FIRST_ROW}"
    fit_table_columns(sheet)
    fit_source_rows(sheet, sheet.max_row)


def write_inputs(sheet, compiler) -> None:
    assumptions, unread = compiler.assumptions, compiler.unread_inputs
    plain = [entry for entry in assumptions.listed if entry.expression is not None or entry in unread]
    for entry in assumptions.listed:
        dress(sheet.cell(entry.row, 1, entry.name), styles.LINE, wraps=True)
        dress(sheet.cell(entry.row, 2, within_sheet(assumptions.content(entry.name), sheet.title)), styles.LINE if entry in plain else styles.INPUT, "right", assumptions.number_format(entry.name))
        if assumptions.has_notes:
            dress(sheet.cell(entry.row, 3, entry.note), styles.DETAIL, indent=1, wraps=True)
    offer_periods(sheet, compiler)


def offer_periods(sheet, compiler) -> None:
    choices = {name: periods for placed in reversed(compiler.views) for name, periods in placed.period_choices.items()}
    for name, periods in choices.items():
        offered = DataValidation(type="list", formula1=f"={periods}", allow_blank=True, showErrorMessage=True)
        entry = compiler.assumptions.entries[name]
        offered.add(sheet[f"{entry.letter}{entry.row}"])
        sheet.add_data_validation(offered)


def write_view_sheet(workbook: Workbook, view_sheet: ViewSheet, compiler):
    sheet = new_sheet(workbook, view_sheet.name, view_sheet.title, styles.ROW_POINTS, shows_gridlines=False)
    if view_sheet.has_inputs:
        write_inputs_above(sheet, view_sheet, compiler)
    for placed in view_sheet.placed:
        write_view(sheet, placed, view_sheet.last_column)
    return sheet


def write_inputs_above(sheet, view_sheet: ViewSheet, compiler) -> None:
    write_inputs(sheet, compiler)
    for entry in compiler.assumptions.listed:
        for column in range(3, view_sheet.last_column + 1):
            dress(sheet.cell(entry.row, column), styles.DETAIL, indent=1, wraps=True)
        merge_across(sheet, entry.row, 3, view_sheet.last_column)
    dress(sheet.cell(view_sheet.opening.legend_row, 1, legend(compiler.language, compiler.tinted_sheets, is_beside_inputs=True)), styles.NOTE, wraps=True)
    merge_across(sheet, view_sheet.opening.legend_row, 1, view_sheet.last_column)


def write_view(sheet, placed: Placed, last_column: int) -> None:
    for (row, column), content in placed.cells.items():
        sheet.cell(row, column, written_content(within_sheet(content, sheet.title), cell_name(row, column)))
    if placed.spot.has_heading:
        dress(sheet.cell(placed.spot.row, placed.first_column), styles.HEADING)
    if placed.unit:
        dress(sheet.cell(placed.spot.caption_row, placed.first_column), styles.NOTE)
    write_sentences(sheet, placed, last_column)
    if placed.has_header:
        dress_headers(sheet, placed)
    for row in placed.rows_with_total:
        for column in range(placed.first_column, placed.last_column + 1):
            dress_line_cell(sheet.cell(row, column), placed)
    if placed.grid is not None:
        dress_grid(sheet, placed)
    for row in placed.note_rows:
        dress(sheet.cell(row, placed.first_column), styles.NOTE, wraps=True)
        merge_across(sheet, row, placed.first_column, last_column)


def write_sentences(sheet, placed: Placed, last_column: int) -> None:
    for row, sentence in enumerate(placed.sentences, start=placed.spot.first_sentence_row):
        dress(sheet.cell(row, placed.first_column, within_sheet(sentence.formula, sheet.title)), styles.ANSWER, wraps=True, vertical="top")
        merge_across(sheet, row, placed.first_column, last_column)


def merge_across(sheet, row: int, first_column: int, last_column: int) -> None:
    if last_column > first_column:
        sheet.merge_cells(start_row=row, start_column=first_column, end_row=row, end_column=last_column)


def dress_headers(sheet, placed: Placed) -> None:
    for column in range(placed.first_column, placed.last_column + 1):
        dress(sheet.cell(placed.header_row, column), styles.HEADER, "left" if column in placed.label_columns or column in placed.text_columns else "right", indent=placed.text_indent(column), wraps=True)
    for group in placed.groups:
        for column in range(group["first"], group["last"] + 1):
            dress(sheet.cell(placed.group_row, column), styles.HEADER, "center", wraps=True)
        merge_across(sheet, placed.group_row, group["first"], group["last"])


def dress_line_cell(cell, placed: Placed) -> None:
    level = placed.level_at(cell.row, cell.column)
    if (cell.row, cell.column) in placed.input_cells:
        dress(cell, styles.INPUT, "right", placed.display_format(cell.row, cell.column))
    elif cell.column in placed.label_columns:
        dress(cell, styles.DETAIL if placed.repeats_label(cell.row, cell.column) else STYLE_OF_LEVEL[level], indent=level.indent, wraps=isinstance(cell.value, str))
    elif cell.column in placed.text_columns:
        dress(cell, STYLE_OF_LEVEL[level], number_format=placed.display_format(cell.row, cell.column), indent=placed.text_indent(cell.column), wraps=isinstance(placed.shown_values.get((cell.row, cell.column)), str))
    else:
        dress(cell, (STYLE_OF_LEVEL_TOTAL if cell.column == placed.total_column else STYLE_OF_LEVEL)[level], "right", placed.display_format(cell.row, cell.column))
    if placed.level_at(cell.row + 1, cell.column) == TOTAL and level != TOTAL and cell.row + 1 in placed.rows_with_total:
        styles.rule_off(cell)


def fit_view_rows(sheet, view_sheet: ViewSheet) -> None:
    spans: dict[int, dict[int, int]] = {}
    for merged in sheet.merged_cells.ranges:
        spans.setdefault(merged.min_row, {})[merged.min_col] = merged.max_col - merged.min_col + 1
    for row in range(FIRST_ROW - 1, max(placed.last_row for placed in view_sheet.placed) + 1):
        sheet.row_dimensions[row].height = None
        fit_row_height(sheet, sheet[row], spans.get(row, {}), view_sheet.texts)
    for placed in view_sheet.placed:
        if placed.has_header:
            seat_header(sheet, placed.header_row)
        fit_sentence_rows(sheet, placed, view_sheet.last_column)


def fit_sentence_rows(sheet, placed: Placed, last_column: int) -> None:
    across = sum(column_pixels(column_width(sheet, column)) for column in range(placed.first_column, last_column + 1))
    for row, sentence in enumerate(placed.sentences, start=placed.spot.first_sentence_row):
        sheet.row_dimensions[row].height = SENTENCE_LINE_POINTS * drawn_line_count(sheet.cell(row, placed.first_column).font, sentence.shown, across) + SENTENCE_GAP_POINTS
    for row in placed.note_rows:
        lines = drawn_line_count(sheet.cell(row, placed.first_column).font, str(placed.cells[(row, placed.first_column)]), across)
        sheet.row_dimensions[row].height = None if lines == 1 else LINE_POINTS * lines + NOTE_GAP_POINTS


def fit_source_rows(sheet, last_row: int, header_row: int = HEADER_ROW) -> None:
    for row in range(HEADER_ROW, last_row + 1):
        sheet.row_dimensions[row].height = None
    for row in range(HEADER_ROW, header_row):
        fit_row_height(sheet, sheet[row], {1: sheet.max_column})
    fit_table_rows(sheet, header_row, last_row)
    seat_header(sheet, header_row)


def seat_header(sheet, row: int) -> None:
    headers = [cell for cell in sheet[row] if cell.style in (styles.HEADER, styles.GRID_HEAD)]
    lines = max((drawn_line_count(cell.font, "" if is_formula(cell.value) or is_moment(cell.value) else str(cell.value or ""), column_pixels(column_width(sheet, cell.column))) for cell in headers), default=1)
    sheet.row_dimensions[row].height = None if lines == 1 else LINE_POINTS * lines + HEADER_GAP_POINTS
    for cell in headers:
        cell.alignment = Alignment(horizontal=cell.alignment.horizontal, vertical="center" if lines == 1 else "bottom", indent=cell.alignment.indent, wrap_text=True)
