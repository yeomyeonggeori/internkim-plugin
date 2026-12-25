from pathlib import Path
import re
import unittest
from zipfile import ZipFile

from openpyxl import load_workbook

from doc_fixture import run_office, write_json
from sheet.declared.pages import SHAPES, page_plan
from test_workbook_declaration import DeclaredWorkbookFixture


ORCHARD = {
    "subject": "apple crates under a green tarpaulin", "signature": "figures stand on thin rules like slats", "paper": "#F2F5EE", "ink": "#1B241A",
    "accent": "#B3261E", "support": "#3F6B2A", "display": "Pretendard", "text": "Pretendard", "contrast": "firm", "corner": "square", "grouping": "rule", "density": "regular",
}
PLAIN_ROW_PIXELS = 27


def schedule(periods, rows, **more):
    return {
        "kind": "workbook", "title": "Orchard plan", "language": "en",
        "assumptions": [{"name": name, "value": value, "type": "amount", "unit": "USD"} for name, value in (("One", 900), ("Two", 300), ("Three", 100), ("Start", 50))],
        "schedules": [{"title": "Plan", "firstPeriod": "2027-01", "periods": periods, "rows": rows, **more}],
    }


ROWS = [
    {"name": "p", "formula": "One", "total": True}, {"name": "q", "formula": "Two", "total": True}, {"name": "r", "formula": "Three", "total": True},
    {"name": "s", "formula": "q + r", "total": True}, {"name": "t", "formula": "p - s", "total": True}, {"name": "u", "formula": "previous(u, Start) + t"}, {"name": "v", "formula": "s / p"},
]


class WorkbookLookTest(DeclaredWorkbookFixture):
    def build(self, declaration, *options):
        write_json(Path(self.directory.name, "book.workbook.json"), declaration)
        result = run_office(["create", "book.xlsx", "book.workbook.json", *options], self.directory.name)
        self.assertEqual(result["status"], "ok", result)
        return result, load_workbook(Path(self.directory.name, "book.xlsx"))

    def styles_by_label(self, sheet):
        return {row[0].value: row[1].style for row in sheet.iter_rows() if row[1].value is not None}

    def test_details_subtotals_and_results_are_told_apart_by_their_formulas(self):
        _, workbook = self.build(schedule(3, ROWS))
        styles = self.styles_by_label(workbook["Plan"])
        self.assertEqual({name: styles[name] for name in "pqrstuv"}, {"p": "Row", "q": "Detail", "r": "Detail", "s": "Subtotal", "t": "Subtotal", "u": "Total", "v": "Row"})

    def test_every_color_comes_from_the_theme_and_the_theme_from_the_look(self):
        write_json(Path(self.directory.name, "orchard.json"), ORCHARD)
        result, workbook = self.build({**schedule(3, ROWS, marks=["u < 0"]), "charts": [{"view": "Plan", "type": "line"}]}, "--look", "orchard.json")
        self.assertEqual(result["details"]["look"]["source"], "file")
        with ZipFile(Path(self.directory.name, "book.xlsx")) as package:
            parts = {name: package.read(name).decode("utf-8") for name in package.namelist() if name.endswith(".xml")}
        self.assertIn(ORCHARD["accent"][1:], parts["xl/theme/theme1.xml"].upper())
        self.assertEqual(re.findall(r'<(?:color|fgColor|bgColor) rgb="[^"]*"', parts["xl/styles.xml"]), [])
        chart = next(text for name, text in parts.items() if name.startswith("xl/charts/chart"))
        self.assertNotIn("srgbClr", chart)
        self.assertEqual((workbook["Plan"]["A1"].style, workbook["Assumptions"]["B3"].style), ("Title", "Input"))

    def test_a_file_without_a_look_is_still_ruled_and_says_which_look_it_took(self):
        result, workbook = self.build(schedule(3, ROWS))
        self.assertEqual(result["details"]["look"], {"source": "plain"})
        sheet = workbook["Plan"]
        self.assertFalse(sheet.sheet_view.showGridLines)
        self.assertEqual({(cell.border.left.style, cell.fill.fill_type) for row in sheet.iter_rows() for cell in row}, {(None, None)})

    def test_a_two_year_schedule_with_its_chart_prints_on_one_page(self):
        _, workbook = self.build({**schedule(24, ROWS), "charts": [{"view": "Plan", "type": "line"}]})
        sheet = workbook["Plan"]
        self.assertEqual((sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight, len(sheet.row_breaks.brk)), (1, 1, 0))

    def test_a_schedule_longer_than_a_page_draws_its_chart_above_it_and_repeats_only_its_header(self):
        _, workbook = self.build({**schedule(60, ROWS), "charts": [{"view": "Plan", "type": "line"}]})
        sheet = workbook["Plan"]
        header_row = next(row for row in range(1, sheet.max_row) if sheet.cell(row, 1).style == "Column Header")
        self.assertLess(sheet._charts[0].anchor.to.row + 1, header_row)
        self.assertEqual(sheet.print_title_rows, f"${header_row}:${header_row}")

    def test_a_table_too_wide_for_any_page_splits_into_even_parts_that_repeat_its_first_column(self):
        columns = [{"name": "Site"}, *({"name": f"Reading {letter}", "type": "quantity"} for letter in "ABCDEFGHIJKLMNOPQRSTUVWX")]
        table = {"name": "Readings", "columns": columns, "rows": [["North", *range(1000, 1024)]]}
        _, workbook = self.build({"kind": "workbook", "language": "en", "tables": [table]})
        sheet = workbook["Readings"]
        breaks = [entry.id for entry in sheet.col_breaks.brk]
        self.assertEqual(len(breaks), 1)
        self.assertLess(abs(breaks[0] - len(columns) / 2), 2)
        self.assertEqual(sheet.print_title_cols, "$A:$A")


class PagePlanTest(unittest.TestCase):
    def test_a_few_rows_too_many_shrink_onto_the_page_before_them(self):
        def pages(row_count):
            return page_plan(600, [(1, row_count)], dict.fromkeys(range(1, row_count + 1), PLAIN_ROW_PIXELS)).pages.count

        rows_on_a_page = int(SHAPES[0].content[1] // PLAIN_ROW_PIXELS)
        self.assertEqual([pages(count) for count in (rows_on_a_page, rows_on_a_page + 3, rows_on_a_page * 2)], [1, 1, 2])


if __name__ == "__main__":
    unittest.main()
