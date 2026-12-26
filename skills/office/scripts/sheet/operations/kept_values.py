from __future__ import annotations

import datetime

from openpyxl.utils.datetime import to_excel

from sheet.formulas.dependencies import DependencyReader, cell_position, propagate
from sheet.formulas.evaluation import BOOLEAN, ERROR, EXCEL_ERROR_CODES, TEXT, CachedValue, Evaluation, formula_cells, number_value
from sheet.operations.edited_cells import EditedCells
from sheet.workbook.fidelity import EditRecord


def kept_values(workbook, edited: EditedCells, record: EditRecord, evaluation: Evaluation) -> dict:
    if edited.source_path is None or not evaluation.not_evaluated:
        return {}
    formulas = {cell.key: cell.formula for cell in formula_cells(workbook)}
    written = {(sheet.title, cell.coordinate) for sheet in workbook.worksheets for cell in sheet._cells.values() if is_new(cell, sheet, edited, record)}
    moved = propagate(written | gone_cells(workbook, edited), formulas, DependencyReader(workbook))
    kept = {key: stored_value(workbook[key[0]][key[1]], edited) for key in evaluation.not_evaluated if key not in moved}
    return {key: value for key, value in kept.items() if value is not None}


def is_new(cell, sheet, edited: EditedCells, record: EditRecord) -> bool:
    known = edited.before[sheet].cells.get(cell) if sheet in edited.before else None
    if known is None:
        return cell.value is not None
    if known.value == cell.value:
        return False
    return not (isinstance(known.value, str) and cell.data_type == "f" and "=" + record.rewrite_formula_text(known.value[1:], edited.before[sheet].title) == cell.value)


def gone_cells(workbook, edited: EditedCells) -> set:
    return {
        (sheet.title, coordinate)
        for sheet, before in edited.before.items() if sheet in workbook.worksheets
        for cell, known in before.cells.items() if known.value is not None and cell.value is None and (coordinate := cell.coordinate) and sheet._cells.get(cell_position(coordinate)) in (cell, None)
    }


def stored_value(cell, edited: EditedCells) -> CachedValue | None:
    sheet = edited.before.get(cell.parent)
    known = sheet.cells.get(cell) if sheet is not None else None
    if known is None:
        return None
    return cached(edited.shown_source[sheet.title].cell(*known.place).value)


def cached(value: object) -> CachedValue | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return CachedValue(BOOLEAN, "1" if value else "0")
    if isinstance(value, (datetime.date, datetime.time, datetime.timedelta)):
        return number_value(float(to_excel(value)))
    if isinstance(value, (int, float)):
        return number_value(float(value))
    return CachedValue(ERROR if value in EXCEL_ERROR_CODES else TEXT, str(value))
