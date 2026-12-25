import sys
import unittest

from openpyxl import load_workbook

from sheet_fixture import SCRIPTS_PATH, WorkbookFixture, run_office_python

sys.path.insert(0, str(SCRIPTS_PATH))

from core.css_color import contrast_ratio, hex_oklch  # noqa: E402


STYLED_WORKBOOK = """
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

workbook = Workbook()
sheet = workbook.active
sheet.title = "Sales"
side = Side(style="thin", color="CBD5E1")
for row in [["item", "amount", "share"], ["A", 1000, 0.25], ["B", 2000, 0.5], ["C", 3000, 0.75]]:
    sheet.append(row)
for row in sheet["A3:C3"]:
    for cell in row:
        cell.font = Font(bold=True, color="FF0000")
        cell.fill = PatternFill("solid", fgColor="FFF2CC")
        cell.border = Border(left=side, right=side, top=side, bottom=side)
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
sheet["B3"].number_format = "#,##0"
sheet["C3"].number_format = "0.0%"
for row in range(1, 5):
    sheet.cell(row=row, column=2).fill = PatternFill("solid", fgColor="DDEBF7")
    sheet.cell(row=row, column=2).number_format = "#,##0.00"
workbook.save("fixture.xlsx")
"""


def style_of(cell):
    return (cell.number_format, cell.font.b, cell.font.color.rgb if cell.font.color else None, cell.fill.fgColor.rgb, cell.border.left.style, cell.alignment.horizontal, cell.alignment.wrap_text)


class InsertedCellsTest(WorkbookFixture):
    def setUp(self):
        super().setUp()
        run_office_python(STYLED_WORKBOOK, self.directory)

    def insert(self, operation):
        envelope = self.apply([operation], name="fixture.xlsx")
        self.assertEqual(envelope["status"], "ok", envelope)
        return load_workbook(self.directory / "fixture.xlsx")["Sales"]

    def test_inserted_rows_copy_the_style_of_the_row_above(self):
        sheet = self.insert({"op": "insert_rows", "sheet": "Sales", "at": 4, "count": 2})
        for row in (4, 5):
            for column in "ABC":
                self.assertEqual(style_of(sheet[f"{column}{row}"]), style_of(sheet[f"{column}3"]), f"{column}{row}")
        self.assertEqual(sheet["C5"].number_format, "0.0%")

    def test_inserted_columns_copy_the_style_of_the_column_to_the_left(self):
        sheet = self.insert({"op": "insert_columns", "sheet": "Sales", "at": "C", "count": 2})
        for row in range(1, 5):
            for column in "CD":
                self.assertEqual(style_of(sheet[f"{column}{row}"]), style_of(sheet[f"B{row}"]), f"{column}{row}")
        self.assertEqual(sheet["D3"].number_format, "#,##0.00")
        self.assertEqual(sheet["E3"].number_format, "0.0%")

    def test_a_row_inserted_at_the_top_has_nothing_above_to_copy(self):
        sheet = self.insert({"op": "insert_rows", "sheet": "Sales", "at": 1})
        self.assertFalse(sheet["A1"].has_style)


def rule_of(cell):
    return (cell.border.left.style, cell.border.top.style, cell.border.bottom.style, cell.fill.fill_type, cell.alignment.wrap_text)


DEFAULT_RULE = (None, None, "thin", None, True)
OWN_HEADER_COLOR = "FF7A1F3D"


class DefaultTableStyleTest(WorkbookFixture):
    def setUp(self):
        super().setUp()
        self.create_workbook([
            {"title": "Sales", "rows": [["item", "amount"], ["A", 1000], ["B", 2000]]},
            {"title": "Calculated", "rows": [["item", "double"], ["A", "=2*5"], ["B", 7]]},
        ])

    def apply(self, operations):
        envelope = super().apply(operations)
        self.assertEqual(envelope["status"], "ok", envelope)
        return load_workbook(self.directory / "book.xlsx")

    def test_created_formula_cells_follow_the_same_rule_as_the_rest(self):
        sheet = load_workbook(self.directory / "book.xlsx")["Calculated"]
        self.assertEqual({rule_of(cell) for row in sheet.iter_rows() for cell in row}, {DEFAULT_RULE})

    def test_cells_written_beside_a_table_take_its_default_style(self):
        sheet = self.apply([
            {"op": "set_cell", "sheet": "Sales", "cell": "C1", "value": "share"},
            {"op": "set_cell", "sheet": "Sales", "cell": "C2", "value": "=B2/B4"},
            {"op": "set_range", "sheet": "Sales", "cell": "A4", "values": [["total", 3000, "=SUM(C2:C3)"]]},
        ])["Sales"]
        for address in ("C1", "C2", "A4", "B4", "C4"):
            self.assertEqual(rule_of(sheet[address]), DEFAULT_RULE, address)
        self.assertEqual((sheet["C1"].font.b, sheet["C1"].border.bottom.color.theme), (True, sheet["A1"].border.bottom.color.theme))
        self.assertEqual(sheet["B4"].number_format, "#,##0")

    def test_a_block_written_to_a_new_sheet_becomes_a_table(self):
        self.apply([{"op": "add_sheet", "name": "Summary"}, {"op": "set_range", "sheet": "Summary", "cell": "A1", "values": [["item", "value"], ["total", 3000]]}])
        sheet = load_workbook(self.directory / "book.xlsx")["Summary"]
        self.assertEqual({rule_of(cell) for row in sheet.iter_rows() for cell in row}, {DEFAULT_RULE})
        self.assertTrue(sheet["A1"].font.b)
        self.assertFalse(sheet["A2"].font.b)

    def test_a_new_table_takes_the_style_the_workbook_already_has(self):
        self.apply([{"op": "format_range", "sheet": "Sales", "range": "A1:B1", "fill": OWN_HEADER_COLOR[2:], "fontColor": "FFFFFF"}])
        sheet = self.apply([{"op": "add_sheet", "name": "Costs"}, {"op": "set_range", "sheet": "Costs", "cell": "A1", "values": [["item", "cost"], ["rent", 300], ["total", "=SUM(B2:B2)"]]}])["Costs"]
        self.assertEqual([sheet[cell].fill.fgColor.rgb for cell in ("A1", "B1")], [f"00{OWN_HEADER_COLOR[2:]}"] * 2)
        self.assertIsNone(sheet["A2"].fill.fill_type)
        self.assertEqual(sheet["B3"].number_format, "#,##0")

    def test_a_native_table_is_ruled_unless_the_workbook_has_a_table_style(self):
        sheet = self.apply([{"op": "add_table", "sheet": "Sales", "range": "A1:B3", "style": "TableStyleDark3"}, {"op": "add_table", "sheet": "Calculated", "range": "A1:B3"}])["Calculated"]
        self.assertEqual([table.tableStyleInfo.name for table in sheet.tables.values()], ["TableStyleDark3"])

    def test_cells_far_from_any_table_a_lone_cell_and_styled_cells_are_left_alone(self):
        workbook = self.apply([
            {"op": "format_range", "sheet": "Sales", "range": "B3", "fill": "FFFF00"},
            {"op": "set_cell", "sheet": "Sales", "cell": "B3", "value": 5},
            {"op": "set_cell", "sheet": "Sales", "cell": "H20", "value": "note"},
            {"op": "add_sheet", "name": "Notes"},
            {"op": "set_cell", "sheet": "Notes", "cell": "A1", "value": "memo"},
            {"op": "set_cell", "sheet": "Sales", "cell": "A2", "value": None},
        ])
        self.assertEqual(workbook["Sales"]["B3"].fill.fgColor.rgb, "00FFFF00")
        self.assertFalse(workbook["Sales"]["H20"].has_style)
        self.assertFalse(workbook["Notes"]["A1"].has_style)


class HeaderAlignmentTest(WorkbookFixture):
    def alignments(self):
        self.apply([
            {"op": "add_sheet", "name": "Totals"},
            {"op": "set_range", "sheet": "Totals", "cell": "A1", "values": [["Item", "Typed", "Summed", "Verdict"], ["A", 3, "=B2*2", '=IF(B2>2,"high","low")'], ["B", 4, "=B3*2", '=IF(B3>2,"high","low")']]},
        ])
        return [cell.alignment.horizontal for cell in load_workbook(self.directory / "book.xlsx")["Totals"][1]]

    def test_a_header_stands_over_its_column_whether_it_holds_values_or_formulas(self):
        self.create_workbook([{"title": "Notes", "rows": [["Nothing to follow here"]]}])
        self.assertEqual(self.alignments(), [None, "right", "right", None])

    def test_a_new_sheet_keeps_the_way_the_workbook_aligns_its_own_headers(self):
        run_office_python("""
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font
            workbook = Workbook()
            for row in (["Name", "Units"], ["A", 1], ["B", 2]):
                workbook.active.append(row)
            for cell in workbook.active[1]:
                cell.font, cell.alignment = Font(bold=True), Alignment(horizontal="center")
            workbook.save("book.xlsx")
        """, self.directory)
        self.assertEqual(self.alignments(), ["center"] * 4)


class ChartColorTest(WorkbookFixture):
    def charts(self, header_fill=None, **header_font):
        self.create_workbook([{"title": "Sales", "rows": [["month", "Seoul", "Busan"], ["Jan", 10, 5], ["Feb", 12, 6], ["Mar", 9, 7]]}])
        run_office_python(f"""
            from openpyxl import load_workbook
            from openpyxl.styles import Font, PatternFill
            workbook = load_workbook("book.xlsx")
            for cell in workbook["Sales"][1]:
                cell.font = Font(**{header_font!r})
                cell.fill = PatternFill("solid", fgColor={header_fill!r}) if {header_fill!r} else PatternFill()
            workbook.save("book.xlsx")
        """, self.directory)
        operations = [{"op": "add_chart", "sheet": "Sales", "type": kind, "range": "A1:C4", "anchor": anchor} for kind, anchor in (("bar", "F2"), ("line", "F20"), ("pie", "F40"))]
        self.assertEqual(self.apply(operations)["status"], "ok")
        return load_workbook(self.directory / "book.xlsx")["Sales"]._charts

    def fills(self, chart):
        return [series.graphicalProperties.solidFill for series in chart.series]

    def test_a_chart_of_an_unstyled_table_takes_the_accents_of_the_theme(self):
        bar, line, pie = self.charts()
        self.assertEqual([fill.schemeClr.val for fill in self.fills(bar)], ["accent1", "accent2"])
        self.assertEqual([series.graphicalProperties.line.solidFill.schemeClr.val for series in line.series], ["accent1", "accent2"])
        self.assertEqual([point.graphicalProperties.solidFill.schemeClr.val for point in pie.series[0].dPt], ["accent1", "accent2", "accent3"])

    def test_a_chart_takes_the_color_of_the_header_it_draws(self):
        for header in ({"header_fill": "2F5D50", "color": "FFFFFF"}, {"color": "2F5D50"}):
            with self.subTest(header):
                first, second = (fill.srgbClr for fill in self.fills(self.charts(**header)[0]))
                self.assertEqual(first, "2F5D50")
                self.assertNotEqual(second, first)

    def test_a_pale_header_lends_its_hue_at_a_strength_that_shows(self):
        first = self.fills(self.charts(header_fill="FCE4D6")[0])[0].srgbClr
        self.assertAlmostEqual(hex_oklch(first)[2], hex_oklch("FCE4D6")[2], delta=15)
        self.assertGreaterEqual(contrast_ratio(first, "FFFFFF"), 3)


if __name__ == "__main__":
    unittest.main()
