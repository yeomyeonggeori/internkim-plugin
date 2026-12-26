import re
import unittest
import zipfile

from sheet_fixture import WorkbookFixture, run_office

PRICING_ROWS = [
    ["region", "qty", "price", "amount", "share"],
    ["Seoul", 2, 1.5, "=B2*C2", "=D2/$D$4"],
    ["Busan", 3, 2, "=B3*C3", "=D3/$D$4"],
    ["Total", "", "", "=SUM(D2:D3)", '=IF(D4>8,"high","low")'],
]
SUMMARY_ROWS = [["grand", "=Pricing!D4*2", "='요약 시트'!A2+1"], [10]]


class FormulaValueTest(WorkbookFixture):
    def create_pricing(self):
        self.create_workbook([{"title": "Pricing", "rows": PRICING_ROWS}, {"title": "요약 시트", "rows": SUMMARY_ROWS}])

    def test_every_formula_keeps_its_text_and_gains_its_computed_value(self):
        self.create_pricing()
        cells = self.cells()
        self.assertEqual((cells["D2"]["formula"], cells["D2"]["value"]), ("B2*C2", "3"))
        self.assertEqual((cells["D4"]["formula"], cells["D4"]["value"]), ("SUM(D2:D3)", "9"))
        self.assertEqual((cells["E2"]["formula"], cells["E2"]["value"]), ("D2/$D$4", "0.3333333333333333"))
        self.assertEqual((cells["E4"]["formula"], cells["E4"]["value"], cells["E4"]["type"]), ('IF(D4>8,"high","low")', "high", "str"))

    def test_a_formula_reading_another_sheet_is_computed(self):
        self.create_pricing()
        cells = self.cells(part_name="xl/worksheets/sheet2.xml")
        self.assertEqual((cells["B1"]["formula"], cells["B1"]["value"]), ("Pricing!D4*2", "18"))
        self.assertEqual((cells["C1"]["formula"], cells["C1"]["value"]), ("'요약 시트'!A2+1", "11"))

    def test_an_error_result_is_stored_as_an_error_value(self):
        self.create_workbook([{"title": "Sheet", "rows": [[1, 0, "=A1/B1"]]}])
        cell = self.cells()["C1"]
        self.assertEqual((cell["formula"], cell["value"], cell["type"]), ("A1/B1", "#DIV/0!", "e"))

    def test_an_uncomputable_formula_is_kept_without_a_value_and_reported(self):
        envelope = self.create_workbook([{"title": "Sheet", "rows": [[1, "=BAHTTEXT(A1)", "=B1&A1"]]}])
        cells = self.cells()
        self.assertEqual((cells["B1"]["formula"], cells["B1"]["value"]), ("BAHTTEXT(A1)", None))
        self.assertEqual([issue["code"] for issue in envelope["issues"]], ["FORMULA_NOT_EVALUATED"])
        self.assertIn("Sheet!B1", envelope["issues"][0]["message"])
        self.assertEqual(envelope["status"], "warning")

    def test_a_comparison_counted_through_a_double_negation_is_computed(self):
        formulas = ["=SUMPRODUCT(--(A1:A3<3))", "=SUMPRODUCT(--(A1:A3>1),A1:A3)", "=12/--A2", "=2^--A2"]
        self.create_workbook([{"title": "Sheet", "rows": [[1, formulas[0], formulas[1]], [2, formulas[2], formulas[3]], [5]]}])
        cells = self.cells()
        self.assertEqual([cells[cell]["value"] for cell in ("B1", "C1", "B2", "C2")], ["2", "7", "6", "4"])
        self.assertEqual(cells["B1"]["formula"], "SUMPRODUCT(--(A1:A3<3))")

    def test_appended_rows_recompute_the_totals_that_were_already_there(self):
        self.create_pricing()
        envelope = self.apply([{"op": "append_rows", "rows": [["Daegu", 5, 1, "=B5*C5"]]}])
        self.assertEqual(envelope["status"], "ok", envelope)
        cells = self.cells()
        self.assertEqual((cells["D5"]["formula"], cells["D5"]["value"]), ("B5*C5", "5"))
        self.assertEqual(cells["D4"]["value"], "9")

    def store(self, coordinate, value, name="book.xlsx"):
        path = self.directory / name
        with zipfile.ZipFile(path) as package:
            parts = {part: package.read(part) for part in package.namelist()}
        sheet = "xl/worksheets/sheet1.xml"
        parts[sheet] = re.sub(rf'(<c r="{coordinate}"[^>]*>(?:(?!</c>).)*</f>)(<v ?/>)?'.encode(), rf"\g<1><v>{value}</v>".encode(), parts[sheet])
        with zipfile.ZipFile(path, "w") as package:
            for part, content in parts.items():
                package.writestr(part, content)

    def test_what_the_engine_cannot_compute_keeps_its_stored_value_until_a_cell_it_reads_changes(self):
        self.create_workbook([{"title": "Sheet", "rows": [["note", "in", "out"], ["a", 4, "=BAHTTEXT(B2)"], ["b", 5, "=BAHTTEXT(B3)"]]}])
        for coordinate in ("C2", "C3"):
            self.store(coordinate, 77)
        envelope = self.apply([{"op": "insert_rows", "at": 2}, {"op": "set_cell", "cell": "B4", "value": 6}])
        cells = self.cells()
        self.assertEqual([(cells[cell]["formula"], cells[cell]["value"]) for cell in ("C3", "C4")], [("BAHTTEXT(B3)", "77"), ("BAHTTEXT(B4)", None)])
        self.assertIn("Excel computes them when it opens the file: Sheet!C3, Sheet!C4", envelope["issues"][0]["message"])

    def test_a_formula_nobody_can_read_is_reported_and_kept(self):
        self.create_workbook([{"title": "Sheet", "rows": [[1, "=A1+1"], [2, "=A2+1"]]}])
        path = self.directory / "book.xlsx"
        with zipfile.ZipFile(path) as package:
            parts = {part: package.read(part) for part in package.namelist()}
        parts["xl/worksheets/sheet1.xml"] = parts["xl/worksheets/sheet1.xml"].replace(b"A1+1", b"WORKDAY(A1,1,&amp;#55092;&amp;#51068;!A2)")
        with zipfile.ZipFile(path, "w") as package:
            for part, content in parts.items():
                package.writestr(part, content)
        issues = {issue["code"]: issue["message"] for issue in run_office(["check", "book.xlsx"], self.directory)["issues"]}
        self.assertIn("Sheet!B1", issues["FORMULA_SYNTAX"])
        self.assertIn(run_office(["read", "book.xlsx"], self.directory)["status"], ("ok", "warning"))
        self.assertNotEqual(self.apply([{"op": "insert_rows", "at": 1}])["status"], "error")
        self.assertEqual(self.cells()["B2"]["formula"], "WORKDAY(A1,1,&#55092;&#51068;!A2)")


if __name__ == "__main__":
    unittest.main()
