from __future__ import annotations

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from core.number_format import displayed
from fonts.registry import OFFICE_FAMILY
from look.derive import Look
from look.theme_part import theme_xml
from sheet.compile_workbook import Compiler
from sheet.declared.chart_blocks import COLUMNS_BEFORE_BLOCKS, block_width, grouped_categories, label_format, under_its_columns, written_chart
from sheet.declared.chart_look import dress_chart
from sheet.declared.offered_values import offer_members
from sheet.declared.pages import fit_view_pages
from sheet.declared.placed import Placed
from sheet.declared.plots import Mark
from sheet.declared.source_tables import Column, SourceTable
from sheet.declared.styles import mark_colors, title_family, workbook_styles
from sheet.declared.written_documents import shown_document, write_document
from sheet.declared.written_grids import grid_rules
from sheet.declared.written_sheets import write_assumptions, write_source_table, write_view_sheet


MOST_SHOWN_ROWS = 40
SHOWN_FIRST_ROWS = 14
SHOWN_LAST_ROWS = 4
LEFT_OUT_ROWS = "…"


def declared_workbook(compiler: Compiler, look: Look) -> tuple[Workbook, list[dict]]:
    workbook = styled_workbook(compiler.declaration.get("title"), look)
    for page in compiler.pages:
        write_document(workbook, page, compiler)
    if compiler.opening_table is not None:
        write_source_table(workbook, compiler.opening_table, compiler)
    for view_sheet in compiler.sheets:
        sheet = write_view_sheet(workbook, view_sheet, compiler)
        for table in (table for table in compiler.held_tables if table.sheet == view_sheet.name):
            offer_members(sheet, table, compiler)
        fit_view_pages(sheet, view_sheet, [chart for chart in compiler.charts if chart.sheet == view_sheet.name])
    operations = chart_operations(workbook, compiler) + mark_operations(compiler, look)
    write_assumptions(workbook, compiler)
    for table in (table for table in compiler.listed_tables if table is not compiler.opening_table):
        write_source_table(workbook, table, compiler)
    open_on_first_sheet(workbook)
    return workbook, operations


def styled_workbook(title: str | None, look: Look) -> Workbook:
    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.loaded_theme = theme_xml(look, look.print, title_family(look), OFFICE_FAMILY)
    for style in workbook_styles(look):
        workbook.add_named_style(style)
    if title:
        workbook.properties.title = title
    return workbook


def open_on_first_sheet(workbook: Workbook) -> None:
    workbook.active = 0
    for position, sheet in enumerate(workbook.worksheets):
        sheet.sheet_view.tabSelected = position == 0


def compiled_ranges(compiler: Compiler) -> list[dict]:
    ranges = [{"sheet": table.sheet, "range": f"A1:{get_column_letter(len(table.columns))}{table.last_record_row}"} for table in compiler.listed_tables]
    ranges += [{"sheet": page.sheet, "range": f"A1:{get_column_letter(page.last_column)}{page.last_written_row}"} for page in compiler.pages]
    if compiler.assumptions.listed:
        last_letter = "C" if compiler.assumptions.has_notes else "B"
        ranges.append({"sheet": compiler.assumptions.sheet, "range": f"A1:{last_letter}{max(entry.row for entry in compiler.assumptions.listed)}"})
    ranges += [{"sheet": sheet.name, "range": f"A1:A{sheet.spots[0].row}"} for sheet in compiler.sheets]
    ranges += [{"sheet": placed.sheet, "range": f"{get_column_letter(placed.first_column)}{placed.first_row}:{get_column_letter(placed.last_column)}{placed.last_row}"} for placed in compiler.views]
    return ranges + [{"sheet": sheet, "range": block} for sheet, block in compiler.chart_blocks]


def chart_operations(workbook: Workbook, compiler: Compiler) -> list[dict]:
    next_block = {sheet.name: sheet.last_column + COLUMNS_BEFORE_BLOCKS for sheet in compiler.sheets}
    operations = []
    for chart in compiler.charts:
        block, operation = written_chart(workbook[chart.sheet], chart, next_block[chart.sheet])
        next_block[chart.sheet] += block_width(chart) + 1
        compiler.chart_blocks.append((chart.sheet, block))
        operations.append(operation)
    return operations


def mark_operations(compiler: Compiler, look: Look) -> list[dict]:
    grids = [rule for placed in compiler.views if placed.grid is not None for rule in grid_rules(placed, look)]
    marked = [*((placed.sheet, mark) for placed in compiler.views for mark in placed.marks), *((table.sheet, mark) for table in compiler.listed_tables for mark in compiler.table_marks[table.name])]
    return [{"op": "add_conditional_format", "sheet": sheet, "range": mark.range, "rule": "formula", "formula": mark.formula, **mark_colors(look, mark.means)} for sheet, mark in marked] + grids


def finish_charts(workbook: Workbook, compiler: Compiler) -> None:
    for sheet in workbook.worksheets:
        placed_charts = [(chart, block) for chart, (name, block) in zip(compiler.charts, compiler.chart_blocks) if name == sheet.title]
        for (placed, block), chart in zip(placed_charts, sheet._charts):
            if placed.groups:
                group_categories(chart, grouped_categories(sheet.title, block))
            chart.anchor = under_its_columns(sheet, placed)
            chart.visible_cells_only = False
            chart.display_blanks = "gap"
            dress_chart(chart, label_format(placed, chart.width), placed.plot)
            if placed.counts_by_ones:
                chart.y_axis.majorUnit = 1


def group_categories(chart, categories) -> None:
    chart.x_axis.noMultiLvlLbl = False
    for series in chart.series:
        series.cat = categories


def shown_contents(path: str, compiler: Compiler) -> dict[str, list[dict]]:
    workbook = load_workbook(path, data_only=True)
    contents = {
        "tables": [shown_table(workbook[table.sheet], table, compiler.table_marks[table.name]) for table in compiler.listed_tables],
        "assumptions": shown_assumptions(workbook, compiler),
        "views": [*(shown_document(workbook[page.sheet], page) for page in compiler.pages), *(shown_view(workbook[placed.sheet], placed) for placed in compiler.views)],
    }
    return {name: shown for name, shown in contents.items() if shown or name != "assumptions"}


def shown_cell(cell) -> str:
    return displayed(cell.value, cell.number_format).text


def shown_source_cell(cell, table: SourceTable, position: int, column: Column) -> str:
    return displayed(cell.value, table.cell_format(position, column).code).text if column.holds_numbers else shown_cell(cell)


def shown_table(sheet, table: SourceTable, marks: list[Mark]) -> dict:
    rows = [[shown_source_cell(cell, table, position, column) for cell, column in zip(row, table.columns)] for position, row in enumerate(sheet.iter_rows(min_row=table.first_row, max_row=table.last_record_row, max_col=len(table.columns)))] if table.rows else []
    marked = [shown_mark(mark, shortened(mark.marked, LEFT_OUT_ROWS)) for mark in marks if mark.marked]
    return {"name": table.name, "columns": [column.name for column in table.columns], "rowCount": len(table.rows), "rows": shortened_rows(rows), **({"marked": marked} if marked else {})}


def shown_mark(mark: Mark, cells: list[str]) -> dict:
    return {"mark": mark.text, "means": mark.means, "cells": cells}


def shown_assumptions(workbook: Workbook, compiler: Compiler) -> list[dict]:
    assumptions = compiler.assumptions
    return [{
        "name": entry.name, "value": shown_cell(workbook[entry.sheet][f"{entry.letter}{entry.row}"]),
        "changesWhenEdited": compiler.titles_reading(entry.name),
    } for entry in assumptions.entries.values() if entry.name not in assumptions.left_out]


def shown_view(sheet, placed: Placed) -> dict:
    def shown(place: tuple[int, int]) -> str:
        cell = sheet.cell(*place)
        return displayed(cell.value, placed.formats[place].code if place in placed.formats else cell.number_format).text

    rows = placed.shown_rows
    columns = sorted({column for row, column in placed.cells if row in rows})
    view = {"title": placed.title, "sheet": placed.sheet, **({"unit": placed.unit} if placed.unit else {}), "rows": shortened_rows([[shown((row, column)) for column in columns] for row in rows])}
    if placed.note_rows:
        view["notes"] = [placed.cells[(row, placed.first_column)] for row in placed.note_rows]
    if placed.sentences:
        view["says"] = [sheet.cell(placed.spot.first_sentence_row + index, placed.first_column).value for index in range(len(placed.sentences))]
    if placed.marks:
        view["marked"] = [shown_mark(mark, mark.marked) for mark in placed.marks]
    return view


def shortened_rows(rows: list[list[str]]) -> list[list[str]]:
    return shortened(rows, [LEFT_OUT_ROWS])


def shortened(entries: list, left_out: object) -> list:
    if len(entries) <= MOST_SHOWN_ROWS:
        return entries
    return [*entries[:SHOWN_FIRST_ROWS], left_out, *entries[-SHOWN_LAST_ROWS:]]
