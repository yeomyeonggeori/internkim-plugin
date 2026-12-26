import re
import sys
import unittest
import zipfile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.pagebreak import Break
import pypdfium2

from sheet_fixture import SCRIPTS_PATH, WorkbookFixture, run_office, run_office_python

sys.path.insert(0, str(SCRIPTS_PATH))

from fonts.preview import FontRegistry  # noqa: E402
from render.office_preview import Preview  # noqa: E402
from sheet.preview.colors import theme_palette  # noqa: E402
from sheet.preview.pages import SheetPreviewer  # noqa: E402

ROW_EMU = 190500
CHART_AT_ROW = r"""
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D

workbook = Workbook()
sheet = workbook.active
sheet.title = "{title}"
for row in [["item", "amount"], ["a", 4], ["b", -2], ["c", 7]]:
    sheet.append(row)
if {last_row}:
    sheet.cell(row={last_row}, column=1, value="note")
chart = BarChart()
chart.title = "{title}"
chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=4), titles_from_data=True)
sheet.add_chart(chart, OneCellAnchor(_from=AnchorMarker(col=3, row={top}), ext=XDRPositiveSize2D(2857500, {height})))
workbook.save("book.xlsx")
"""
TWO_CELL_CHART = r"""
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor

workbook = Workbook()
sheet = workbook.active
for row in [["week", "visits"], ["w1", 30], ["w2", 45], ["w3", 41]]:
    sheet.append(row)
chart = LineChart()
chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=4), titles_from_data=True)
sheet.add_chart(chart, TwoCellAnchor(_from=AnchorMarker(col=3, row=2), to=AnchorMarker(col=9, row={end_row}, rowOff={end_offset})))
workbook.save("book.xlsx")
"""
LONG_TEXT = "Weighed on the depot scale before wrapping"
MONTHS = [["month", "sales", "margin"], ["Jan", 120, 0.21], ["Feb", 150, 0.24], ["Mar", 90, 0.18], ["Apr", 170, 0.27]]


def ink_heights(page, print_scale: int) -> list[int]:
    image = page.render(scale=400 / print_scale).to_pil().convert("L")
    inked = [low < 128 for low, _ in (image.crop((0, row, image.width, row + 1)).getextrema() for row in range(image.height))]
    return [len(run) for run in "".join("x" if has_ink else " " for has_ink in inked).split()]


class RunningTextTest(unittest.TestCase):
    def laid_out(self, cell, text=LONG_TEXT, last_row=4, **alignment):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["parcel", None, "weight"])
        sheet[f"C{last_row}"] = 1
        sheet[cell] = text
        sheet[cell].alignment = Alignment(**alignment)
        previewer = SheetPreviewer(workbook, workbook, "", theme_palette(workbook.loaded_theme), FontRegistry(), Preview(title=""))
        return previewer, previewer.sheet_pages(sheet, sheet)

    def printed_cells(self, pages):
        return [f"{get_column_letter(columns[0])}{rows[0]}:{get_column_letter(columns[-1])}{rows[-1]}" for _, columns, rows, _, _ in pages]

    def test_the_pages_reach_as_far_as_a_text_runs_over_empty_cells(self):
        for name, cell, arguments, expected in (
            ("on from the last column", "C2", {}, "A1:G4"),
            ("on from the first column", "A3", {}, "A1:E4"),
            ("to both sides of a centred cell", "C2", {"horizontal": "center"}, "A1:E4"),
            ("to the left of a right-aligned cell", "C2", {"horizontal": "right"}, "A1:C4"),
            ("wrapped", "C2", {"wrap_text": True}, "A1:C4"),
            ("turned", "C2", {"textRotation": 90}, "A1:C4"),
            ("shrunk to its cell", "C2", {"shrink_to_fit": True}, "A1:C4"),
            ("up to a neighbour with a value", "A4", {}, "A1:C4"),
            ("a formula written longer than its result", "C2", {"text": f'=IF(A1="", "{LONG_TEXT}", "no")'}, "A1:C4"),
        ):
            with self.subTest(name):
                self.assertEqual(self.printed_cells(self.laid_out(cell, **arguments)[1]), [expected])

    def test_a_text_running_over_the_page_edge_goes_on_only_on_the_page_beside_it(self):
        previewer, pages = self.laid_out("A60", f"{LONG_TEXT}, {LONG_TEXT}, {LONG_TEXT}", last_row=58)
        self.assertEqual(self.printed_cells(pages), ["A1:J46", "A47:J60", "K47:M60"])
        drawn = [LONG_TEXT in previewer.page_html(number, 3, *page) for number, page in enumerate(pages, start=1)]
        self.assertEqual(drawn, [False, True, True])


class RenderedPagesTest(WorkbookFixture):
    def render(self):
        envelope = run_office(["render", "book.xlsx"], self.directory)
        self.assertNotEqual(envelope["status"], "error", envelope)
        return envelope, (self.directory / "book-preview" / "preview.html").read_text(encoding="utf-8")

    def chart_svgs(self, preview):
        return re.findall(r"<svg.*?</svg>", preview, flags=re.DOTALL)

    def test_a_print_area_is_read_on_a_sheet_whose_name_holds_a_comma(self):
        self.create_workbook([{"title": "Sales, 2027", "rows": MONTHS}])
        self.apply([{"op": "set_page_setup", "printArea": "A1:B3"}])
        envelope, _ = self.render()
        self.assertEqual([page["cells"] for page in envelope["details"]["pageContents"]], ["A1:B3"])

    def test_a_note_under_a_table_of_ours_is_drawn_whole_and_cut_at_a_print_area(self):
        self.create_workbook([{"title": "Sales", "rows": MONTHS}])
        self.apply([{"op": "set_cell", "sheet": "Sales", "cell": "A8", "value": LONG_TEXT}])
        envelope, _ = self.render()
        self.assertEqual([page["cells"] for page in envelope["details"]["pageContents"]], ["A1:E8"])
        self.apply([{"op": "set_page_setup", "printArea": "A1:C8"}])
        envelope, _ = self.render()
        self.assertEqual([page["cells"] for page in envelope["details"]["pageContents"]], ["A1:C8"])

    def test_a_combo_chart_draws_its_bars_and_its_line_on_a_second_axis(self):
        self.create_workbook([{"title": "Sales", "rows": MONTHS}])
        self.apply([{"op": "add_chart", "type": "combo", "range": "A1:C5", "anchor": "E2", "title": "Sales and margin"}])
        _, preview = self.render()
        svg = self.chart_svgs(preview)[0]
        self.assertEqual(svg.count("<rect x=") - 1 - 2, 4)
        self.assertEqual(svg.count("<polyline"), 1)
        self.assertRegex(svg, r'text-anchor="start" dominant-baseline="middle">0.30<')
        self.assertIn(">margin<", svg)

    def test_a_pie_is_drawn_in_the_slice_colors_it_was_given(self):
        self.create_workbook([{"title": "Sales", "rows": MONTHS}])
        self.apply([{"op": "add_chart", "type": "pie", "range": "A1:B5", "anchor": "E2", "colors": ["111111", "222222", "333333", "444444"]}])
        _, preview = self.render()
        fills = re.findall(r'fill="(#[0-9a-f]{6})"', self.chart_svgs(preview)[0])
        self.assertEqual([color for color in ("#111111", "#222222", "#333333", "#444444") if color in fills], ["#111111", "#222222", "#333333", "#444444"])
        self.apply([{"op": "add_chart", "type": "bar", "range": "A1:C5", "anchor": "E20", "colors": ["AA0000", "00AA00"]}])
        _, preview = self.render()
        bar_fills = set(re.findall(r'fill="(#[0-9a-f]{6})"', self.chart_svgs(preview)[1]))
        self.assertTrue({"#aa0000", "#00aa00"} <= bar_fills, bar_fills)

    def test_horizontal_stacked_bars_stay_horizontal_and_stacked(self):
        self.create_workbook([{"title": "Sales", "rows": [["team", "won", "lost"], ["North", 4, 2], ["South", 3, 5]]}])
        self.apply([{"op": "add_chart", "type": "bar", "range": "A1:C3", "anchor": "E2", "horizontal": True, "stacked": True}])
        _, preview = self.render()
        bars = re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="#', self.chart_svgs(preview)[0])
        north_won, north_lost = bars[1], bars[3]
        self.assertEqual(north_won[1], north_lost[1])
        self.assertAlmostEqual(float(north_won[0]) + float(north_won[2]), float(north_lost[0]), delta=0.2)
        self.assertGreater(float(north_won[2]), float(north_won[3]))

    def test_a_chart_across_a_page_break_draws_its_rest_on_the_next_page_and_says_so(self):
        self.create_workbook([{"title": "Sales", "rows": [["day", "sales"]] + [[f"d{index}", index] for index in range(1, 61)]}])
        self.apply([{"op": "add_chart", "type": "line", "range": "A1:B13", "anchor": "D40", "title": "Daily sales", "width": 10}])
        envelope, preview = self.render()
        self.assertNotIn("BLANK_PAGE", [issue["code"] for issue in envelope["issues"]])
        contents = envelope["details"]["pageContents"]
        self.assertEqual([(page["page"], page["sheet"]) for page in contents], [(1, "Sales"), (2, "Sales")])
        self.assertTrue(contents[0]["cells"].startswith("A1:") and contents[1]["cells"].startswith("A"))
        self.assertEqual([page["drawings"] for page in contents], [[{"chart": "Daily sales", "type": "line", "shown": "part, cut at the page edge"}]] * 2)
        self.assertEqual(len(self.chart_svgs(preview)), 2)

    def chart_at_row(self, title, top, height, last_row=0):
        run_office_python(CHART_AT_ROW.format(title=title, top=top, height=height, last_row=last_row), self.directory)
        envelope, _ = self.render()
        return envelope

    def test_a_drawing_reaches_a_row_only_as_far_as_it_can_be_seen(self):
        for title, top, rows, overshoot, last_printed in (
            ("Edge", 0, 10, 1500, 10),
            ("매출 차트", 5, 17, 4000, 22),
            ("Tiny", 12, 3, 900, 15),
            ("Half a row", 5, 17, ROW_EMU // 2, 23),
            ("Exact", 20, 8, 0, 28),
        ):
            with self.subTest(title=title):
                contents = self.chart_at_row(title, top, rows * ROW_EMU + overshoot)["details"]["pageContents"]
                self.assertEqual([page["cells"].split(":")[1][1:] for page in contents], [str(last_printed)])

    def test_a_two_cell_drawing_ends_in_the_row_its_corner_is_seen_in(self):
        for end_row, end_offset, last_printed in ((20, 0, 20), (20, 1000, 20), (20, ROW_EMU // 2, 21), (35, 0, 35)):
            with self.subTest(end_row=end_row, end_offset=end_offset):
                run_office_python(TWO_CELL_CHART.format(end_row=end_row, end_offset=end_offset), self.directory)
                contents = self.render()[0]["details"]["pageContents"]
                self.assertEqual([page["cells"].split(":")[1][1:] for page in contents], [str(last_printed)])

    def test_a_drawing_ending_a_hair_past_a_page_break_is_whole_on_its_page_and_absent_from_the_next(self):
        envelope = self.chart_at_row("Quarterly", 29, 17 * ROW_EMU + 1500, last_row=60)
        contents = envelope["details"]["pageContents"]
        self.assertEqual([page.get("drawings") for page in contents], [[{"chart": "Quarterly", "type": "column", "shown": "whole"}], None])
        self.assertNotIn("BLANK_PAGE", [issue["code"] for issue in envelope["issues"]])

    def test_a_drawing_ending_a_hair_into_the_next_page_adds_no_page(self):
        envelope = self.chart_at_row("Quarterly", 29, 17 * ROW_EMU + 1500)
        self.assertEqual(envelope["details"]["pageCount"], 1)
        self.assertNotIn("BLANK_PAGE", [issue["code"] for issue in envelope["issues"]])

    def test_a_merged_title_does_not_grow_its_row(self):
        heading = "판매 실적 원본 데이터 (판매실적_2026.csv · 2026-04~2026-09)"
        self.create_workbook([{"title": "Sales", "heading": heading, "rows": MONTHS}])
        run_office_python("""
            from openpyxl import load_workbook
            from openpyxl.styles import Alignment
            workbook = load_workbook("book.xlsx")
            workbook["Sales"].merge_cells("A1:C1")
            workbook["Sales"]["A1"].alignment = Alignment(wrap_text=True)
            workbook.save("book.xlsx")
        """, self.directory)
        _, preview = self.render()
        first_row = re.search(r"grid-template-rows:([\d.]+)px", preview).group(1)
        self.assertLess(float(first_row), 30)

    def test_a_contact_sheet_gives_a_portrait_page_beside_a_landscape_one_its_own_shape(self):
        self.create_workbook([{"title": "Wide", "rows": MONTHS}, {"title": "Tall", "rows": MONTHS}])
        self.apply([{"op": "page_setup", "sheet": "Wide", "orientation": "landscape"}, {"op": "page_setup", "sheet": "Tall", "orientation": "portrait"}])
        envelope, _ = self.render()
        contact_sheet = (self.directory / envelope["details"]["contactSheets"][0]).read_bytes()
        width, height = (int.from_bytes(contact_sheet[start:start + 4], "big") for start in (16, 20))
        self.assertGreater(height / width, 0.7)

    def test_a_page_with_nothing_on_it_is_reported_with_its_number(self):
        self.create_workbook([{"title": "Sales", "rows": MONTHS}])
        self.apply([{"op": "set_cell", "cell": "A200", "value": "note"}])
        envelope, _ = self.render()
        issue = next(issue for issue in envelope["issues"] if issue["code"] == "BLANK_PAGE")
        self.assertIn("3 of 5 printed pages show nothing: page 2 (Sales), page 3 (Sales), page 4 (Sales)", issue["message"])
        self.assertIn("print area", issue["suggestion"])

    def test_a_full_sheet_reports_no_blank_page(self):
        self.create_workbook([{"title": "Sales", "rows": MONTHS}])
        envelope, _ = self.render()
        self.assertNotIn("BLANK_PAGE", [issue["code"] for issue in envelope["issues"]])

    def test_a_sheet_printing_pages_wide_is_a_print_defect_with_a_fit_to_width_fix(self):
        header = [f"항목{index}" for index in range(1, 13)]
        self.create_workbook([{"title": "넓은표", "rows": [header, list(range(1, 13))], "columnWidths": {letter: 10 for letter in "ABCDEFGHIJKL"}}])
        rendered, _ = self.render()
        checked = run_office(["check", "book.xlsx"], self.directory)
        for envelope in (rendered, checked):
            issue = next(issue for issue in envelope["issues"] if issue["code"] == "SHEET_PRINTS_WIDE")
            self.assertEqual((issue["location"], issue["fix"]), ("넓은표", [{"op": "set_page_setup", "sheet": "넓은표", "fitToWidth": 1}]))
        self.assertNotIn("PREVIEW_APPROXIMATED", [issue["code"] for issue in rendered["issues"]])
        self.assertEqual(self.apply(issue["fix"])["status"], "ok")
        self.assertNotIn("SHEET_PRINTS_WIDE", [issue["code"] for issue in run_office(["check", "book.xlsx"], self.directory)["issues"]])
        self.assertEqual(self.render()[0]["details"]["pageCount"], 1)

    def test_a_width_the_author_spread_over_pages_is_left_alone(self):
        header = [f"항목{index}" for index in range(1, 13)]
        self.create_workbook([{"title": "넓은표", "rows": [header, list(range(1, 13))], "columnWidths": {letter: 18 for letter in "ABCDEFGHIJKL"}}])
        self.apply([{"op": "set_page_setup", "fitToWidth": 2, "fitToHeight": 0}])
        self.assertNotIn("SHEET_PRINTS_WIDE", [issue["code"] for issue in self.render()[0]["issues"]])

    def test_a_chart_cut_at_the_page_edge_is_offered_a_place_under_the_tables(self):
        self.create_workbook([{"title": "Sales", "rows": MONTHS}])
        self.apply([{"op": "add_chart", "type": "line", "range": "A1:B5", "anchor": "F2", "width": 20}])
        issue = next(issue for issue in run_office(["check", "book.xlsx"], self.directory)["issues"] if issue["code"] == "SHEET_PRINTS_WIDE")
        self.assertIn('edit_chart "anchor": "A7"', issue["suggestion"])

    def test_a_chart_beside_the_data_that_shrinks_the_fitted_page_is_moved_under_the_data(self):
        rows = [["지역", "목표", "실적", "달성률", "고객수", "비고"]] + [[f"지역{index}", 100 + index, 90 + index, 0.9, index, "-"] for index in range(1, 21)]
        self.create_workbook([{"title": "요약", "rows": rows}])
        self.apply([{"op": "add_chart", "type": "line", "range": "A1:C21", "anchor": "G2", "width": 20}, {"op": "set_page_setup", "fitToWidth": 1, "fitToHeight": 0}])
        rendered, checked = self.render()[0], run_office(["check", "book.xlsx"], self.directory)
        for envelope in (rendered, checked):
            issue = next(issue for issue in envelope["issues"] if issue["code"] == "SHEET_PRINTS_SMALL")
            self.assertIn("11 pt body text prints at", issue["message"])
            self.assertIn("8 pt", issue["message"])
            self.assertIn("chart 0", issue["message"])
            self.assertEqual(issue["fix"], [{"op": "edit_chart", "sheet": "요약", "chart": 0, "anchor": "A23"}])
        self.assertEqual(self.apply(issue["fix"])["status"], "ok")
        print_codes = {"SHEET_PRINTS_SMALL", "SHEET_PRINTS_WIDE"}
        self.assertEqual([issue["code"] for issue in run_office(["check", "book.xlsx"], self.directory)["issues"] if issue["code"] in print_codes], [])
        self.assertEqual([issue["code"] for issue in self.render()[0]["issues"] if issue["code"] in print_codes], [])

    def test_a_table_too_wide_to_read_on_one_page_turns_landscape_or_spreads_over_pages(self):
        cases = (
            (10, {"op": "set_page_setup", "sheet": "넓은표", "orientation": "landscape", "fitToWidth": 1}),
            (12, {"op": "set_page_setup", "sheet": "넓은표", "fitToWidth": 2}),
        )
        for column_count, page_setup in cases:
            with self.subTest(columns=column_count):
                letters = "ABCDEFGHIJKL"[:column_count]
                header = [f"항목{index}" for index in range(1, column_count + 1)]
                self.create_workbook([{"title": "넓은표", "rows": [header, list(range(1, column_count + 1))], "columnWidths": {letter: 18 for letter in letters}}])
                wide = next(issue for issue in run_office(["check", "book.xlsx"], self.directory)["issues"] if issue["code"] == "SHEET_PRINTS_WIDE")
                self.assertEqual(wide["fix"], [page_setup])
                self.assertEqual(self.apply([{"op": "set_page_setup", "fitToWidth": 1}])["status"], "ok")
                small = next(issue for issue in run_office(["check", "book.xlsx"], self.directory)["issues"] if issue["code"] == "SHEET_PRINTS_SMALL")
                self.assertEqual(small["fix"], [page_setup])
                self.assertEqual(self.apply(small["fix"])["status"], "ok")
                remaining = [issue["code"] for issue in run_office(["check", "book.xlsx"], self.directory)["issues"]]
                self.assertNotIn("SHEET_PRINTS_SMALL", remaining)
                self.assertNotIn("SHEET_PRINTS_WIDE", remaining)

    def test_a_fit_that_keeps_the_text_readable_and_a_low_print_scale(self):
        header = [f"항목{index}" for index in range(1, 10)]
        self.create_workbook([{"title": "표", "rows": [header, list(range(1, 10))], "columnWidths": {letter: 12 for letter in "ABCDEFGHI"}}])
        self.apply([{"op": "set_page_setup", "fitToWidth": 1}])
        self.assertNotIn("SHEET_PRINTS_SMALL", [issue["code"] for issue in run_office(["check", "book.xlsx"], self.directory)["issues"]])
        self.apply([{"op": "set_page_setup", "scale": 50}])
        issue = next(issue for issue in run_office(["check", "book.xlsx"], self.directory)["issues"] if issue["code"] == "SHEET_PRINTS_SMALL")
        self.assertIn("prints at 50% of full size", issue["message"])
        self.assertEqual(self.apply(issue["fix"])["status"], "ok")
        self.assertNotIn("SHEET_PRINTS_SMALL", [issue["code"] for issue in run_office(["check", "book.xlsx"], self.directory)["issues"]])

    def test_fit_to_one_page_tall_and_printed_gridlines_shape_the_pages(self):
        self.create_workbook([{"title": "일지", "rows": [["일자", "건수"]] + [[f"{day}일", day] for day in range(1, 151)]}])
        self.assertGreater(self.render()[0]["details"]["pageCount"], 1)
        self.assertEqual(self.apply([{"op": "set_page_setup", "fitToHeight": 1, "fitToWidth": 0, "printGridlines": True}])["status"], "ok")
        sheet = load_workbook(self.directory / "book.xlsx")["일지"]
        self.assertEqual((sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight, sheet.print_options.gridLines), (0, 1, True))
        self.apply([{"op": "set_cell", "sheet": "일지", "cell": "D2", "value": "메모"}])
        envelope, preview = self.render()
        self.assertEqual(envelope["details"]["pageCount"], 1)
        self.assertIn("border-right:1px solid #d0d0d0", preview.replace(": ", ":"))


SHARES = [["분기", "국내", "해외"], ["1분기", 30, 10], ["2분기", 20, 20], ["3분기", 45, 5]]


class PrintedTextTest(WorkbookFixture):
    def printed(self, workbook):
        workbook.save(self.directory / "book.xlsx")
        run_office(["convert", "book.xlsx", "book.pdf"], self.directory)
        return pypdfium2.PdfDocument(self.directory / "book.pdf")

    def test_a_letter_whole_at_full_size_is_whole_at_every_print_scale(self):
        scales = (100, 83, 60, 46)
        workbook = Workbook()
        for scale in scales:
            sheet = workbook.create_sheet(f"at {scale}")
            sheet.page_setup.scale = scale
            for row in range(1, 13):
                sheet.cell(row, 1, "훌륭 Hj")
        workbook.remove(workbook.worksheets[0])
        full, *shrunken = [ink_heights(page, scale) for page, scale in zip(self.printed(workbook), scales, strict=True)]
        self.assertEqual(len(full), 12)
        for scale, heights in zip(scales[1:], shrunken, strict=True):
            with self.subTest(scale=scale):
                self.assertEqual(len(heights), 12)
                self.assertGreaterEqual(min(heights), min(full) - 2)

    def test_a_turned_heading_is_in_the_pdf_on_every_page(self):
        workbook = Workbook()
        sheet = workbook.active
        for number in range(3):
            row = number * 5 + 1
            sheet.row_dimensions[row].height = 60
            for column, degrees in enumerate((90, 180, 45), 1):
                sheet.cell(row, column, f"turned{degrees}").alignment = Alignment(textRotation=degrees)
            sheet.row_breaks.append(Break(id=row + 4))
        words = [sorted(page.get_textpage().get_text_range().split()) for page in self.printed(workbook)]
        self.assertEqual(words, [["turned180", "turned45", "turned90"]] * 3)


class PercentChartTest(WorkbookFixture):
    def chart_xml(self, number):
        with zipfile.ZipFile(self.directory / "book.xlsx") as archive:
            return archive.read(f"xl/charts/chart{number}.xml").decode()

    def test_percent_stacked_columns_and_percent_slices_are_written_and_drawn(self):
        self.create_workbook([{"title": "매출", "rows": SHARES}])
        envelope = self.apply([
            {"op": "add_chart", "type": "bar", "range": "A1:C4", "stacked": "percent", "dataLabels": "value", "anchor": "E2"},
            {"op": "add_chart", "type": "pie", "range": "A1:B4", "dataLabels": "category_percent", "anchor": "E20"},
            {"op": "add_chart", "type": "area", "range": "A1:C4", "stacked": "percent", "anchor": "E38"},
        ])
        self.assertEqual(envelope["status"], "ok", envelope)
        columns = self.chart_xml(1)
        self.assertIn('<grouping val="percentStacked"/>', columns)
        self.assertIn('formatCode="0%"', columns)
        self.assertIn('<showVal val="1"/>', columns)
        self.assertIn('<showCatName val="1"/><showSerName val="0"/><showPercent val="1"/>', self.chart_xml(2))
        self.assertIn('<grouping val="percentStacked"/>', self.chart_xml(3))
        run_office(["render", "book.xlsx"], self.directory)
        svgs = re.findall(r"<svg.*?</svg>", (self.directory / "book-preview" / "preview.html").read_text(encoding="utf-8"), flags=re.DOTALL)
        heights = [float(height) for height in re.findall(r'<rect x="[\d.]+" y="[\d.]+" width="[\d.]+" height="([\d.]+)" fill="#', svgs[0])[1:]]
        self.assertAlmostEqual(heights[0] + heights[3], heights[1] + heights[4], delta=0.2)
        self.assertIn(">100%<", svgs[0])
        self.assertIn(">30<", svgs[0])
        self.assertIn(">1분기 32%<", svgs[1])
        self.assertIn(">100%<", svgs[2])

    def test_percent_labels_on_a_chart_without_slices_are_refused(self):
        self.create_workbook([{"title": "매출", "rows": SHARES}])
        issue = self.apply([{"op": "add_chart", "type": "bar", "range": "A1:C4", "dataLabels": "percent"}])["issues"][0]
        self.assertEqual((issue["code"], issue["location"]), ("OPERATION_NOT_APPLICABLE", "ops[0].dataLabels"))
        self.assertIn('"stacked": "percent"', issue["suggestion"])



class StyleRuleTest(WorkbookFixture):
    def test_strikethrough_rotation_theme_colors_and_text_rules_are_written_and_drawn(self):
        self.create_workbook([{"title": "현황", "rows": [["이름", "상태", "점수"], ["이샘플", "완료", 90], ["박예시", "진행 중", 40], ["최견본", None, 70]]}])
        envelope = self.apply([
            {"op": "format_range", "sheet": "현황", "range": "A2", "strikethrough": True, "textRotation": 45},
            {"op": "format_range", "sheet": "현황", "range": "A3", "textRotation": -30},
            {"op": "format_range", "sheet": "현황", "range": "B1", "textRotation": "vertical"},
            {"op": "format_range", "sheet": "현황", "range": "A1:C1", "fill": "accent1+40%", "fontColor": "dk2"},
            {"op": "add_conditional_format", "sheet": "현황", "range": "B2:B4", "rule": "begins_with", "value": "완", "fill": "C6EFCE"},
            {"op": "add_conditional_format", "sheet": "현황", "range": "B2:B4", "rule": "ends_with", "value": "중", "fill": "FFEB9C"},
            {"op": "add_conditional_format", "sheet": "현황", "range": "B2:B4", "rule": "blank", "fill": "D9D9D9"},
            {"op": "add_conditional_format", "sheet": "현황", "range": "C2:C4", "rule": "color_scale", "minColor": "F8696B", "midColor": "FFFFFF", "maxColor": "63BE7B", "minValue": 0, "midValue": 50, "maxValue": 100},
        ])
        self.assertEqual(envelope["status"], "ok", envelope)
        sheet = load_workbook(self.directory / "book.xlsx")["현황"]
        self.assertEqual((sheet["A2"].font.strike, sheet["A2"].alignment.textRotation, sheet["A3"].alignment.textRotation, sheet["B1"].alignment.textRotation), (True, 45, 120, 255))
        self.assertEqual((sheet["A1"].fill.fgColor.theme, sheet["A1"].fill.fgColor.tint, sheet["A1"].font.color.theme), (4, 0.4, 3))
        rules = [rule for formatting in sheet.conditional_formatting for rule in formatting.rules]
        self.assertEqual([rule.type for rule in rules], ["beginsWith", "endsWith", "containsBlanks", "colorScale"])
        self.assertEqual([(cfvo.type, cfvo.val) for cfvo in rules[3].colorScale.cfvo], [("num", 0.0), ("num", 50.0), ("num", 100.0)])
        run_office(["render", "book.xlsx"], self.directory)
        compact = (self.directory / "book-preview" / "preview.html").read_text(encoding="utf-8").replace(": ", ":")
        for drawn in ("text-decoration:line-through;display:inline-block;transform:rotate(-45deg)", "rotate(30deg)", "background:#95b3d7", "background:#c6efce", "background:#ffeb9c", "background:#d9d9d9", "background:#fee1e1"):
            with self.subTest(drawn=drawn):
                self.assertIn(drawn, compact)

    def test_a_color_name_or_a_theme_alias_is_answered_with_the_exact_value(self):
        self.create_workbook([{"title": "현황", "rows": [["이름", "점수"], ["이샘플", 90]]}])
        issues = self.apply([{"op": "format_range", "range": "A1", "fill": "red", "fontColor": "background1+10%"}])["issues"]
        self.assertEqual([(issue["location"], issue["suggestion"]) for issue in issues], [("ops[0].fontColor", 'use "lt1+10%"'), ("ops[0].fill", 'use "FF0000" for red')])


if __name__ == "__main__":
    unittest.main()
