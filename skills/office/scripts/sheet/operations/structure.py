from __future__ import annotations

from copy import copy

from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string
from openpyxl.worksheet.cell_range import CellRange, MultiCellRange
from openpyxl.worksheet.dimensions import ColumnDimension
from openpyxl.worksheet.filters import AutoFilter
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula

from sheet.cell_room import column_span, covering_dimensions
from sheet.formulas.references import COLUMN_AXIS, REFERENCE_ERROR, ROW_AXIS, Shift, parse_end, rename_sheet_reference, same_sheet, shift_reference, shift_single, shift_span, split_outside_quotes, split_sheet_prefix
from core.office_operations import OPERATION_NOT_APPLICABLE
from core.office_result import OfficeFailure
from sheet.workbook.moved_rules import shift_rules, shift_validations
from sheet.operations.reference_holders import rewrite_references


def shift_workbook(workbook, worksheet, shift: Shift) -> int:
    rewritten = rewrite_references(workbook, lambda reference, host: shift_reference(reference, host, shift), with_rules=False)
    for other in workbook.worksheets:
        shift_rules(other, shift)
        shift_validations(other, shift)
    shift_pivot_sources(workbook, shift)
    shift_sheet_structure(worksheet, shift)
    return rewritten


def rename_sheet_references(workbook, old_name: str, new_name: str) -> int:
    return rewrite_references(workbook, lambda reference, host: rename_sheet_reference(reference, old_name, new_name))


def shift_sheet_structure(worksheet, shift: Shift) -> None:
    guard_tables(worksheet, shift)
    move_cells(worksheet, shift)
    copy_style_into_inserted(worksheet, shift)
    shift_merged_ranges(worksheet, shift)
    shift_filter(worksheet, shift)
    shift_tables(worksheet, shift)
    shift_array_ranges(worksheet, shift)
    shift_print_settings(worksheet, shift)
    shift_frozen_panes(worksheet, shift)
    shift_dimensions(worksheet, shift)
    shift_chart_anchors(worksheet, shift)
    refresh_hyperlinks(worksheet)


def move_cells(worksheet, shift: Shift) -> None:
    operations = {
        (ROW_AXIS, True): worksheet.insert_rows,
        (ROW_AXIS, False): worksheet.delete_rows,
        (COLUMN_AXIS, True): worksheet.insert_cols,
        (COLUMN_AXIS, False): worksheet.delete_cols,
    }
    operations[(shift.axis, shift.is_insert)](shift.at, shift.removed)


def copy_style_into_inserted(worksheet, shift: Shift) -> None:
    if not shift.is_insert or shift.at <= 1:
        return
    previous = shift.at - 1
    if shift.axis == ROW_AXIS:
        sources = [cell for cell in worksheet[previous] if cell.has_style]
        targets = [(row, source.column, source) for source in sources for row in range(shift.at, shift.at + shift.removed)]
    else:
        sources = [cell for cell in worksheet.iter_rows(min_col=previous, max_col=previous) for cell in cell if cell.has_style]
        targets = [(source.row, column, source) for source in sources for column in range(shift.at, shift.at + shift.removed)]
    for row, column, source in targets:
        worksheet.cell(row=row, column=column)._style = copy(source._style)


def shifted_range_text(range_text: str, shift: Shift, sheet_title: str) -> str | None:
    shifted = shift_reference(range_text, sheet_title, shift)
    return None if shifted == REFERENCE_ERROR else shifted


def shift_merged_ranges(worksheet, shift: Shift) -> None:
    shifted = [shifted_range_text(str(merged), shift, shift.sheet) for merged in worksheet.merged_cells.ranges]
    worksheet.merged_cells = MultiCellRange()
    for text in shifted:
        if text is not None and ":" in text and text.split(":")[0] != text.split(":")[1]:
            worksheet.merged_cells.add(CellRange(text))


def shift_filter(worksheet, shift: Shift) -> None:
    shift_auto_filter(worksheet.auto_filter, shift)
    if worksheet.auto_filter.ref is None:
        worksheet.auto_filter = AutoFilter()


def shift_auto_filter(auto_filter, shift: Shift) -> None:
    if auto_filter is None or not auto_filter.ref:
        return
    first_before = CellRange(auto_filter.ref).min_col
    auto_filter.ref = shifted_range_text(auto_filter.ref, shift, shift.sheet)
    if auto_filter.ref is None or shift.axis == ROW_AXIS:
        return
    first = CellRange(auto_filter.ref).min_col
    moved = {column.colId: shift_single(first_before + column.colId, shift) for column in auto_filter.filterColumn}
    auto_filter.filterColumn = [column for column in auto_filter.filterColumn if moved[column.colId] is not None]
    for column in auto_filter.filterColumn:
        column.colId = moved[column.colId] - first


def guard_tables(worksheet, shift: Shift) -> None:
    for table in worksheet.tables.values():
        if table_is_broken_by(table, shift):
            raise OfficeFailure(OPERATION_NOT_APPLICABLE.issue(f"table {table.name} on {worksheet.title} would gain or lose a column or lose its header row, which office apply does not edit; change rows and columns outside the table, or rebuild the table", worksheet.title))


def table_is_broken_by(table, shift: Shift) -> bool:
    before = CellRange(table.ref)
    after_text = shifted_range_text(table.ref, shift, shift.sheet)
    if after_text is None:
        return True
    after = CellRange(after_text)
    if shift.axis == COLUMN_AXIS:
        return after.max_col - after.min_col != before.max_col - before.min_col
    return not shift.is_insert and shift.at <= before.min_row <= shift.last_removed


def shift_tables(worksheet, shift: Shift) -> None:
    for table in worksheet.tables.values():
        table.ref = shifted_range_text(table.ref, shift, shift.sheet)
        shift_auto_filter(table.autoFilter, shift)


def shift_array_ranges(worksheet, shift: Shift) -> None:
    for cell in worksheet._cells.values():
        if isinstance(cell.value, (ArrayFormula, DataTableFormula)):
            cell.value.ref = shifted_range_text(cell.value.ref, shift, shift.sheet) or cell.coordinate


def shift_print_settings(worksheet, shift: Shift) -> None:
    if worksheet.print_area:
        areas = [shifted_range_text(split_sheet_prefix(area)[1], shift, shift.sheet) for area in split_outside_quotes(worksheet.print_area, ",")]
        worksheet.print_area = ",".join(area for area in areas if area) or None
    for name in ("print_title_rows", "print_title_cols"):
        if getattr(worksheet, name):
            setattr(worksheet, name, shifted_range_text(getattr(worksheet, name), shift, shift.sheet))
    breaks = worksheet.row_breaks if shift.axis == ROW_AXIS else worksheet.col_breaks
    breaks.brk = [line for line in breaks.brk if (moved := shift_single(line.id, shift)) is not None and (setattr(line, "id", moved) or True)]


def shift_frozen_panes(worksheet, shift: Shift) -> None:
    if not worksheet.freeze_panes:
        return
    end = parse_end(worksheet.freeze_panes)
    held = end.index(shift.axis) - 1
    if held < shift.at:
        return
    kept = held + shift.removed if shift.is_insert else held - (min(held, shift.last_removed) - shift.at + 1)
    worksheet.freeze_panes = end.moved(shift.axis, kept + 1).text()


def shift_pivot_sources(workbook, shift: Shift) -> None:
    for worksheet in workbook.worksheets:
        for pivot in getattr(worksheet, "_pivots", []):
            source = getattr(getattr(pivot.cache, "cacheSource", None), "worksheetSource", None)
            if source is not None and source.ref and same_sheet(source.sheet or "", shift.sheet):
                source.ref = shifted_range_text(source.ref, shift, shift.sheet) or source.ref
            if same_sheet(worksheet.title, shift.sheet):
                pivot.location.ref = shifted_range_text(pivot.location.ref, shift, shift.sheet) or pivot.location.ref


def shift_dimensions(worksheet, shift: Shift) -> None:
    if shift.axis == ROW_AXIS:
        shift_row_dimensions(worksheet, shift)
        return
    shift_column_dimensions(worksheet, shift)


def shift_row_dimensions(worksheet, shift: Shift) -> None:
    moved = {}
    for index, dimension in list(worksheet.row_dimensions.items()):
        new_index = shift_single(index, shift)
        if new_index is not None:
            dimension.index = new_index
            moved[new_index] = dimension
    worksheet.row_dimensions.clear()
    worksheet.row_dimensions.update(moved)


def shift_column_dimensions(worksheet, shift: Shift) -> None:
    moved = {}
    for dimension in list(worksheet.column_dimensions.values()):
        span = shift_span(*column_span(dimension), shift)
        if span is not None:
            dimension.index = get_column_letter(span[0])
            dimension.min, dimension.max = span
            moved[dimension.index] = dimension
    worksheet.column_dimensions.clear()
    worksheet.column_dimensions.update(moved)


def set_column_width(worksheet, index: int, width: float) -> None:
    dimension = isolate_column(worksheet, index) if covering_dimensions(worksheet, index) else worksheet.column_dimensions[get_column_letter(index)]
    dimension.width = width


def isolate_column(worksheet, index: int) -> ColumnDimension:
    for dimension in list(worksheet.column_dimensions.values()):
        first, last = column_span(dimension)
        if first <= index <= last and first != last:
            del worksheet.column_dimensions[dimension.index]
            for piece_first, piece_last in ((first, index - 1), (index, index), (index + 1, last)):
                if piece_first <= piece_last:
                    duplicate = column_dimension_copy(worksheet, dimension, piece_first, piece_last)
                    worksheet.column_dimensions[duplicate.index] = duplicate
    return worksheet.column_dimensions[get_column_letter(index)]


def column_dimension_copy(worksheet, dimension, first: int, last: int) -> ColumnDimension:
    duplicate = ColumnDimension(worksheet, index=get_column_letter(first), width=dimension.width, bestFit=dimension.bestFit, hidden=dimension.hidden, outlineLevel=dimension.outlineLevel, collapsed=dimension.collapsed, customWidth=dimension.customWidth, min=first, max=last)
    duplicate._style = copy(dimension._style)
    return duplicate


def shift_chart_anchors(worksheet, shift: Shift) -> None:
    attribute = "row" if shift.axis == ROW_AXIS else "col"
    for drawn in worksheet._charts + worksheet._images:
        if isinstance(drawn.anchor, str):
            drawn.anchor = shifted_anchor_cell(drawn.anchor, shift)
            continue
        for marker in anchor_markers(drawn.anchor):
            moved = shift_single(getattr(marker, attribute) + 1, shift)
            setattr(marker, attribute, (moved if moved is not None else shift.at) - 1)


def shifted_anchor_cell(coordinate: str, shift: Shift) -> str:
    letters, row = coordinate_from_string(coordinate)
    column = column_index_from_string(letters)
    index = row if shift.axis == ROW_AXIS else column
    moved = shift_single(index, shift) or shift.at
    return f"{letters}{moved}" if shift.axis == ROW_AXIS else f"{get_column_letter(moved)}{row}"


def anchor_markers(anchor) -> list:
    if isinstance(anchor, str):
        return []
    return [marker for marker in (getattr(anchor, "_from", None), getattr(anchor, "to", None)) if marker is not None]


def refresh_hyperlinks(worksheet) -> None:
    for cell in worksheet._cells.values():
        if cell.hyperlink is not None:
            cell.hyperlink.ref = cell.coordinate
