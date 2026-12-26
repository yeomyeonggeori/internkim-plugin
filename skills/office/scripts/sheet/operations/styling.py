from __future__ import annotations

from copy import copy
from dataclasses import dataclass
import datetime

from openpyxl.styles import Alignment, Border, Color, Side
from openpyxl.utils import get_column_letter

from core.number_format import displayed
from core.office_theme import THEME_SLOTS
from sheet.cell_room import needed_width
from sheet.declared import styles
from sheet.operations.formatting import changed_alignment


INK = Color(theme=THEME_SLOTS.index("dk1"))
MUTED = Color(theme=THEME_SLOTS.index("dk1"), tint=0.35)
HAIRLINE = Color(theme=THEME_SLOTS.index("lt1"), tint=-0.15)
STYLES_ABOVE_A_TABLE = frozenset({styles.TITLE, styles.NOTE, styles.ANSWER, styles.GRID_PERIOD, styles.DOCUMENT_TITLE, styles.DOCUMENT_SENDER, styles.FACT_NAME, styles.FACT, styles.LEADING_FACT, *(f"Heading {level}" for level in range(1, 5))})
MINIMUM_TABLE_ROWS = 2
MINIMUM_TABLE_COLUMNS = 2
MINIMUM_DATA_ROWS = 10
MINIMUM_COLUMN_WIDTH = 10
MAXIMUM_COLUMN_WIDTH = 48
TITLE_ROWS_ABOVE_HEADER = 2


def is_filled(value: object) -> bool:
    return value is not None and str(value).strip() != ""


def non_blank_count(values) -> int:
    return sum(1 for value in values if is_filled(value))


def header_row_index(worksheet, bounds: tuple[int, int, int, int] | None = None) -> int:
    min_row, min_column, max_row, max_column = bounds or (1, 1, worksheet.max_row, worksheet.max_column)
    candidates = TITLE_ROWS_ABOVE_HEADER + 1
    for row_number, cells in enumerate(worksheet.iter_rows(min_row=min_row, max_row=max_row, min_col=min_column, max_col=max_column), start=min_row):
        if non_blank_count(cell.value for cell in cells if cell.style not in STYLES_ABOVE_A_TABLE) >= MINIMUM_TABLE_COLUMNS:
            return row_number
        candidates -= int(cells[0].style not in STYLES_ABOVE_A_TABLE)
        if not candidates:
            break
    return min_row


def data_bounds(worksheet) -> tuple[int, int, int, int] | None:
    cells = [cell for cell in worksheet._cells.values() if is_filled(cell.value)]
    if not cells:
        return None
    rows = [cell.row for cell in cells]
    columns = [cell.column for cell in cells]
    return min(rows), min(columns), max(rows), max(columns)


def touches(outer: tuple[int, int, int, int], block: tuple[int, int, int, int]) -> bool:
    first_row, first_column, last_row, last_column = outer
    return block[0] <= last_row + 1 and block[2] >= first_row - 1 and block[1] <= last_column + 1 and block[3] >= first_column - 1


def ruled_below(color: Color) -> Border:
    return Border(left=Side(), right=Side(), top=Side(), bottom=Side(style="thin", color=color), diagonal=Side())


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def stands_right(value: object) -> bool:
    return is_number(value) or isinstance(value, (datetime.date, datetime.time))


def holds_numbers(cell) -> bool:
    return stands_right(cell.value) or cell.data_type == "f"


def style_data_cell(cell) -> None:
    cell.alignment = Alignment(vertical="top", wrap_text=True)
    cell.border = ruled_below(HAIRLINE)
    format_number(cell)


def format_number(cell) -> None:
    if is_number(cell.value):
        cell.number_format = "#,##0" if isinstance(cell.value, int) else "#,##0.00"
    elif cell.data_type == "f" and cell.row > 1:
        cell.number_format = cell.parent.cell(cell.row - 1, cell.column).number_format


def style_header_cell(cell) -> None:
    cell.alignment = Alignment(horizontal="right" if stands_right(value_under(cell)) else None, vertical="bottom", wrap_text=True)
    cell.border = ruled_below(INK)
    font = copy(cell.font)
    font.b, font.color = True, MUTED
    cell.font = font


def value_under(header) -> object:
    return header.parent.cell(header.row + 1, header.column).value


def style_cell(cell, header_row: int) -> None:
    if cell.row == header_row:
        style_header_cell(cell)
    else:
        style_data_cell(cell)


def style_table(worksheet) -> None:
    for row in worksheet.iter_rows():
        for cell in row:
            style_cell(cell, header_row=1)
    fit_column_widths(worksheet)


def style_written_cells(worksheet, cells: list, existing: tuple[int, int, int, int] | None) -> list[HeaderOverFormulas]:
    written = [cell for cell in cells if is_filled(cell.value)]
    if not written:
        return []
    block = (min(cell.row for cell in written), min(cell.column for cell in written), max(cell.row for cell in written), max(cell.column for cell in written))
    is_beside = existing is not None and touches(existing, block)
    if is_beside and is_table_sized(existing):
        follow_neighbours(worksheet, written)
        return []
    region = combined(existing, block) if is_beside else block
    return style_new_table(worksheet, region, model_table(worksheet, existing)) if is_table_sized(region) else []


def is_table_sized(bounds: tuple[int, int, int, int]) -> bool:
    return bounds[2] - bounds[0] + 1 >= MINIMUM_TABLE_ROWS and bounds[3] - bounds[1] + 1 >= MINIMUM_TABLE_COLUMNS


def combined(first: tuple[int, int, int, int], second: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return min(first[0], second[0]), min(first[1], second[1]), max(first[2], second[2]), max(first[3], second[3])


def follow_neighbours(worksheet, cells: list) -> None:
    header_row = header_row_index(worksheet)
    for cell in cells:
        if cell.has_style:
            continue
        above = worksheet.cell(cell.row - 1, cell.column) if cell.row > header_row + 1 else None
        beside = worksheet.cell(cell.row, cell.column - 1) if cell.column > 1 else None
        if above is not None and above.has_style:
            copy_look(above, cell)
            cell.number_format = above.number_format
        elif beside is not None and beside.has_style:
            copy_look(beside, cell)
            format_number(cell)


def style_new_table(worksheet, region: tuple[int, int, int, int], model: ModelTable | None) -> list[HeaderOverFormulas]:
    header_row = header_row_index(worksheet, region)
    over_formulas = []
    for row in worksheet.iter_rows(min_row=header_row, max_row=region[2], min_col=region[1], max_col=region[3]):
        for cell in row:
            if cell.has_style:
                continue
            if model is None:
                style_cell(cell, header_row)
            else:
                follow_model(cell, model, header_row)
            if cell.row == header_row and worksheet.cell(cell.row + 1, cell.column).data_type == "f":
                over_formulas.append(HeaderOverFormulas(cell, cell.alignment.horizontal, model.over_numbers if model else "right"))
    return over_formulas


def follow_model(cell, model: ModelTable, header_row: int) -> None:
    is_header = cell.row == header_row
    copy_look(model.header if is_header else model.body_like(cell), cell)
    if is_header and stands_right(value_under(cell)):
        cell.alignment = changed_alignment(cell.alignment, {"alignment": model.over_numbers})
    format_number(cell)


def copy_look(source, cell) -> None:
    cell.font, cell.fill, cell.border, cell.alignment = (copy(part) for part in (source.font, source.fill, source.border, source.alignment))


@dataclass(frozen=True)
class HeaderOverFormulas:
    cell: object
    dressed: str | None
    over_numbers: str


@dataclass(frozen=True)
class ModelTable:
    headers: tuple
    body: tuple

    @property
    def header(self):
        return self.headers[0]

    @property
    def over_numbers(self) -> str:
        return next((header.alignment.horizontal for header, own in zip(self.headers, self.body) if holds_numbers(own) and header.alignment.horizontal), "right")

    def body_like(self, cell):
        return next((own for own in self.body if is_number(own.value) == is_number(cell.value)), self.body[0])


def model_table(written_sheet, existing: tuple[int, int, int, int] | None) -> ModelTable | None:
    tables = [(written_sheet, existing), *((worksheet, data_bounds(worksheet)) for worksheet in written_sheet.parent.worksheets if worksheet is not written_sheet)]
    for worksheet, bounds in tables:
        if bounds is None or not is_table_sized(bounds):
            continue
        header_row = header_row_index(worksheet, bounds)
        header, body = (tuple(worksheet.cell(row, column) for column in range(bounds[1], bounds[3] + 1)) for row in (header_row, header_row + 1))
        if header[0].has_style and is_filled(header[0].value):
            return ModelTable(header, body)
    return None


def fit_column_widths(worksheet) -> None:
    for column_cells in worksheet.iter_cols():
        lines = [(cell.font, line) for cell in column_cells if cell.data_type != "f" for line in displayed(cell.value, cell.number_format).text.split("\n")]
        content_width = max((needed_width(font, line) for font, line in lines), default=0)
        worksheet.column_dimensions[get_column_letter(column_cells[0].column)].width = min(max(content_width + 1, MINIMUM_COLUMN_WIDTH), MAXIMUM_COLUMN_WIDTH)
