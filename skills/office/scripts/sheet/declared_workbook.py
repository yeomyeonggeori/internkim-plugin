from __future__ import annotations

import re

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from core.number_format import displayed
from sheet.column_fit import CELL_PADDING, column_width, fit_columns, fit_row_height, fit_table_rows, title_width
from sheet.compile_workbook import Compiler, compile_declaration
from sheet.declared.chart_blocks import COLUMNS_BEFORE_BLOCKS, block_width, written_chart
from sheet.declared.pages import widest_page_centimetres
from sheet.declared.placed import Placed, centimetres_across
from sheet.declared.source_tables import FIRST_ROW, HEADER_ROW, SourceTable
from sheet.declared.styles import VIEW_TITLE_FONT_SIZE, style_blank_input, style_header, style_input, style_label, style_mark_legend, style_note, style_number, style_title, style_total
from sheet.workbook.display_width import display_width


MOST_SHOWN_ROWS = 40
SHOWN_FIRST_ROWS = 14
SHOWN_LAST_ROWS = 4
LEFT_OUT_ROWS = "…"


def write_source_table(workbook: Workbook, table: SourceTable, compiler: Compiler) -> None:
    sheet = workbook.create_sheet(table.sheet)
    style_title(sheet.cell(1, 1, table.name))
    decimals = {(column.name, unit): table.decimals(column, unit) for column in table.columns if column.holds_numbers for unit in table.units(column)}
    for index, column in enumerate(table.columns, start=1):
        indent = int(index > 1 and not column.holds_numbers and table.columns[index - 2].holds_numbers)
        style_header(sheet.cell(HEADER_ROW, index, table.header(column)), "right" if column.holds_numbers else "left", indent)
        for position, row in enumerate(table.rows):
            cell = sheet.cell(FIRST_ROW + position, index, row[index - 1])
            unit = table.unit_at(position, column)
            if column.holds_numbers:
                style_number(cell, table.format(column, unit, decimals.get((column.name, unit), 0)))
            else:
                style_label(cell, indent)
            if row[index - 1] is None:
                style_blank_input(cell)
                compiler.blanks.append({"field": f"{table.sheet}!{cell.coordinate}", "label": f"{table.record_label(row)} {column.name}"})
    sheet.freeze_panes = f"A{FIRST_ROW}"
    sheet.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(len(table.columns))}{table.last_row}"
    fit_table_columns(sheet)
    fit_table_rows(sheet, HEADER_ROW, table.last_row)


def fit_table_columns(sheet) -> None:
    fit_columns(sheet, {1}, frozenset({HEADER_ROW}))
    shortfall = title_width(sheet.cell(1, 1)) - sum(column_width(sheet, column) for column in range(1, sheet.max_column + 1))
    if shortfall > 0:
        sheet.column_dimensions["A"].width += shortfall



def write_assumptions(workbook: Workbook, compiler: Compiler) -> None:
    assumptions = compiler.assumptions
    if not assumptions.entries:
        return
    sheet = workbook.create_sheet(assumptions.sheet)
    style_title(sheet.cell(1, 1, assumptions.sheet))
    for column, name in enumerate(("name", "value", *(["note"] if assumptions.has_notes else [])), start=1):
        style_header(sheet.cell(HEADER_ROW, column, assumptions.words[name]), "right" if name == "value" else "left", int(name == "note"))
    for entry in assumptions.entries.values():
        style_label(sheet.cell(entry.row, 1, entry.name))
        style_number(sheet.cell(entry.row, 2, entry.cell_value), assumptions.number_format(entry.name))
        style_input(sheet.cell(entry.row, 2))
        if assumptions.has_notes:
            style_label(sheet.cell(entry.row, 3, entry.note), 1)
    offer_periods(sheet, compiler)
    sheet.freeze_panes = f"A{FIRST_ROW}"
    sheet.sheet_view.showGridLines = False
    fit_table_columns(sheet)
    fit_table_rows(sheet, HEADER_ROW, sheet.max_row)


def offer_periods(sheet, compiler: Compiler) -> None:
    choices = {name: periods for placed in reversed(compiler.views) for name, periods in placed.period_choices.items()}
    for name, periods in choices.items():
        offered = DataValidation(type="list", formula1=f"={periods}", allow_blank=True, showErrorMessage=True)
        offered.add(sheet.cell(compiler.assumptions.entries[name].row, 2))
        sheet.add_data_validation(offered)


def view_sheet(workbook: Workbook, name: str, compiler: Compiler):
    if name in workbook.sheetnames:
        return workbook[name]
    sheet = workbook.create_sheet(name)
    sheet.sheet_view.showGridLines = False
    if name in compiler.sheet_titles:
        style_title(sheet.cell(1, 1, compiler.sheet_titles[name]))
    return sheet


def write_view(workbook: Workbook, placed: Placed, compiler: Compiler) -> None:
    sheet = view_sheet(workbook, placed.sheet, compiler)
    for (row, column), content in placed.cells.items():
        cell = sheet.cell(row, column, content)
        if row != placed.title_row:
            style_view_cell(cell, placed)
    style_title(sheet.cell(placed.title_row, 1), VIEW_TITLE_FONT_SIZE)
    for group in placed.groups:
        merge_group_header(sheet, placed, group)


def style_view_cell(cell, placed: Placed) -> None:
    row, column = cell.row, cell.column
    if row == placed.header_row:
        style_header(cell, "left" if column <= placed.label_count else "right")
        return
    if row in placed.mark_rows:
        style_mark_legend(cell)
        return
    if row in placed.note_rows:
        style_note(cell)
        return
    if column <= placed.label_count:
        style_label(cell)
    else:
        style_number(cell, placed.formats.get((row, column)))
    if row in placed.finding_rows:
        style_total(cell, False)
    if row == placed.total_row or column == placed.total_column or row in placed.result_lines:
        style_total(cell, row == placed.total_row or row in placed.result_lines)


def merge_group_header(sheet, placed: Placed, group: dict) -> None:
    for column in range(group["first"], group["last"] + 1):
        style_header(sheet.cell(placed.group_row, column), "center")
    sheet.merge_cells(start_row=placed.group_row, start_column=group["first"], end_row=placed.group_row, end_column=group["last"])


def fit_view_sheet(sheet, views: list[Placed]) -> None:
    spanning = set().union(*(placed.spanning_rows for placed in views))
    computed = {place: value for placed in views for place, value in placed.shown_values.items()}
    fit_columns(sheet, spanning | {1}, frozenset(placed.header_row for placed in views), computed)
    for placed in views:
        even_out_columns(sheet, placed)
        span_mark_legends(sheet, placed)
        span_notes(sheet, placed)
        for row in (placed.header_row, *placed.body_rows):
            fit_row_height(sheet, sheet[row], {})
        if placed.group_row:
            fit_row_height(sheet, sheet[placed.group_row], {group["first"]: group["last"] - group["first"] + 1 for group in placed.groups})


def even_out_columns(sheet, placed: Placed) -> None:
    if not placed.has_even_columns:
        return
    shared = {column: column_width(sheet, column) for column in range(1, placed.width + 1)}
    evened = shared | dict.fromkeys(placed.base_indexes, max(shared[column] for column in placed.base_indexes))
    needed = placed.widths
    own = {column: max(shared[column], needed[column]) for column in placed.base_indexes}
    for column, width in (evened if centimetres_across(evened.values()) <= widest_page_centimetres() else own).items():
        sheet.column_dimensions[get_column_letter(column)].width = width


def span_mark_legends(sheet, placed: Placed) -> None:
    for row in placed.mark_rows:
        needed = display_width(placed.cells[(row, 1)]) + CELL_PADDING
        last_column = next((column for column in range(1, placed.width + 1) if sum(column_width(sheet, spanned) for spanned in range(1, column + 1)) >= needed), placed.width)
        if last_column > 1:
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_column)


def span_notes(sheet, placed: Placed) -> None:
    for row in placed.note_rows:
        if placed.width > 1:
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=placed.width)
        fit_row_height(sheet, sheet[row], {1: placed.width})


def compiled_ranges(compiler: Compiler) -> list[dict]:
    ranges = [{"sheet": table.sheet, "range": f"A1:{get_column_letter(len(table.columns))}{table.last_row}"} for table in compiler.tables]
    if compiler.assumptions.entries:
        ranges.append({"sheet": compiler.assumptions.sheet, "range": f"A1:{'C' if compiler.assumptions.has_notes else 'B'}{FIRST_ROW + len(compiler.assumptions.entries) - 1}"})
    for placed in compiler.views:
        ranges.append({"sheet": placed.sheet, "range": f"A{placed.title_row}:{get_column_letter(placed.width)}{placed.last_row}"})
    return ranges + [{"sheet": sheet, "range": block} for sheet, block in compiler.chart_blocks]


def chart_operations(workbook: Workbook, compiler: Compiler) -> list[dict]:
    widths = {name: max(placed.width for placed in compiler.views if placed.sheet == name) for name in {placed.sheet for placed in compiler.views}}
    next_block = {name: width + COLUMNS_BEFORE_BLOCKS for name, width in widths.items()}
    operations = []
    for chart in compiler.charts:
        sheet = workbook[chart.sheet]
        block, operation = written_chart(sheet, chart, next_block[chart.sheet])
        next_block[chart.sheet] += block_width(chart.plot) + 1
        compiler.chart_blocks.append((chart.sheet, block))
        operations.append(operation)
    return operations


def mark_operations(compiler: Compiler) -> list[dict]:
    return [{"op": "add_conditional_format", "sheet": placed.sheet, "range": mark.range, "rule": "formula", "formula": mark.formula} for placed in compiler.views for mark in placed.marks]


def finish_charts(workbook: Workbook, compiler: Compiler) -> None:
    for sheet in workbook.worksheets:
        placed_charts = [chart for chart in compiler.charts if chart.sheet == sheet.title]
        for placed, chart in zip(placed_charts, sheet._charts):
            chart.visible_cells_only = False
            chart.display_blanks = "gap"
            if placed.counts_by_ones:
                chart.y_axis.majorUnit = 1


def shown_contents(path: str, compiler: Compiler) -> dict[str, list[dict]]:
    workbook = load_workbook(path, data_only=True)
    contents = {
        "tables": [shown_table(workbook[table.sheet], table) for table in compiler.tables],
        "assumptions": shown_assumptions(workbook, compiler),
        "views": [shown_view(workbook[placed.sheet], placed) for placed in compiler.views],
    }
    return {name: shown for name, shown in contents.items() if shown or name != "assumptions"}


def shown_cell(cell) -> str:
    return displayed(cell.value, cell.number_format).text


def shown_table(sheet, table: SourceTable) -> dict:
    rows = [[shown_cell(cell) for cell in row] for row in sheet.iter_rows(min_row=FIRST_ROW, max_row=table.last_row, max_col=len(table.columns))] if table.rows else []
    return {"name": table.name, "columns": [column.name for column in table.columns], "rowCount": len(table.rows), "rows": shortened_rows(rows)}


def shown_assumptions(workbook: Workbook, compiler: Compiler) -> list[dict]:
    assumptions = compiler.assumptions
    return [{
        "name": entry.name, "value": shown_cell(workbook[assumptions.sheet].cell(entry.row, 2)),
        "changesWhenEdited": [placed.title for placed in compiler.views if reads(placed, assumptions.address(entry.name))],
    } for entry in assumptions.entries.values()]


def reads(placed: Placed, address: str) -> bool:
    reference = re.compile(re.escape(address) + r"(?!\d)")
    return any(isinstance(content, str) and content.startswith("=") and reference.search(content) for content in placed.cells.values())


def shown_view(sheet, placed: Placed) -> dict:
    def shown(row: int, column: int) -> str:
        return shown_cell(sheet.cell(row, column))

    columns = sorted({column for row, column in placed.cells if row == placed.header_row})
    rows = [*([placed.group_row] if placed.group_row else []), placed.header_row, *placed.rows_with_total]
    view = {"title": placed.title, "sheet": placed.sheet, "rows": shortened_rows([[shown(row, column) for column in columns] for row in rows])}
    if placed.note_rows:
        view["notes"] = [placed.cells[(row, 1)] for row in placed.note_rows]
    if placed.finding_rows:
        view["found"] = [f"{shown(row, 1)}: {shown(row, 2)}, {shown(row, 3)}" for row in placed.finding_rows if row in placed.found]
    if placed.marks:
        view["marked"] = [{"mark": mark.text, "cells": mark.marked} for mark in placed.marks]
    return view


def shortened_rows(rows: list[list[str]]) -> list[list[str]]:
    if len(rows) <= MOST_SHOWN_ROWS:
        return rows
    return [*rows[:SHOWN_FIRST_ROWS], [LEFT_OUT_ROWS], *rows[-SHOWN_LAST_ROWS:]]


def declared_workbook(declaration: dict, attachments: tuple = ()) -> tuple[Workbook, list[dict], Compiler]:
    compiler = compile_declaration(declaration, attachments)
    workbook = Workbook()
    workbook.remove(workbook.active)
    if declaration.get("title"):
        workbook.properties.title = declaration["title"]
    for placed in compiler.views:
        write_view(workbook, placed, compiler)
    for sheet in workbook.worksheets:
        fit_view_sheet(sheet, [placed for placed in compiler.views if placed.sheet == sheet.title])
    operations = chart_operations(workbook, compiler) + mark_operations(compiler)
    write_assumptions(workbook, compiler)
    for table in compiler.tables:
        write_source_table(workbook, table, compiler)
    open_on_first_sheet(workbook)
    return workbook, operations, compiler


def open_on_first_sheet(workbook: Workbook) -> None:
    workbook.active = 0
    for position, sheet in enumerate(workbook.worksheets):
        sheet.sheet_view.tabSelected = position == 0
