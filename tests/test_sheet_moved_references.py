import sys
from pathlib import Path
import tempfile
import unittest

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, FormulaRule
from openpyxl.formula.translate import Translator
from openpyxl.styles import PatternFill
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula
from openpyxl.worksheet.pagebreak import Break
from openpyxl.worksheet.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"))

from sheet.formulas.dependencies import cell_region
from sheet.formulas.references import COLUMN_AXIS, ROW_AXIS, Shift, formula_references
from sheet.operations.operation_set import SHEET_OPERATIONS, load_editing
from sheet.operations.reference_holders import chart_references
from sheet.operations.structure import rename_sheet_references, shift_workbook
from sheet.workbook.moved_rules import origin_cell, range_texts

RED = PatternFill("solid", bgColor="FFC7CE")
FORMULAS = ["=D7*$E$7", "=SUM(D7:D14)", "=$D8+E$9", "=SUM(D:D)", "=Other!$B$8", "=SUM(Other!B7:B12)", "=D7+D14"]
RULE_FORMULAS = ["AND(H$5<=$F7,H$5+6>=$E7)", "$D7>$E$9", "H7=Other!$B$8", "$D7>Other!$B7"]


def plan_book() -> Workbook:
    book = Workbook()
    plan = book.active
    plan.title = "Plan"
    other = book.create_sheet("Other")
    for sheet in (plan, other):
        for row in range(1, 21):
            for column in range(1, 13):
                sheet.cell(row, column, f"{sheet.title} {row}/{column}")
    for row, formula in enumerate(FORMULAS, 7):
        plan.cell(row, 13, formula)
        other.cell(row, 13, formula.replace("Other!", "Plan!") if "Other!" in formula else formula)
    plan["N7"] = ArrayFormula("N7:N9", "=D7:D9&E7:E9")
    for formula in RULE_FORMULAS:
        plan.conditional_formatting.add("H7:L14", FormulaRule(formula=[formula], fill=RED))
    plan.conditional_formatting.add("D7:D14", CellIsRule(operator="greaterThan", formula=["$E$9"], fill=RED))
    plan.conditional_formatting.add("E7:E14", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="formula", end_value="$D$14", end_color="63BE7B"))
    other.conditional_formatting.add("C7:C14", FormulaRule(formula=["C7=Plan!$D$9"], fill=RED))
    for ranges, options in (("G7:G14", {"type": "list", "formula1": "Other!$B$7:$B$12"}), ("F7:F14", {"type": "custom", "formula1": "$F7>=$E7"})):
        validation = DataValidation(**options)
        validation.add(ranges)
        plan.add_data_validation(validation)
    book.defined_names["Rates"] = DefinedName("Rates", attr_text="Plan!$D$7:$D$14")
    plan.defined_names["Limit"] = DefinedName("Limit", attr_text="Plan!$E$9")
    chart = BarChart()
    chart.add_data(Reference(plan, min_col=4, min_row=6, max_row=14), titles_from_data=True)
    chart.set_categories(Reference(plan, min_col=2, min_row=7, max_row=14))
    other.add_chart(chart, "P2")
    plan["A1"].hyperlink = "#Other!B8"
    plan["A1"].hyperlink.location = "Other!B8"
    other["A1"].hyperlink = "#Plan!D9"
    other["A1"].hyperlink.location = "Plan!D9"
    plan.print_area = "A1:L14"
    plan.print_title_rows = "5:6"
    plan.freeze_panes = "C7"
    plan.merge_cells("A16:C17")
    plan.row_breaks.append(Break(id=10))
    plan.row_dimensions[12].hidden = True
    other.add_table(Table(displayName="Items", ref="E6:G14"))
    return book


def marks(book, reference: str, host: str) -> frozenset:
    region = cell_region(reference, host) if "#REF!" not in reference else None
    if region is None:
        return frozenset()
    sheet = next(sheet for sheet in book.worksheets if sheet.title.casefold() == region.sheet)
    return frozenset(cell.value for (row, column), cell in sheet._cells.items() if region.contains(region.sheet, row, column) and isinstance(cell.value, str) and "/" in cell.value and cell.data_type == "s")


def pointed(book, formula: str, host: str) -> frozenset:
    return frozenset().union(*(marks(book, reference, host) for reference in formula_references(formula if formula.startswith("=") else "=" + formula)))


def row_mark(cell) -> str:
    return next(other.value.split("/")[0] for (row, _), other in cell.parent._cells.items() if row == cell.row and isinstance(other.value, str) and "/" in other.value and other.data_type == "s")


def rule_cells(book, sheet, ranges: list[str], formula: str) -> dict:
    origin = origin_cell(ranges)
    cells = [cell for text in ranges for row in list(sheet[text]) for cell in row if isinstance(cell.value, str) and "/" in cell.value]
    return {cell.value: pointed(book, Translator("=" + formula, origin=origin).translate_formula(cell.coordinate), sheet.title) for cell in cells}


def pointers(book) -> dict:
    found = {"marks": all_marks(book)}
    for sheet in book.worksheets:
        for cell in list(sheet._cells.values()):
            if cell.data_type == "f":
                text = cell.value.text if isinstance(cell.value, ArrayFormula) else cell.value
                found["cell", row_mark(cell), isinstance(cell.value, ArrayFormula)] = pointed(book, text, sheet.title)
            if cell.hyperlink is not None:
                found["link", cell.value] = marks(book, cell.hyperlink.location, sheet.title)
        for formatting, rule in [(formatting, rule) for formatting in sheet.conditional_formatting for rule in formatting.rules]:
            formulas = list(rule.formula or []) + [value.val for value in (rule.colorScale.cfvo if rule.colorScale else ()) if value.type == "formula"]
            for formula in formulas:
                found.setdefault(("rule", book.index(sheet), rule.priority), {}).update(rule_cells(book, sheet, range_texts(formatting.sqref), formula))
        for validation in sheet.data_validations.dataValidation:
            found.setdefault(("validation", validation.type), {}).update(rule_cells(book, sheet, range_texts(validation.sqref), validation.formula1))
        for name, defined in sheet.defined_names.items():
            found["name", name] = marks(book, defined.attr_text, sheet.title)
        for table in sheet.tables.values():
            found["table", table.name] = marks(book, table.ref, sheet.title)
        for chart in sheet._charts:
            for number, holder in enumerate(chart_references(chart)):
                found["chart", number] = marks(book, holder.f, sheet.title)
        if sheet.print_area:
            found["print area"] = marks(book, sheet.print_area, sheet.title)
            found["print titles"] = marks(book, sheet.print_title_rows, sheet.title)
            found["frozen"] = marks(book, f"A1:XFD{int(sheet.freeze_panes[1:]) - 1}", sheet.title) if sheet.freeze_panes else None
            found["hidden"] = [marks(book, f"{row}:{row}", sheet.title) for row, dimension in sheet.row_dimensions.items() if dimension.hidden]
            found["break"] = [marks(book, f"{line.id}:{line.id}", sheet.title) for line in sheet.row_breaks.brk]
            found["merged"] = [marks(book, str(merged), sheet.title) for merged in sheet.merged_cells.ranges]
    return found


def without(value, gone: frozenset):
    if isinstance(value, frozenset):
        return value - gone
    if isinstance(value, dict):
        return {key: without(item, gone) for key, item in value.items() if key not in gone}
    return type(value)(without(item, gone) for item in value) if isinstance(value, (tuple, list)) else value


def all_marks(book) -> frozenset:
    return frozenset(cell.value for sheet in book.worksheets for cell in sheet._cells.values() if isinstance(cell.value, str) and "/" in cell.value and cell.data_type == "s")


class MovedReferencesTest(unittest.TestCase):
    maxDiff = None

    def assert_same_cells(self, before: dict, after: dict, gone: frozenset, moved: str) -> None:
        rows_gone = {mark.split("/")[0] for mark in gone if not any(kept.startswith(mark.split("/")[0] + "/") for kept in after["marks"])}
        for key, pointed_before in before.items():
            if key == "marks" or key[1:] and (key[1] in gone or key[1] in rows_gone):
                continue
            self.assertEqual(without(pointed_before, gone), without(after.get(key, {}), gone), f"{moved}: {key}")

    def test_everything_points_at_the_same_cells_after_rows_and_columns_come_and_go(self):
        shifts = [(axis, at, count) for axis, places in ((ROW_AXIS, (1, 3, 6, 7, 8, 9, 13, 15)), (COLUMN_AXIS, (1, 2, 4, 5, 8, 12))) for at in places for count in (1, 3, -1)]
        for sheet, (axis, at, count) in [(sheet, shift) for sheet in ("Plan", "Other") for shift in shifts]:
            if sheet == "Other" and (axis == COLUMN_AXIS and at in (5, 6, 7) or axis == ROW_AXIS and (at, count) == (6, -1)):
                continue
            book = plan_book()
            before, known = pointers(book), all_marks(book)
            shift_workbook(book, book[sheet], Shift(sheet, axis, at, count))
            with self.subTest(sheet=sheet, axis=axis, at=at, count=count):
                self.assert_same_cells(before, pointers(book), known - all_marks(book), f"{sheet} {axis} {at} {count}")

    def test_a_renamed_sheet_is_followed_everywhere(self):
        book = plan_book()
        before = pointers(book)
        rename_sheet_references(book, "Other", "Second half")
        book["Other"].title = "Second half"
        self.assertEqual(before, pointers(book))

    def applied(self, book, *operations):
        with tempfile.TemporaryDirectory() as directory:
            book.save(f"{directory}/book.xlsx")
            editing = load_editing(f"{directory}/book.xlsx")
            for index, operation in enumerate(operations):
                SHEET_OPERATIONS.planners[operation["op"]](editing, operation, f"ops[{index}]")()
            return editing.workbook

    def test_copied_cells_bring_their_rules_and_read_the_cells_beside_them(self):
        book = self.applied(plan_book(), {"op": "copy_range", "sheet": "Plan", "range": "D10:L10", "to": "D18"})
        plan = book["Plan"]
        added = [(range_texts(formatting.sqref), rule.formula) for formatting in plan.conditional_formatting for rule in formatting.rules if range_texts(formatting.sqref)[0].endswith("18")]
        self.assertIn((["H18:L18"], ["AND(H$5<=$F18,H$5+6>=$E18)"]), added)
        self.assertIn(("F18", "$F18>=$E18"), [(str(validation.sqref), validation.formula1) for validation in plan.data_validations.dataValidation])

    def test_a_copied_sheet_reads_itself(self):
        plan = plan_book()
        plan["Plan"]["M15"] = "=Plan!D7+Limit"
        copied = self.applied(plan, {"op": "duplicate_sheet", "sheet": "Plan", "name": "Copy"})["Copy"]
        self.assertEqual((copied["M15"].value, copied.defined_names["Limit"].attr_text), ("=Copy!D7+Limit", "Copy!$E$9"))

    def test_sorted_rows_keep_the_cells_outside_them(self):
        book = Workbook()
        for row in (["rate", 2, None], ["item", "size", "price"], ["b", 5, "=B3*B1+Other!A3"], ["a", 7, "=B4*B1+Other!A4"]):
            book.active.append(row)
        book.create_sheet("Other")
        sheet = self.applied(book, {"op": "sort_range", "range": "A2:C4", "by": "A"}).worksheets[0]
        self.assertEqual([[cell.value for cell in row] for row in sheet["A3:C4"]], [["a", 7, "=B3*B1+Other!A4"], ["b", 5, "=B4*B1+Other!A3"]])


if __name__ == "__main__":
    unittest.main()
