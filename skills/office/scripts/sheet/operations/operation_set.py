from __future__ import annotations

from dataclasses import dataclass, field

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.filters import AutoFilter

from sheet.formulas.functions import written_value
from sheet.formulas.cache import cell_labels, evaluation_issues, listed, save_workbook_with_values
from sheet.formulas.names import name_issues, names_already_broken
from sheet.formulas.references import COLUMN_AXIS, ROW_AXIS, Shift
from core.office_operations import Change, OperationSet
from core.office_result import OfficeFailure
from sheet.hand_sheets import hand_made_sheets, refuse_own_look
from sheet.operations.charts import plan_add_chart, plan_delete_chart, plan_edit_chart
from sheet.checks.number_display import computed_values
from sheet.operations.edited_cells import EditedCells, sheets_before
from sheet.operations.fitting import fit_saved_columns, fit_texts, widened_columns
from sheet.operations.row_fitting import fit_saved_rows, keep_automatic_heights
from sheet.operations.kept_values import kept_values
from sheet.operations.header_alignment import align_over_numbers, prepared_headers
from sheet.operations.data import plan_find_replace, plan_sort_range
from sheet.sheet_definitions import CIRCULAR_REFERENCE, CONTENT_DROPPED, CONTENT_WOULD_BE_LOST, OPERATIONS
from sheet.operations.formatting import plan_format_range, plan_hide_columns, plan_hide_rows, plan_hide_sheet, plan_merge_cells, plan_set_row_height, plan_unmerge_cells
from sheet.operations.objects import plan_add_table, plan_set_comment, plan_set_hyperlink, plan_set_page_setup
from sheet.operations.pivots import plan_add_pivot_table
from sheet.operations.rules import plan_add_conditional_format, plan_add_data_validation, plan_clear_conditional_formats, plan_clear_data_validations
from sheet.operations.drawings import plan_add_image, plan_add_shape
from sheet.operations.ranges import plan_clear_range, plan_convert_to_values, plan_copy_range, plan_fill_range, plan_set_filter_criteria
from sheet.operations.sparklines import plan_add_sparklines
from sheet.operations.sheets import plan_add_defined_name, plan_delete_defined_name, plan_delete_sheet, plan_duplicate_sheet, plan_move_sheet, plan_protect_sheet, validate_sheet_name
from sheet.operations.styling import HeaderOverFormulas, data_bounds, style_written_cells
from sheet.workbook.access import column_index, open_workbook, parse_cell, parse_range, resolve_sheet, sheet_of
from sheet.workbook.fidelity import EditRecord, preserve_source_content
from sheet.workbook.package import Package, read_package, write_package
from sheet.operations.structure import rename_sheet_references, set_column_width, shift_workbook
from sheet.formulas.evaluation import evaluate_workbook
from sheet.operations.written_cells import require_writable


@dataclass
class SheetEditing:
    workbook: object
    source: Package | None
    allows_loss: bool = False
    source_path: str | None = None
    record: EditRecord = field(default_factory=EditRecord)
    package_patches: list = field(default_factory=list)
    reserved_names: set = field(default_factory=set)
    warnings: list = field(default_factory=list)
    widened: dict[str, dict[str, int]] = field(default_factory=dict)
    grown: dict[str, dict[str, float]] = field(default_factory=dict)
    before: dict = field(default_factory=dict)
    headers: list[HeaderOverFormulas] = field(default_factory=list)
    compiled_sheets: frozenset[str] = frozenset()

    @property
    def hand_made(self) -> list:
        return hand_made_sheets(self.workbook, self.compiled_sheets, frozenset(sheet.title for sheet in self.before)) if self.compiled_sheets else []


def load_editing(path: str, allows_loss: bool = False) -> SheetEditing:
    workbook = open_workbook(path)
    package = read_package(path)
    return SheetEditing(workbook, package, allows_loss, path, before=sheets_before(workbook, package))


def save_editing(editing: SheetEditing, path: str, is_fitted: bool = True) -> list:
    refuse_new_formula_names(editing)
    edited = EditedCells(editing.before, editing.source_path)
    texts = fit_texts(editing.workbook, edited) if is_fitted else {}
    headers = prepared_headers(editing.workbook, editing.headers)
    evaluation = save_workbook_with_values(editing.workbook, path, lambda evaluated: kept_values(editing.workbook, edited, editing.record, evaluated))
    refuse_new_circular_references(editing, evaluation)
    issues = [issue for issue in evaluation_issues(evaluation) if issue.kind is not CIRCULAR_REFERENCE]
    output = read_package(path)
    if headers:
        align_over_numbers(output, headers, computed_values(evaluation))
    if is_fitted:
        results = fit_saved_columns(output, editing.workbook, edited, evaluation)
        editing.widened = widened_columns([texts, results], edited)
        editing.grown = fit_saved_rows(output, editing.workbook, edited, evaluation)
    else:
        keep_automatic_heights(output, editing.workbook, edited)
    for patch in editing.package_patches:
        patch(output)
    lost = preserve_source_content(editing.source, output, editing.record) if editing.source is not None else []
    if lost and not editing.allows_loss:
        raise OfficeFailure(CONTENT_WOULD_BE_LOST.issue(f"saving would drop what the editor cannot carry: {', '.join(lost)}", lost[0]))
    write_package(output, path)
    return issues + editing.warnings + ([CONTENT_DROPPED.issue(f"dropped what the editor cannot carry: {', '.join(lost)}", lost[0])] if lost else [])


def refuse_new_formula_names(editing: SheetEditing) -> None:
    issues = name_issues(editing.workbook)
    if issues and editing.source_path:
        issues = name_issues(editing.workbook, names_already_broken(open_workbook(editing.source_path)))
    if issues:
        raise OfficeFailure(*issues)


def refuse_new_circular_references(editing: SheetEditing, evaluation) -> None:
    if not evaluation.circular or editing.workbook.calculation.iterate:
        return
    existing = evaluate_workbook(editing.source_path).circular if editing.source_path else []
    if len(evaluation.circular) <= len(existing):
        return
    cells = cell_labels([key for key in evaluation.circular if key not in existing] or evaluation.circular)
    raise OfficeFailure(CIRCULAR_REFERENCE.issue(f"{len(cells)} formula cells would read their own value: {listed(cells)}; nothing was written", cells[0]))


def on_workbook(planner):
    return lambda editing, operation, location: planner(editing.workbook, operation, location)


def store_value(cell, value, value_type) -> None:
    if value_type == "text" and isinstance(value, str):
        cell.value = value
        cell.data_type = "s"
        cell.quotePrefix = True
        return
    cell.value = written_value(value)


def plan_set_cell(editing: SheetEditing, operation: dict, location: str) -> Change:
    worksheet = sheet_of(editing.workbook, operation, location)
    row, column = parse_cell(operation["cell"], f"{location}.cell")
    require_writable(operation.get("value"), f"{location}.value", keeps_text=operation.get("type") == "text")

    def change() -> str:
        existing = data_bounds(worksheet)
        cell = worksheet.cell(row=row, column=column)
        store_value(cell, operation.get("value"), operation.get("type"))
        editing.headers += style_written_cells(worksheet, [cell], existing)
        return f"set {worksheet.title}!{operation['cell'].upper()}"
    return change


def plan_set_range(editing: SheetEditing, operation: dict, location: str) -> Change:
    worksheet = sheet_of(editing.workbook, operation, location)
    first_cell = parse_cell(operation["cell"], f"{location}.cell")
    return plan_written_rows(editing, worksheet, first_cell, operation["values"], operation.get("type"), f"{location}.values")


def plan_append_rows(editing: SheetEditing, operation: dict, location: str) -> Change:
    worksheet = sheet_of(editing.workbook, operation, location)
    bounds = data_bounds(worksheet)
    first_cell = (bounds[2] + 1, bounds[1]) if bounds else (1, 1)
    return plan_written_rows(editing, worksheet, first_cell, operation["rows"], operation.get("type"), f"{location}.rows")


def plan_written_rows(editing: SheetEditing, worksheet, first_cell: tuple[int, int], rows: list, value_type: str | None, location: str) -> Change:
    first_row, first_column = first_cell
    for row_offset, values in enumerate(rows):
        for column_offset, value in enumerate(values):
            require_writable(value, f"{location}[{row_offset}][{column_offset}]", keeps_text=value_type == "text")

    def change() -> str:
        existing = data_bounds(worksheet)
        written = []
        for row_offset, values in enumerate(rows):
            for column_offset, value in enumerate(values):
                cell = worksheet.cell(row=first_row + row_offset, column=first_column + column_offset)
                store_value(cell, value, value_type)
                written.append(cell)
        editing.headers += style_written_cells(worksheet, written, existing)
        return f"wrote {len(rows)} rows from {worksheet.title}!{get_column_letter(first_column)}{first_row}"
    return change


def plan_dressed_range(editing: SheetEditing, operation: dict, location: str) -> Change:
    worksheet = sheet_of(editing.workbook, operation, location)
    if worksheet in editing.hand_made:
        refuse_own_look(worksheet, operation, location)
    return plan_format_range(editing.workbook, operation, location)


def plan_set_column_width(workbook, operation: dict, location: str) -> Change:
    worksheet = sheet_of(workbook, operation, location)
    index = column_index(operation["column"], f"{location}.column")

    def change() -> str:
        set_column_width(worksheet, index, operation["width"])
        return f"set column {get_column_letter(index)} of {worksheet.title} to width {operation['width']}"
    return change


def plan_freeze_panes(workbook, operation: dict, location: str) -> Change:
    worksheet = sheet_of(workbook, operation, location)
    cell = (operation.get("cell") or "").strip()
    if cell:
        parse_cell(cell, f"{location}.cell")

    def change() -> str:
        worksheet.freeze_panes = cell.replace("$", "").upper() or None
        return f"froze panes at {cell.upper()} on {worksheet.title}" if cell else f"unfroze panes on {worksheet.title}"
    return change


def plan_set_auto_filter(workbook, operation: dict, location: str) -> Change:
    worksheet = sheet_of(workbook, operation, location)
    range_text = (operation.get("range") or "").strip()
    if range_text:
        parse_range(range_text, f"{location}.range")

    def change() -> str:
        worksheet.auto_filter = AutoFilter(ref=range_text.replace("$", "").upper() or None)
        return f"set the filter of {worksheet.title} to {range_text.upper()}" if range_text else f"removed the filter of {worksheet.title}"
    return change


def plan_add_sheet(workbook, operation: dict, location: str) -> Change:
    validate_sheet_name(workbook, operation["name"], f"{location}.name")

    def change() -> str:
        workbook.create_sheet(title=operation["name"], index=operation.get("index"))
        return f"added sheet {operation['name']}"
    return change


def plan_rename_sheet(editing: SheetEditing, operation: dict, location: str) -> Change:
    workbook = editing.workbook
    worksheet = resolve_sheet(workbook, operation["sheet"], f"{location}.sheet")
    validate_sheet_name(workbook, operation["name"], f"{location}.name", renaming=worksheet.title)

    def change() -> str:
        old_name = worksheet.title
        rewritten = rename_sheet_references(workbook, old_name, operation["name"])
        worksheet.title = operation["name"]
        editing.record.renamed(old_name, operation["name"])
        return f"renamed sheet {old_name} to {operation['name']}; rewrote {rewritten} formulas"
    return change


def plan_structure(axis: str, sign: int, noun: str, verb: str):
    def plan(editing: SheetEditing, operation: dict, location: str) -> Change:
        workbook = editing.workbook
        worksheet = sheet_of(workbook, operation, location)
        at = operation["at"] if axis == ROW_AXIS else column_index(operation["at"], f"{location}.at")
        count = operation.get("count", 1)
        shift = Shift(worksheet.title, axis, at, sign * count)

        def change() -> str:
            rewritten = shift_workbook(workbook, worksheet, shift)
            editing.record.shifted(shift)
            return f"{verb} {count} {noun} {'before' if sign > 0 else 'from'} {axis} {operation['at']} of {worksheet.title}; rewrote {rewritten} formulas"
        return change
    return plan


def plan_recalculate(workbook, operation: dict, location: str) -> Change:
    def change() -> str:
        return "stored freshly computed values for every formula the workbook can compute"
    return change


SHEET_OPERATIONS = OperationSet(OPERATIONS, {
    "set_cell": plan_set_cell,
    "set_range": plan_set_range,
    "append_rows": plan_append_rows,
    "format_range": plan_dressed_range,
    "set_column_width": on_workbook(plan_set_column_width),
    "freeze_panes": on_workbook(plan_freeze_panes),
    "set_auto_filter": on_workbook(plan_set_auto_filter),
    "add_sheet": on_workbook(plan_add_sheet),
    "rename_sheet": plan_rename_sheet,
    "insert_rows": plan_structure(ROW_AXIS, 1, "rows", "inserted"),
    "delete_rows": plan_structure(ROW_AXIS, -1, "rows", "deleted"),
    "insert_columns": plan_structure(COLUMN_AXIS, 1, "columns", "inserted"),
    "delete_columns": plan_structure(COLUMN_AXIS, -1, "columns", "deleted"),
    "recalculate": on_workbook(plan_recalculate),
    "add_chart": plan_add_chart,
    "edit_chart": plan_edit_chart,
    "delete_chart": on_workbook(plan_delete_chart),
    "merge_cells": on_workbook(plan_merge_cells),
    "unmerge_cells": on_workbook(plan_unmerge_cells),
    "set_row_height": on_workbook(plan_set_row_height),
    "hide_rows": on_workbook(plan_hide_rows),
    "hide_columns": on_workbook(plan_hide_columns),
    "hide_sheet": on_workbook(plan_hide_sheet),
    "sort_range": on_workbook(plan_sort_range),
    "find_replace": on_workbook(plan_find_replace),
    "add_conditional_format": on_workbook(plan_add_conditional_format),
    "clear_conditional_formats": on_workbook(plan_clear_conditional_formats),
    "add_data_validation": on_workbook(plan_add_data_validation),
    "clear_data_validations": on_workbook(plan_clear_data_validations),
    "add_table": on_workbook(plan_add_table),
    "set_hyperlink": on_workbook(plan_set_hyperlink),
    "set_comment": on_workbook(plan_set_comment),
    "set_page_setup": on_workbook(plan_set_page_setup),
    "add_sparklines": plan_add_sparklines,
    "delete_sheet": plan_delete_sheet,
    "duplicate_sheet": on_workbook(plan_duplicate_sheet),
    "move_sheet": on_workbook(plan_move_sheet),
    "add_defined_name": on_workbook(plan_add_defined_name),
    "delete_defined_name": on_workbook(plan_delete_defined_name),
    "fill_range": on_workbook(plan_fill_range),
    "copy_range": on_workbook(plan_copy_range),
    "clear_range": on_workbook(plan_clear_range),
    "convert_to_values": on_workbook(plan_convert_to_values),
    "set_filter_criteria": on_workbook(plan_set_filter_criteria),
    "protect_sheet": on_workbook(plan_protect_sheet),
    "add_image": on_workbook(plan_add_image),
    "add_shape": plan_add_shape,
    "add_pivot_table": plan_add_pivot_table,
}, sequential=True)
