import json
from pathlib import Path
import re
import tempfile
import unittest

from openpyxl import load_workbook
from openpyxl.utils import range_boundaries

from doc_fixture import run_office


DECLARATIONS = sorted((Path(__file__).parent / "fixtures" / "declared_workbooks").glob("*.workbook.json"))
QUOTED_TEXT = re.compile(r'"[^"]*"')
REFERENCE = re.compile(r"(?:'((?:[^']|'')+)'!)?(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)")


def is_formula(cell):
    return isinstance(cell.value, str) and cell.value.startswith("=")


def cells_of(workbook):
    return [cell for sheet in workbook.worksheets for row in sheet.iter_rows() for cell in row]


def cells_read(workbook):
    for cell in filter(is_formula, cells_of(workbook)):
        for sheet, area in REFERENCE.findall(QUOTED_TEXT.sub("", cell.value)):
            first_column, first_row, last_column, last_row = range_boundaries(area)
            yield from ((sheet.replace("''", "'") or cell.parent.title, row, column) for row in range(first_row, last_row + 1) for column in range(first_column, last_column + 1))


class DeclaredWorkbookTest(unittest.TestCase):
    def test_unlike_kinds_of_work_all_compile_to_a_finished_workbook(self):
        for path in DECLARATIONS:
            with self.subTest(declaration=path.name), tempfile.TemporaryDirectory() as directory:
                result = run_office(["create", "book.xlsx", str(path)], directory)
                self.assertEqual((result["status"], result.get("issues", [])), ("ok", []))
                self.assertEqual(run_office(["check", "book.xlsx"], directory)["issues"], [])
                workbook, values = load_workbook(Path(directory, "book.xlsx")), load_workbook(Path(directory, "book.xlsx"), data_only=True)
                self.assert_every_computed_number_has_a_format(workbook, values)
                self.assert_inputs_are_the_typed_numbers_formulas_read(workbook)
                self.assert_every_table_stands_once(json.loads(path.read_text(encoding="utf-8")), result["details"])

    def assert_every_computed_number_has_a_format(self, workbook, values):
        for cell in filter(is_formula, cells_of(workbook)):
            value = values[cell.parent.title][cell.coordinate].value
            self.assertFalse(isinstance(value, str) and value.startswith("#"), f"{cell.parent.title}!{cell.coordinate} is {value}")
            if isinstance(value, (int, float)):
                self.assertNotEqual(cell.number_format, "General", f"{cell.parent.title}!{cell.coordinate}")

    def assert_inputs_are_the_typed_numbers_formulas_read(self, workbook):
        read = set(cells_read(workbook))
        typed = {(cell.parent.title, cell.row, cell.column) for cell in cells_of(workbook) if isinstance(cell.value, (int, float)) and cell.number_format != "General"}
        inputs = {(cell.parent.title, cell.row, cell.column) for cell in cells_of(workbook) if cell.style in ("Input", "Document Input") and cell.value is not None}
        self.assertEqual({place for place in inputs if isinstance(workbook[place[0]].cell(*place[1:]).value, str) and workbook[place[0]].cell(*place[1:]).value.startswith("=")}, set())
        self.assertLessEqual(typed & read, inputs)

    def assert_every_table_stands_once(self, declaration, details):
        shown = [*details["views"], *(details.get("tables") or [])]
        self.assertEqual(len({view["title"] for view in shown}), len(shown))
        self.assertLessEqual(len(details["views"]), sum(len(declaration.get(name) or []) for name in ("documents", "views", "schedules")) + len(declaration.get("tables") or []))


if __name__ == "__main__":
    unittest.main()
