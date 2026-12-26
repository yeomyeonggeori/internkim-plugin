from __future__ import annotations

from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from look.derive import Look
from look.theme_part import slot_of
from sheet.declared import styles
from sheet.declared.grids import Grid
from sheet.declared.offered_values import offer, written_list
from sheet.declared.placed import Placed, cell_name
from sheet.declared.styles import code_fills, dress, weekend_fill


def dress_grid(sheet, placed: Placed) -> None:
    grid = placed.grid
    dress_heads(sheet, placed, grid)
    for row in placed.rows_with_total:
        for column in grid.columns:
            dress_cell(sheet.cell(row, column), styles.GRID_CELL, placed)
    for cell in sheet[placed.rows_with_total[-1]][:placed.last_column] if grid.lines else ():
        cell.border = styles.closed_off(cell.border)
    for row in grid.lines.values():
        style = styles.GRID_LINE if row in grid.quiet_lines else styles.GRID_CELL
        for column in range(placed.first_column, grid.columns.start):
            dress(sheet.cell(row, column), styles.DETAIL if row in grid.quiet_lines else styles.LINE, wraps=True)
        for column in grid.columns:
            dress_cell(sheet.cell(row, column), style, placed)
    offer(sheet, cells_of(placed), written_list((*grid.codes, *grid.quiet_codes)))


def dress_heads(sheet, placed: Placed, grid: Grid) -> None:
    for column in grid.columns:
        dress(sheet.cell(placed.header_row, column), styles.GRID_HEAD, "center", code_of(placed, placed.header_row, column), wraps=column not in placed.texts)
        if grid.weekday_row is not None:
            dress(sheet.cell(grid.weekday_row, column), styles.GRID_PERIOD, "center", code_of(placed, grid.weekday_row, column))
    for row, first, last in grid.group_rows:
        dress(sheet.cell(row, first), styles.GRID_PERIOD, "center", code_of(placed, row, first))
        sheet.cell(row, first).alignment = Alignment(horizontal="center" if last > first else "left", vertical="center", shrink_to_fit=True)
        if last > first:
            sheet.merge_cells(start_row=row, start_column=first, end_row=row, end_column=last)


def dress_cell(cell, style: str, placed: Placed) -> None:
    dress(cell, style, "center", code_of(placed, cell.row, cell.column), wraps=isinstance(placed.shown_values.get((cell.row, cell.column)), str))


def code_of(placed: Placed, row: int, column: int) -> str | None:
    shown_as = placed.formats.get((row, column))
    return shown_as.bare.code if shown_as is not None else None


def cells_of(placed: Placed, first_row: int | None = None, last_row: int | None = None) -> str:
    columns = placed.grid.columns
    return f"{cell_name(first_row or placed.body_rows[0], columns.start)}:{cell_name(last_row or placed.body_rows[-1], columns.stop - 1)}"


def grid_rules(placed: Placed, look: Look) -> list[dict]:
    grid, first = placed.grid, cell_name(placed.body_rows[0], placed.grid.columns.start)
    rules: list[dict] = [{"range": cells_of(placed), "formula": grid.bar, "fill": slot_of("accent")}] if grid.bar else []
    fills = code_fills(look)
    has_a_fill_each = len(grid.codes) <= len(fills)
    rules += [{"range": cells_of(placed), "formula": f"={first}={quoted_code(code)}", "fill": fill} for code, fill in zip(grid.codes, fills) if has_a_fill_each]
    rules += [{"range": cells_of(placed), "formula": f"={first}={quoted_code(code)}", "fontColor": slot_of("muted")} for code in grid.quiet_codes]
    if grid.tints_what_is_written or not has_a_fill_each:
        rules.append({"range": cells_of(placed), "formula": f'={first}<>""', "fill": fills[0]})
    if grid.weekday_row is not None:
        head = f"{get_column_letter(grid.columns.start)}${placed.header_row}"
        rules.append({"range": cells_of(placed, grid.weekday_row, max([placed.rows_with_total[-1], *grid.lines.values()])), "formula": f"=WEEKDAY({head},2)>5", "fill": weekend_fill()})
    return [{"op": "add_conditional_format", "sheet": placed.sheet, "rule": "formula", "fontColor": None, "fill": None, **rule} for rule in rules]


def quoted_code(code: str) -> str:
    return '"' + code.replace('"', '""') + '"'
