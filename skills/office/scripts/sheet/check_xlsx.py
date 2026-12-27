#!/usr/bin/env python3
from __future__ import annotations

from collections import defaultdict

from openpyxl.utils import range_boundaries

from sheet.formulas.cache import evaluation_issues
from sheet.formulas.grammar import formula_problem
from sheet.formulas.names import formula_cells, name_issues, sheet_is_missing
from sheet.formulas.references import formula_references, referenced_sheet_names
from sheet.cell_room import is_hidden_column
from sheet.checks.number_display import computed_values, number_width_issues
from core.number_format import displayed
from core.office_arguments import route_arguments
from core.office_result import Issue, Result, run_command
from sheet.checks.chart_references import chart_reference_issues
from sheet.checks.cut_text import cut_text_issues
from sheet.formulas.stale_values import stale_cached_value_issues
from sheet.sheet_definitions import BROKEN_DEFINED_NAME, FORMULA_ERROR, FORMULA_SYNTAX, PIVOT_VALUES_EMPTY
from core.text_checks import PLACEHOLDER_LEFT, PLACEHOLDER_PATTERN, text_presence_issues
from sheet.checks.text_values import text_value_issues
from sheet.checks.tables import table_findings
from sheet.workbook.access import open_workbook
from sheet.formulas.evaluation import evaluate_workbook
from sheet.preview.pages import sheet_print_issues


LISTED_CELL_LIMIT = 20


def main() -> Result:
    arguments = route_arguments("check", "xlsx")
    workbook = open_workbook(arguments.file)
    evaluation = evaluate_workbook(arguments.file)
    table_issues, details = table_findings(workbook)
    presence = text_presence_issues(visible_text(workbook, evaluation), arguments.required_text, arguments.forbidden_text)
    issues = content_issues(workbook, arguments.file, evaluation) + table_issues + presence
    return Result(summary=f"checked {arguments.file}: {len(issues)} issues", output_path=arguments.file, issues=tuple(issues), details=details)


def content_issues(workbook, workbook_path: str, evaluation) -> list[Issue]:
    named = name_issues(workbook)
    return (
        stale_cached_value_issues(workbook_path, evaluation)
        + named
        + formula_error_issues(evaluation, {issue.location for issue in named} | chart_gap_cells(workbook, evaluation))
        + defined_name_issues(workbook)
        + number_width_issues(workbook, evaluation)
        + cut_text_issues(workbook, evaluation)
        + text_value_issues(workbook)
        + chart_reference_issues(workbook)
        + empty_pivot_issues(workbook)
        + placeholder_issues(workbook)
        + unreadable_formula_issues(workbook)
        + evaluation_issues(evaluation)
        + sheet_print_issues(workbook)
    )


def visible_text(workbook, evaluation) -> str:
    value_of = computed_values(evaluation)
    return "\n".join(shown_text(cell, value_of(cell)) for worksheet in workbook.worksheets for row in worksheet.iter_rows() for cell in row if cell.value is not None)


def shown_text(cell, value) -> str:
    if value is None or cell.data_type == "f" and isinstance(value, str):
        return value or ""
    return displayed(value, cell.number_format).text


def cell_label(sheet: str, coordinate: str) -> str:
    return f"{sheet}!{coordinate}"


def listed(labels: list[str]) -> str:
    hidden = len(labels) - LISTED_CELL_LIMIT
    return ", ".join(labels[:LISTED_CELL_LIMIT]) + (f" and {hidden} more" if hidden > 0 else "")


def unreadable_formula_issues(workbook) -> list[Issue]:
    by_problem = defaultdict(list)
    for sheet, coordinate, formula in formula_cells(workbook):
        problem = formula_problem(formula)
        if problem is not None:
            by_problem[sheet, problem].append((cell_label(sheet, coordinate), formula))
    return [
        FORMULA_SYNTAX.issue(f"{len(cells)} formula cells on {sheet} cannot be read, such as {cells[0][1]!r}, which {problem}: {listed([label for label, _ in cells])}", cells[0][0])
        for (sheet, problem), cells in by_problem.items()
    ]


def chart_gap_cells(workbook, evaluation) -> set:
    gaps = set()
    for (sheet, coordinate), value in evaluation.values.items():
        if value.is_error and value.text == "#N/A" and sheet in workbook.sheetnames:
            worksheet = workbook[sheet]
            if is_hidden_column(worksheet, worksheet[coordinate].column):
                gaps.add(cell_label(sheet, coordinate))
    return gaps


def formula_error_issues(evaluation, already_reported: set) -> list[Issue]:
    by_error = defaultdict(list)
    for (sheet, coordinate), value in evaluation.values.items():
        if value.is_error and cell_label(sheet, coordinate) not in already_reported:
            by_error[(sheet, value.text)].append(cell_label(sheet, coordinate))
    return [
        FORMULA_ERROR.issue(f"{len(labels)} formula cells on {sheet} compute {code}: {listed(sorted(labels))}", sorted(labels)[0])
        for (sheet, code), labels in sorted(by_error.items())
    ]


def defined_name_issues(workbook) -> list[Issue]:
    scoped = [(name, defined, "") for name, defined in workbook.defined_names.items()]
    for worksheet in workbook.worksheets:
        scoped.extend((name, defined, worksheet.title) for name, defined in worksheet.defined_names.items())
    return [
        BROKEN_DEFINED_NAME.issue(f"defined name {name} points at {defined.attr_text}", name)
        for name, defined, _ in scoped
        if defined_name_is_broken(workbook, defined.attr_text or "")
    ]


def defined_name_is_broken(workbook, reference_text: str) -> bool:
    references = formula_references("=" + reference_text)
    if "#REF!" in reference_text:
        return True
    return any(sheet_is_missing(workbook, name) for reference in references for name in referenced_sheet_names(reference))


def empty_pivot_issues(workbook) -> list[Issue]:
    return [empty_pivot_issue(worksheet, pivot) for worksheet in workbook.worksheets for pivot in getattr(worksheet, "_pivots", []) if pivot_values_are_empty(worksheet, pivot)]


def pivot_value_cells(worksheet, pivot) -> list:
    min_column, min_row, max_column, max_row = range_boundaries(pivot.location.ref)
    first_row = min_row + (pivot.location.firstDataRow or 0)
    first_column = min_column + (pivot.location.firstDataCol or 0)
    return [cell for row in worksheet.iter_rows(min_row=first_row, max_row=max_row, min_col=first_column, max_col=max_column) for cell in row]


def pivot_values_are_empty(worksheet, pivot) -> bool:
    cells = pivot_value_cells(worksheet, pivot)
    return bool(cells) and all(cell.value in (None, "") for cell in cells)


def empty_pivot_issue(worksheet, pivot) -> Issue:
    location = cell_label(worksheet.title, pivot.location.ref)
    source = getattr(getattr(pivot.cache, "cacheSource", None), "worksheetSource", None)
    summarized = f" of {source.sheet}!{source.ref}" if source is not None and source.sheet else ""
    fields = ", ".join(repr(field.name) for field in pivot.dataFields if field.name) or "its values"
    return PIVOT_VALUES_EMPTY.issue(f"pivot table {pivot.name}{summarized} at {location} shows {fields} with every value cell empty; the summarized column holds no number", location)


def placeholder_issues(workbook) -> list[Issue]:
    issues = []
    for worksheet in workbook.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                if cell.data_type == "s" and isinstance(cell.value, str):
                    issues.extend(PLACEHOLDER_LEFT.issue(f"{cell_label(worksheet.title, cell.coordinate)} still holds {placeholder}", cell_label(worksheet.title, cell.coordinate)) for placeholder in PLACEHOLDER_PATTERN.findall(cell.value))
    return issues



if __name__ == "__main__":
    raise SystemExit(run_command(main))
