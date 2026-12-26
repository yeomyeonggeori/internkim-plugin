import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from test_workbook_documents import QUOTE
from test_workbook_grids import PLAN, ROTA
from test_workbook_measurements import READINGS
from test_workbook_ranking import LADDER
from test_workbook_reading import PLAN as CASH_PLAN, SCHOOL
from core.office_result import OfficeFailure
from sheet.create_xlsx import create_declared


WORDS = {
    "kind": "workbook", "language": "en", "title": "Rowing club",
    "tables": [{"name": "Club", "columns": [{"name": "Name"}, {"name": "Season"}], "rows": [["Sample Rowers", "Spring"]]}],
    "views": [{"title": "Club", "table": "Club", "measures": ["Name"]}],
}
STALL = {
    "kind": "workbook", "language": "en", "title": "Jam stall",
    "assumptions": [{"name": "Rent", "value": 300, "type": "amount", "unit": "EUR"}, {"name": "Rise", "value": "5%", "type": "percent"}],
    "scenarios": [{"name": "Now"}, {"name": "Moved", "set": {"Rent": "Rent * (1 + Rise)"}}],
    "tables": [
        {"name": "Sales", "columns": [{"name": "Jar"}, {"name": "Month", "ordered": True}, {"name": "Sold", "type": "quantity", "combine": "sum"}, {"name": "Takings", "formula": "Sold * 4", "type": "amount", "unit": "EUR"}], "rows": [["Plum", "Jan", 30], ["Fig", "Jan", 12], ["Plum", "Feb", 22], ["Fig", "Feb", 15]]},
        {"name": "Result", "columns": [{"name": "Kept", "formula": "sum(Sales.Takings) - Rent"}]},
    ],
    "views": [
        {"title": "Result", "table": "Result", "measures": ["Kept"]},
        {"title": "By month", "table": "Sales", "rows": ["Jar"], "columns": "Month", "measure": "Takings", "totals": True, "add": [{"name": "Change", "expression": "percentChange(Takings, Month)"}]},
    ],
    "charts": [{"view": "By month", "type": "column", "title": "Takings"}],
}
DECLARATIONS = {"rota": ROTA, "plan": PLAN, "readings": READINGS, "ladder": LADDER, "quote": QUOTE, "cash plan": CASH_PLAN, "school": SCHOOL, "words": WORDS, "stall": STALL}


def parts_of(node, path=()):
    children = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for name, child in children:
        if isinstance(node, dict):
            yield (*path, name)
        yield from parts_of(child, (*path, name))


def without(declaration, path, is_emptied):
    changed = copy.deepcopy(declaration)
    owner = changed
    for name in path[:-1]:
        owner = owner[name]
    if is_emptied:
        owner[path[-1]] = []
    else:
        del owner[path[-1]]
    return changed


def variants(declaration):
    for path in parts_of(declaration):
        yield path, without(declaration, path, is_emptied=False)
    for path in parts_of(declaration):
        if path[-1] in ("rows", "columns", "measures"):
            yield (*path, "emptied"), without(declaration, path, is_emptied=True)


class PartsLeftOutTest(unittest.TestCase):
    def test_a_declaration_without_any_one_of_its_parts_is_made_or_refused_by_name(self):
        with tempfile.TemporaryDirectory() as directory:
            arguments = SimpleNamespace(source=str(Path(directory, "book.workbook.json")), output=str(Path(directory, "book.xlsx")), look=None)
            for name, declaration in DECLARATIONS.items():
                self.assertEqual(create_declared(arguments, declaration).output_path, arguments.output)
                for path, changed in variants(declaration):
                    with self.subTest(declaration=name, without=".".join(map(str, path))):
                        self.assertTrue(self.is_made_or_refused(arguments, changed))

    def is_made_or_refused(self, arguments, declaration):
        try:
            return bool(create_declared(arguments, json.loads(json.dumps(declaration))).output_path)
        except OfficeFailure as refusal:
            return all(issue.message for issue in refusal.issues)


if __name__ == "__main__":
    unittest.main()
