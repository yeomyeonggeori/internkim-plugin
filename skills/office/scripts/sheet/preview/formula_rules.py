from __future__ import annotations

from pathlib import Path
import tempfile

from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter

from sheet.formulas.evaluation import BOOLEAN, NUMBER, evaluate_workbook, qualified
from sheet.workbook.access import open_workbook
from sheet.workbook.moved_rules import origin_cell, parse_number, range_texts


TRIAL_SHEET = "InternKimRules"
MOST_TRIED_CELLS = 20000
CELL_CONDITIONS = {
    "greaterThan": "{cell}>({0})", "greaterThanOrEqual": "{cell}>=({0})", "lessThan": "{cell}<({0})", "lessThanOrEqual": "{cell}<=({0})",
    "equal": "{cell}=({0})", "notEqual": "{cell}<>({0})", "between": "AND({cell}>=({0}),{cell}<=({1}))", "notBetween": "OR({cell}<({0}),{cell}>({1}))",
}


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
        origin = origin_cell(range_texts(formatting.sqref))
        for rule in filter(is_tried, formatting.rules):
            for cells in formatting.sqref.ranges:
                for row, column in cells.cells:
                    formula = Translator(f"={condition(rule, origin)}", origin=origin).translate_formula(f"{get_column_letter(column)}{row}")
                    yield rule, row, column, qualified(formula[1:], worksheet.title)


def is_tried(rule) -> bool:
    if not rule.formula:
        return False
    return rule.type == "expression" or rule.type == "cellIs" and any(parse_number(formula) is None for formula in rule.formula)


def condition(rule, cell: str) -> str:
    return rule.formula[0] if rule.type == "expression" else CELL_CONDITIONS[rule.operator].format(*rule.formula, cell=cell)


def is_true(value) -> bool:
    return value is not None and value.cell_type in (BOOLEAN, NUMBER) and float(value.text) != 0
