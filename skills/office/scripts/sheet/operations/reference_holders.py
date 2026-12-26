from __future__ import annotations

from collections.abc import Callable, Iterator

from openpyxl.chart.data_source import MultiLevelStrRef, NumRef, StrRef
from openpyxl.descriptors.serialisable import Serialisable
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula

from sheet.formulas.references import rewrite_formula
from sheet.workbook.moved_rules import rewrite_rule, rewrite_validation


Rewrite = Callable[[str, str], str]


def rewrite_references(workbook, rewrite: Rewrite, with_rules: bool = True) -> int:
    for worksheet in workbook.worksheets:
        rewrite_links(worksheet, rewrite)
        rewrite_table_formulas(worksheet, rewrite)
        rewrite_charts(worksheet, rewrite)
        if with_rules:
            rewrite_rules(worksheet, rewrite)
    rewrite_defined_names(workbook, rewrite)
    return rewrite_formulas(workbook, rewrite)


def rewrite_formulas(workbook, rewrite: Rewrite) -> int:
    return sum(rewrite_cell(cell, rewrite) for worksheet in workbook.worksheets for cell in list(worksheet._cells.values()) if cell.data_type == "f")


def rewrite_cell(cell, rewrite: Rewrite) -> bool:
    updated = rewritten_value(cell.value, cell.parent.title, rewrite)
    if updated is cell.value:
        return False
    cell.value = updated
    return True


def rewritten_value(value, host_sheet: str, rewrite: Rewrite):
    if isinstance(value, DataTableFormula):
        for name in ("r1", "r2"):
            if getattr(value, name):
                setattr(value, name, rewrite(getattr(value, name), host_sheet))
        return value
    text = value.text if isinstance(value, ArrayFormula) else value
    updated = rewrite_formula(text, lambda reference: rewrite(reference, host_sheet))
    if updated == text:
        return value
    return ArrayFormula(ref=value.ref, text=updated) if isinstance(value, ArrayFormula) else updated


def rewrite_text(text: str | None, host_sheet: str, rewrite: Rewrite) -> str | None:
    return text and rewrite_formula("=" + text, lambda reference: rewrite(reference, host_sheet))[1:]


def rewrite_defined_names(workbook, rewrite: Rewrite) -> None:
    for defined in workbook.defined_names.values():
        defined.attr_text = rewrite_text(defined.attr_text, "", rewrite)
    for worksheet in workbook.worksheets:
        for defined in worksheet.defined_names.values():
            defined.attr_text = rewrite_text(defined.attr_text, worksheet.title, rewrite)


def rewrite_rules(worksheet, rewrite: Rewrite) -> None:
    rewritten = lambda formula: rewrite_text(formula, worksheet.title, rewrite)
    for formatting in worksheet.conditional_formatting:
        for rule in formatting.rules:
            rewrite_rule(rule, rewritten)
    for validation in worksheet.data_validations.dataValidation:
        rewrite_validation(validation, rewritten)


def rewrite_links(worksheet, rewrite: Rewrite) -> None:
    for cell in worksheet._cells.values():
        if cell.hyperlink is not None and cell.hyperlink.location:
            cell.hyperlink.location = rewrite_text(cell.hyperlink.location, worksheet.title, rewrite)


def rewrite_table_formulas(worksheet, rewrite: Rewrite) -> None:
    for table in worksheet.tables.values():
        for column in table.tableColumns:
            for formula in (column.calculatedColumnFormula, column.totalsRowFormula):
                if formula is not None and formula.attr_text:
                    formula.attr_text = rewrite_text(formula.attr_text, worksheet.title, rewrite)


def rewrite_charts(worksheet, rewrite: Rewrite) -> None:
    for chart in worksheet._charts:
        for holder in chart_references(chart):
            holder.f = rewrite_text(holder.f, worksheet.title, rewrite)


def chart_references(node, seen: set | None = None) -> Iterator:
    seen = set() if seen is None else seen
    if id(node) in seen:
        return
    seen.add(id(node))
    if isinstance(node, (NumRef, StrRef, MultiLevelStrRef)):
        yield node
        return
    inner = node if isinstance(node, (list, tuple)) else vars(node).values() if isinstance(node, Serialisable) else ()
    for child in inner:
        yield from chart_references(child, seen)
