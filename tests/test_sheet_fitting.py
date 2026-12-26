import unittest

from openpyxl import load_workbook

from sheet_fixture import WorkbookFixture, run_office, run_office_python, write_json


BRANCHES = """
from openpyxl import Workbook
from openpyxl.styles import Font

workbook = Workbook()
sales = workbook.active
sales.title = "Sales"
sales["A1"] = "Sales by branch in thousands"
sales["A1"].font = Font(size=16, bold=True)
sales.append([])
sales.append(["Branch", "January", "February", "Long remark column"])
for row in (["Alpha", 966000, 801000, "ok"], ["Beta", 999000, 902000, "ok"]):
    sales.append(row)
sales["F4"] = 123456789012
sales["F4"].number_format = "#,##0"
for row in (4, 5, 6):
    for column in (2, 3):
        sales.cell(row, column).number_format = "#,##0"
sales["B6"].font = sales["C6"].font = Font(bold=True)
workbook.save("book.xlsx")
"""
TOTALS = {"op": "set_range", "sheet": "Sales", "cell": "A6", "values": [["Total", "=SUM(B4:B5)", "=SUM(C4:C5)"]]}


class WrittenValuesAreReadableTest(WorkbookFixture):
    def setUp(self):
        super().setUp()
        run_office_python(BRANCHES, self.directory)

    def narrow_columns(self, name="book.xlsx"):
        return {issue["location"] for issue in run_office(["check", name], self.directory)["issues"] if issue["code"] == "NUMBER_TOO_WIDE"}

    def widths(self, sheet="Sales"):
        return {letter: dimension.width for letter, dimension in load_workbook(self.directory / "book.xlsx")[sheet].column_dimensions.items()}

    def test_a_column_grows_for_the_bold_total_written_into_it_and_the_result_says_so(self):
        envelope = self.apply([TOTALS])
        self.assertEqual(envelope["status"], "ok", envelope)
        self.assertEqual(set(envelope["details"]["widenedColumns"]), {"Sales"})
        self.assertEqual(set(envelope["details"]["widenedColumns"]["Sales"]), {"B", "C"})
        self.assertEqual(self.narrow_columns(), {"Sales!F4"})

    def test_check_measures_the_weight_and_the_size_a_number_is_drawn_in(self):
        self.apply([TOTALS, {"op": "set_column_width", "sheet": "Sales", "column": "B", "width": 12}])
        self.assertNotIn("Sales!B6", self.narrow_columns())
        run_office_python("""
            from openpyxl import load_workbook
            from openpyxl.styles import Font
            workbook = load_workbook("book.xlsx")
            workbook["Sales"]["B6"].font = Font(size=20, bold=True)
            workbook.save("book.xlsx")
        """, self.directory)
        self.assertIn("Sales!B6", self.narrow_columns())

    def test_a_column_the_person_left_narrow_stays_as_it_was(self):
        self.apply([{"op": "set_cell", "sheet": "Sales", "cell": "A5", "value": "Gamma"}])
        self.assertEqual(self.widths(), {})

    def test_text_grows_its_column_only_where_the_next_cell_would_cut_it(self):
        self.apply([
            {"op": "set_range", "sheet": "Sales", "cell": "A5", "values": [["Northern warehouse"]]},
            {"op": "set_cell", "sheet": "Sales", "cell": "A8", "value": "A remark that runs over the empty cells beside it"},
        ])
        self.assertEqual(list(self.widths()), ["A"])
        self.assertLess(self.widths()["A"], 26)

    def test_a_text_that_a_new_value_beside_it_cuts_gets_its_room_back(self):
        self.apply([{"op": "set_cell", "sheet": "Sales", "cell": "B1", "value": 2026}])
        self.assertGreater(self.widths()["A"], 30)

    def test_a_title_written_large_gets_a_row_tall_enough_for_it(self):
        self.apply([
            {"op": "add_sheet", "name": "Rank"},
            {"op": "set_cell", "sheet": "Rank", "cell": "A1", "value": "Ranking"},
            {"op": "format_range", "sheet": "Rank", "range": "A1", "fontSize": 20},
        ])
        workbook = load_workbook(self.directory / "book.xlsx")
        self.assertGreater(workbook["Rank"].row_dimensions[1].height, 25)
        self.assertIsNone(workbook["Sales"].row_dimensions[1].height)

    def test_a_merged_title_is_never_cut_by_the_cells_it_spans(self):
        long_note = "This ranking reads the totals on the first sheet, so check the order again whenever a month is corrected there, and once more when a branch is added."
        self.apply([
            {"op": "add_sheet", "name": "Rank"},
            {"op": "set_range", "sheet": "Rank", "cell": "A1", "values": [["Branches by total of the half year"], [None], [long_note]]},
            {"op": "merge_cells", "sheet": "Rank", "range": "A1:C1"},
            {"op": "merge_cells", "sheet": "Rank", "range": "A3:C3"},
        ])
        rank = load_workbook(self.directory / "book.xlsx")["Rank"]
        self.assertGreater(sum(self.widths("Rank").values()), 30)
        self.assertEqual((rank["A1"].alignment.wrap_text, rank["A3"].alignment.wrap_text), (None, True))
        self.assertGreater(rank.row_dimensions[3].height, 30)

    def test_a_template_is_sized_for_its_values_and_never_for_its_placeholders(self):
        run_office_python("""
            from openpyxl import Workbook
            workbook = Workbook()
            workbook.active.append(["{{ lines.quantity_in_whole_units }}", "{{ lines.amount }}", "x"])
            workbook.save("template.xlsx")
        """, self.directory)
        write_json(self.directory / "values.json", {"lines": [{"quantity_in_whole_units": 3, "amount": 123456789012}, {"quantity_in_whole_units": 4, "amount": 5}]})
        self.assertNotEqual(run_office(["merge", "template.xlsx", "values.json", "book.xlsx"], self.directory)["status"], "error")
        self.assertEqual(list(self.widths("Sheet")), ["B"])
        self.assertEqual(self.narrow_columns(), set())


if __name__ == "__main__":
    unittest.main()
