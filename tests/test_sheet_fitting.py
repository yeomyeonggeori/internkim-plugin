import re
import unittest
import zipfile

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


EXCEL_ROWS = """
import zipfile
from openpyxl import Workbook
from openpyxl.styles import Alignment

workbook = Workbook()
sheet = workbook.active
sheet.title = "Notes"
sheet.column_dimensions["A"].width = 20
for row, (text, height) in enumerate({rows!r}, start=1):
    sheet.cell(row, 1, text).alignment = Alignment(wrap_text=True)
    sheet.row_dimensions[row].height = height
if {merged!r}:
    sheet.merge_cells({merged!r})
workbook.save("plain.xlsx")
with zipfile.ZipFile("plain.xlsx") as plain, zipfile.ZipFile({name!r}, "w") as stored:
    for item in plain.infolist():
        content = plain.read(item)
        for row in {automatic!r} if item.filename.endswith("sheet1.xml") else ():
            before, found, after = content.partition(b'<row r="%d"' % row)
            content = before + found + b' spans="1:1"' + after.replace(b' customHeight="1"', b"", 1)
        stored.writestr(item, content)
"""
ONE_LINE, TWO_LINES = "Depot scale", "Weighed on the depot scale"
FOUR_LINES = "Weighed on the depot scale before the pallets were wrapped there"


class RowsOfAnExcelFileTest(WorkbookFixture):
    def store(self, rows, automatic, merged=None, name="book.xlsx"):
        run_office_python(EXCEL_ROWS.format(rows=rows, automatic=automatic, merged=merged, name=name), self.directory)

    def heights(self):
        with zipfile.ZipFile(self.directory / "book.xlsx") as archive:
            sheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        rows = (dict(re.findall(r'(\w+)="([^"]*)"', row)) for row in re.findall(r"<row ([^>]*)>", sheet))
        return {int(row["r"]): (float(row["ht"]), "customHeight" in row) for row in rows if "ht" in row}

    def rewrite(self, *texts, before=()):
        return self.apply([*before, *({"op": "set_cell", "sheet": "Notes", "cell": cell, "value": text} for cell, text in texts)])["details"].get("grownRows")

    def test_an_automatic_height_follows_the_text_and_stays_automatic(self):
        self.store([(TWO_LINES, 30), (FOUR_LINES, 60), (TWO_LINES, 33), (TWO_LINES, 30), (None, 15)], automatic=(1, 2, 3, 4, 5))
        grown = self.rewrite(("A1", FOUR_LINES), ("A2", ONE_LINE), ("A3", FOUR_LINES), ("A5", FOUR_LINES))
        self.assertEqual(self.heights(), {1: (60, False), 2: (15, False), 3: (66, False), 4: (30, False), 5: (60, False)})
        self.assertIsNone(grown)

    def test_a_fixed_height_grows_only_for_a_text_that_no_longer_fits_and_the_result_says_so(self):
        self.store([(TWO_LINES, 30), (TWO_LINES, 90), (FOUR_LINES, 60), (FOUR_LINES, 20), (TWO_LINES, 30)], automatic=())
        grown = self.rewrite(("A1", FOUR_LINES), ("A2", FOUR_LINES), ("A3", ONE_LINE), ("A4", f"{FOUR_LINES} {FOUR_LINES}"))
        self.assertEqual(self.heights(), {1: (60, True), 2: (90, True), 3: (60, True), 4: (20, True), 5: (30, True)})
        self.assertEqual(grown, {"Notes": {"1": 60}})

    def test_a_height_set_in_the_same_edit_is_kept(self):
        self.store([(TWO_LINES, 30)], automatic=(1,))
        self.assertIsNone(self.rewrite(("A1", FOUR_LINES), before=[{"op": "set_row_height", "sheet": "Notes", "row": 1, "height": 24}]))
        self.assertEqual(self.heights(), {1: (24, True)})

    def test_a_row_keeps_its_kind_of_height_where_rows_move(self):
        self.store([(TWO_LINES, 30), (TWO_LINES, 30)], automatic=(1,))
        grown = self.rewrite(("A3", FOUR_LINES), ("A4", FOUR_LINES), before=[{"op": "insert_rows", "sheet": "Notes", "at": 1, "count": 2}])
        self.assertEqual(self.heights(), {3: (60, False), 4: (60, True)})
        self.assertEqual(grown, {"Notes": {"4": 60}})

    def test_a_row_grown_for_a_merged_text_is_fixed_because_excel_never_sizes_it(self):
        self.store([(TWO_LINES, 30)], automatic=(1,), merged="A1:B1")
        self.assertEqual(self.rewrite(("A1", f"{FOUR_LINES} {FOUR_LINES}")), {"Notes": {"1": self.heights()[1][0]}})
        self.assertEqual(self.heights()[1], (75, True))

    def test_a_filled_template_makes_room_for_its_values(self):
        self.store([("{{ remark }}", 15), ("{{ remark }}", 15), (TWO_LINES, 30)], automatic=(1, 3), name="template.xlsx")
        write_json(self.directory / "values.json", {"remark": FOUR_LINES})
        envelope = run_office(["merge", "template.xlsx", "values.json", "book.xlsx"], self.directory)
        self.assertEqual(self.heights(), {1: (60, False), 2: (60, True), 3: (30, False)})
        self.assertEqual(envelope["details"]["grownRows"], {"Notes": {"2": 60}})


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
