from pathlib import Path
import re
import unittest
from zipfile import ZipFile

from openpyxl import load_workbook

from doc_fixture import run_office, write_json
from render_fixture import can_render
from core.css_color import contrast_ratio, hex_oklch
from look.derive import Look
from look.seeds import seeds_of
from sheet.declared.pages import SHAPES, page_plan
from sheet.declared.styles import mark_colors, workbook_styles
from sheet.preview.colors import css_color
from sheet.preview.formula_rules import cells_matching_formula_rules
from test_workbook_declaration import DeclaredWorkbookFixture


ORCHARD = {
    "subject": "apple crates under a green tarpaulin", "paper": "#F2F5EE", "ink": "#1B241A",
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
        result, workbook = self.build({**schedule(3, ROWS, marks=[{"when": "u < 0"}]), "charts": [{"view": "Plan", "type": "line"}]}, "--look", "orchard.json")
        self.assertEqual(result["details"]["look"]["source"], "file")
        with ZipFile(Path(self.directory.name, "book.xlsx")) as package:
            parts = {name: package.read(name).decode("utf-8") for name in package.namelist() if name.endswith(".xml")}
        self.assertIn(ORCHARD["accent"][1:], parts["xl/theme/theme1.xml"].upper())
        self.assertEqual(re.findall(r'<(?:color|fgColor|bgColor) rgb="[^"]*"', parts["xl/styles.xml"]), [])
        chart = next(text for name, text in parts.items() if name.startswith("xl/charts/chart"))
        self.assertNotIn("srgbClr", chart)
        self.assertEqual((workbook["Plan"]["A1"].style, workbook["Assumptions"]["B3"].style), ("Title", "Input"))

    def test_a_figure_warns_only_when_it_meets_a_mark_declared_a_problem(self):
        def figures_warned(*marks):
            find = [{"find": "lowest", "row": "u"}, {"find": "first", "when": "u > 0"}, {"find": "highest", "row": "s"}]
            _, workbook = self.build(schedule(3, ROWS, marks=list(marks), find=find))
            sheet = workbook["Plan"]
            matched = cells_matching_formula_rules(workbook, Path(self.directory.name, "book.xlsx"))
            return {sheet.cell(row - 1, column).value for cells in matched.values() for row, column in cells if sheet.cell(row, column).style.endswith("Key Figure")}

        self.assertEqual(figures_warned({"when": "u < 1000"}), set())
        self.assertEqual(figures_warned({"when": "u < 1000", "means": "problem"}), {"Lowest u", "First period with u > 0"})
        self.assertEqual(figures_warned({"when": "u < 0", "means": "problem"}), set())

    def test_a_highlight_never_looks_like_a_warning(self):
        def colors(accent, means):
            seeds, problems = seeds_of({**ORCHARD, "accent": accent}, "look.json")
            self.assertEqual(problems, [])
            return mark_colors(Look(seeds), means)["fontColor"]

        self.assertEqual([colors(accent, "notice") for accent in ("#1E7A4F", "#A86A00", "#B3261E", "#E85D1A")], ["hlink", "hlink", "dk1", "dk1"])
        self.assertEqual({colors(accent, "problem") for accent in ("#1E7A4F", "#B3261E")}, {"accent4"})

    def input_ground(self, accent, support):
        look = Look(seeds_of({**ORCHARD, "accent": accent, "support": support}, "look.json")[0])
        style = next(style for style in workbook_styles(look) if style.name == "Input")
        return css_color(style.fill.fgColor, tuple(look.theme_colors(look.print).values()))

    def test_an_input_is_told_from_a_result_and_never_looks_like_an_error(self):
        for accent, support, is_tinted in (("#B3261E", "#3F6B2A", True), ("#1E5AA0", "#7A7F7A", True), ("#B3261E", "#7A7F7A", False), ("#E85D1A", "#7A7F7A", False), ("#1E5AA0", "#B3261E", True)):
            with self.subTest(accent=accent, support=support):
                ground = self.input_ground(accent, support)
                self.assertGreater(contrast_ratio(ground, "FFFFFF"), 1.05)
                self.assertEqual(hex_oklch(ground)[1] > 0.012, is_tinted)
                self.assertGreater(min(abs(hex_oklch(ground)[2] - red) for red in (hex_oklch("B3261E")[2], hex_oklch("E85D1A")[2])) if is_tinted else 90, 40)

    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_titles_take_the_display_family_through_the_theme(self):
        write_json(Path(self.directory.name, "orchard.json"), {**ORCHARD, "display": "NanumMyeongjo"})
        _, workbook = self.build({**schedule(3, ROWS), "charts": [{"view": "Plan", "type": "line", "title": "Balance"}]}, "--look", "orchard.json")
        title = workbook["Plan"]["A1"].font
        self.assertEqual((title.name, title.scheme, workbook["Plan"]["A4"].font.scheme), ("NanumMyeongjo", "major", "minor"))
        with ZipFile(Path(self.directory.name, "book.xlsx")) as package:
            self.assertRegex(package.read("xl/theme/theme1.xml").decode("utf-8"), r'majorFont>\s*<a:latin typeface="NanumMyeongjo"')
        rendered = run_office(["render", "book.xlsx", "--sheet", "Plan"], self.directory.name)
        preview = Path(self.directory.name, rendered["details"]["preview"]).read_text(encoding="utf-8")
        for text in ("Orchard plan", "Balance"):
            self.assertRegex(preview, rf'NanumMyeongjo[^<]*>(<[^>]*>)*{text}<')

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
