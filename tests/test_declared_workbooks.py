import json
from pathlib import Path
import re
import tempfile
import unittest

from openpyxl import load_workbook
from openpyxl.utils import range_boundaries

from doc_fixture import run_office, write_json
from sheet.compile_workbook import compile_declaration


DECLARATIONS = sorted((Path(__file__).parent / "fixtures" / "declared_workbooks").glob("*.workbook.json"))
QUOTED_TEXT = re.compile(r'"[^"]*"')
REFERENCE = re.compile(r"(?:'((?:[^']|'')+)'!)?(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)")


def is_formula(cell):
    return isinstance(cell.value, str) and cell.value.startswith("=")


def cells_of(workbook):
    return [cell for sheet in workbook.worksheets for row in sheet.iter_rows() for cell in row]


def cells_in(area):
    first_column, first_row, last_column, last_row = range_boundaries(area)
    return [(row, column) for row in range(first_row, last_row + 1) for column in range(first_column, last_column + 1)]


def cells_read(workbook):
    for cell in filter(is_formula, cells_of(workbook)):
        for sheet, area in REFERENCE.findall(QUOTED_TEXT.sub("", cell.value)):
            yield from ((sheet.replace("''", "'") or cell.parent.title, row, column) for row, column in cells_in(area))


class DeclaredWorkbookTest(unittest.TestCase):
    def test_unlike_kinds_of_work_all_compile_to_a_finished_workbook(self):
        for path in DECLARATIONS:
            with self.subTest(declaration=path.name), tempfile.TemporaryDirectory() as directory:
                result = run_office(["create", "book.xlsx", str(path)], directory)
                self.assertEqual((result["status"], result.get("issues", [])), ("ok", []))
                self.assertEqual(run_office(["check", "book.xlsx"], directory)["issues"], [])
                workbook, values = load_workbook(Path(directory, "book.xlsx")), load_workbook(Path(directory, "book.xlsx"), data_only=True)
                self.assert_every_computed_number_has_a_format(workbook, values)
                self.assert_inputs_are_the_typed_numbers_formulas_read(workbook, result["details"]["views"])
                declaration = json.loads(path.read_text(encoding="utf-8"))
                self.assert_every_table_stands_once(declaration, result["details"])
                self.assert_formulas_give_the_compiled_values(declaration, workbook, values)

    def test_a_total_rate_reads_the_sums_of_columns_that_show_no_total(self):
        packed = {"name": "Packing", "columns": [{"name": "Line"}, {"name": "Packed", "type": "quantity"}, {"name": "Damaged", "type": "quantity"}, {"name": "Damage rate", "formula": "Damaged / Packed"}], "rows": [["Alder", 400, 10], ["Birch", 600, 40]]}
        declaration = {"kind": "workbook", "language": "en", "tables": [packed], "views": [{"title": "Damage", "rows": ["Line"], "measures": ["Packed", "Damage rate"], "totals": True}]}
        with tempfile.TemporaryDirectory() as directory:
            write_json(Path(directory, "book.json"), declaration)
            result = run_office(["create", "book.xlsx", "book.json"], directory)
            self.assertEqual(result["details"]["views"][0]["rows"][-1], ["Total", "1,000", "", "5.0%"])
            self.assert_formulas_give_the_compiled_values(declaration, *(load_workbook(Path(directory, "book.xlsx"), data_only=data_only) for data_only in (False, True)))

    def assert_formulas_give_the_compiled_values(self, declaration, workbook, values):
        for placed in compile_declaration(declaration).views:
            for (row, column), expected in placed.values.items():
                cell = workbook[placed.spot.sheet].cell(row, column)
                if is_formula(cell) and expected is not None:
                    self.assertAlmostEqual(values[placed.spot.sheet].cell(row, column).value, float(expected), 6, f"{placed.title} {cell.coordinate}")

    def assert_every_computed_number_has_a_format(self, workbook, values):
        for cell in filter(is_formula, cells_of(workbook)):
            value = values[cell.parent.title][cell.coordinate].value
            is_point_left_out = value == "#N/A" and cell.parent.column_dimensions[cell.column_letter].hidden
            self.assertFalse(isinstance(value, str) and value.startswith("#") and not is_point_left_out, f"{cell.parent.title}!{cell.coordinate} is {value}")
            if isinstance(value, (int, float)):
                self.assertNotEqual(cell.number_format, "General", f"{cell.parent.title}!{cell.coordinate}")

    def assert_inputs_are_the_typed_numbers_formulas_read(self, workbook, views):
        read = set(cells_read(workbook))
        typed = {(cell.parent.title, cell.row, cell.column) for cell in cells_of(workbook) if isinstance(cell.value, (int, float)) and cell.number_format != "General"}
        named = {(view["sheet"], row, column) for view in views for typed in view.get("typed", []) for area in typed["cells"] for row, column in cells_in(area)}
        inputs = named | {(cell.parent.title, cell.row, cell.column) for cell in cells_of(workbook) if cell.style == "Input" and cell.value is not None}
        self.assertEqual({place for place in inputs if isinstance(workbook[place[0]].cell(*place[1:]).value, str) and workbook[place[0]].cell(*place[1:]).value.startswith("=")}, set())
        self.assertLessEqual(typed & read, inputs)

    def assert_every_table_stands_once(self, declaration, details):
        shown = [*details["views"], *(details.get("tables") or [])]
        self.assertEqual(len({view["title"] for view in shown}), len(shown))
        self.assertLessEqual(len(details["views"]), sum(len(declaration.get(name) or []) for name in ("documents", "views", "schedules")) + len(declaration.get("tables") or []))


if __name__ == "__main__":
    unittest.main()
