import re
import sys
import unittest

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from sheet_fixture import SCRIPTS_PATH

sys.path.insert(0, str(SCRIPTS_PATH))

from fonts.preview import FontRegistry  # noqa: E402
from render.office_preview import Preview  # noqa: E402
from sheet.cell_lines import wrapped_lines  # noqa: E402
from sheet.cell_room import DEFAULT_ROW_POINTS  # noqa: E402
from sheet.preview.colors import theme_palette  # noqa: E402
from sheet.preview.pages import SheetPreviewer  # noqa: E402
from core.units import points_to_pixels  # noqa: E402

HEADING = "Actual weight measured on arrival"
TAG = re.compile(r"<[^>]+>")


class LineBreakTest(unittest.TestCase):
    def test_a_line_ends_where_excel_ends_it(self):
        for text, capacity, lines in (
            ("weighed on arrival", 10, ["weighed on", "arrival"]),
            ("alpha beta gam 1234-567", 21, ["alpha beta gam 1234-", "567"]),
            ("either/or and 10/20", 8, ["either/o", "r and", "10/20"]),
            ("a well-worn 1234--567", 7, ["a well-", "worn", "1234--", "567"]),
            ("가나다라 마바사 아자차카타 파하", 5, ["가나다라", "마바사", "아자차카타", "파하"]),
            ("가나다라 마바사", 3, ["가나다", "라", "마바사"]),
            ("重さを「箱」で量る。", 4, ["重さを", "「箱」で", "量る。"]),
            ("  set in  twice", 9, ["  set in", "twice"]),
            ("one\n\nthree", 9, ["one", "", "three"]),
        ):
            with self.subTest(text):
                self.assertEqual(wrapped_lines(text, capacity, len), lines)


class WrappedRowTest(unittest.TestCase):
    def drawn(self, value, width=11, merged=None, **font):
        workbook = Workbook()
        sheet = workbook.active
        sheet["A1"] = value
        sheet["A1"].alignment = Alignment(wrap_text=True)
        sheet["A1"].font = Font(name="Calibri", **font)
        sheet.column_dimensions["A"].width = width
        if merged:
            sheet.merge_cells(merged)
        previewer = SheetPreviewer(workbook, workbook, "", theme_palette(workbook.loaded_theme), FontRegistry(), Preview(title=""))
        page = previewer.sheet_pages(sheet, sheet)[0]
        return page[-1].heights[1] / points_to_pixels(DEFAULT_ROW_POINTS), TAG.sub("", previewer.page_html(1, 1, *page)).split("\n")

    def test_a_row_without_a_height_is_as_tall_as_the_lines_drawn_in_it(self):
        for width in (6, 9, 11, 16, 24, 60):
            with self.subTest(width=width):
                height, lines = self.drawn(HEADING, width)
                self.assertEqual(height, len(lines))
                self.assertEqual("".join(lines).replace(" ", ""), HEADING.replace(" ", ""))

    def test_only_a_text_in_a_cell_of_its_own_makes_its_row_taller(self):
        for name, value, merged in (("a number", 1234567890123, None), ("a formula", f'=IF(B1="", "{HEADING}", "")', None), ("a merged text", HEADING, "A1:B1")):
            with self.subTest(name):
                self.assertEqual(self.drawn(value, merged=merged)[0], 1)

    def test_lines_of_a_large_font_are_as_far_apart_as_its_own_row(self):
        height, lines = self.drawn(HEADING, 16, sz=22)
        self.assertEqual(height, 2 * len(lines))
