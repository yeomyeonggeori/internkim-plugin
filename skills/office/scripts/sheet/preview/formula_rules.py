from __future__ import annotations

from pathlib import Path
import tempfile

from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter

from sheet.formulas.evaluation import BOOLEAN, NUMBER, evaluate_workbook, qualified
from sheet.workbook.access import open_workbook


TRIAL_SHEET = "InternKimRules"
MOST_TRIED_CELLS = 20000


def cells_matching_formula_rules(workbook, source_path: Path) -> dict[int, set]:
    trials = [(id(rule), row, column, formula) for worksheet in workbook.worksheets for rule, row, column, formula in formula_rule_cells(worksheet)][:MOST_TRIED_CELLS]
    if not trials:
        return {}
    with tempfile.TemporaryDirectory(prefix="office-rules-") as directory:
        tried = open_workbook(str(source_path))
        sheet = tried.create_sheet(TRIAL_SHEET)
        for position, (*_, formula) in enumerate(trials, start=1):
            sheet.cell(position, 1, f"={formula}")
        path = str(Path(directory) / "rules.xlsx")
        tried.save(path)
        values = evaluate_workbook(path).values
    matching: dict[int, set] = {}
    for position, (rule, row, column, _) in enumerate(trials, start=1):
        if is_true(values.get((TRIAL_SHEET, f"A{position}"))):
            matching.setdefault(rule, set()).add((row, column))
    return matching


def formula_rule_cells(worksheet):
    for formatting in worksheet.conditional_formatting:
        row, column = min((cells.min_row, cells.min_col) for cells in formatting.sqref.ranges)
        origin = f"{get_column_letter(column)}{row}"
        for rule in formatting.rules:
            if rule.type != "expression" or not rule.formula:
                continue
            for cells in formatting.sqref.ranges:
                for row, column in cells.cells:
                    formula = Translator(f"={rule.formula[0]}", origin=origin).translate_formula(f"{get_column_letter(column)}{row}")
                    yield rule, row, column, qualified(formula[1:], worksheet.title)


def is_true(value) -> bool:
    return value is not None and value.cell_type in (BOOLEAN, NUMBER) and float(value.text) != 0
