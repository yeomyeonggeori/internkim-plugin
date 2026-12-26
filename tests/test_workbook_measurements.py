import unittest

from openpyxl.utils import get_column_letter

from sheet_fixture import SCRIPTS_PATH  # noqa: F401
from test_workbook_reading import CompiledOnce
from sheet.cell_room import column_pixels, column_width
from sheet.column_fit import drawn_line_count


BORES = [12.004, 12.006, 11.998, 12.003, 12.001, 12.005, 12.019, 12.002, 11.999, 12.004, 12.003, 12.000]
UPPER, LOWER = 12.012, 11.99
ORDINARY_LINE_WIDTH = 28575
REMARK = "The gauge was warm from the oven next door, so this piece was measured again after an hour on the bench and gave the same reading"
READINGS = {
    "kind": "workbook", "language": "en", "title": "Bore diameters",
    "assumptions": [{"name": "Upper limit", "value": UPPER, "unit": "mm"}, {"name": "Lower limit", "value": LOWER, "unit": "mm"}],
    "tables": [
        {"name": "Bores", "columns": [{"name": "Piece"}, {"name": "Bore", "type": "quantity", "unit": "mm", "combine": "average"}, {"name": "Remark"}], "rows": [[index, bore, REMARK if bore > UPPER else None] for index, bore in enumerate(BORES, start=1)]},
        {"name": "Figures", "columns": [{"name": "Mean", "formula": "average(Bores.Bore)"}, {"name": "Spread", "formula": "max(Bores.Bore) - min(Bores.Bore)"}], "rows": [[]]},
    ],
    "views": [{"title": "Every piece", "table": "Bores", "measures": ["Piece", "Bore", "Remark"], "marks": [{"when": "Bore > Upper limit", "means": "problem"}]}],
    "charts": [{"view": "Every piece", "type": "line", "series": ["Bore", "Upper limit", "Lower limit"]}],
}


def places_shown(number_format):
    return len(number_format.split(";")[0].partition(".")[2].rstrip('"m '))


class MeasurementTest(CompiledOnce):
    declaration = READINGS

    def setUp(self):
        self.sheet = self.workbook["Every piece"]

    def shown_cell(self, label):
        for sheet in self.workbook.worksheets:
            for row in range(1, sheet.max_row + 1):
                if sheet.cell(row, 1).value == label:
                    return sheet.cell(row, 2)

    def test_a_computed_figure_shows_as_many_decimals_as_what_it_is_worked_out_from(self):
        self.assertEqual({places_shown(self.shown_cell(label).number_format) for label in ("Mean", "Spread", "Upper limit")}, {3})

    def test_the_axis_tells_its_steps_apart(self):
        chart, = self.sheet._charts
        self.assertGreaterEqual(places_shown(chart.y_axis.numFmt.formatCode), 2)

    def test_a_limit_is_a_thin_dashed_line_and_only_the_points_beyond_it_stand_out(self):
        chart, = self.sheet._charts
        bore, upper, lower, marked = chart.series
        self.assertEqual([series.graphicalProperties.line.dashStyle == "solid" for series in (bore, upper, lower)], [True, False, False])
        self.assertLess(upper.graphicalProperties.line.width, bore.graphicalProperties.line.width or ORDINARY_LINE_WIDTH)
        cells = [cell.value for row in self.values[self.sheet.title][marked.val.numRef.f.rpartition("!")[2].replace("$", "")] for cell in row]
        self.assertEqual([value for value in cells if value != "#N/A"], [bore for bore in BORES if bore > UPPER])

    def test_a_view_that_names_no_rows_lists_every_record(self):
        rows = self.shown("Every piece")["rows"]
        self.assertEqual((rows[0][0], len(rows) - 1), ("Piece", len(BORES)))

    def test_a_long_remark_is_wrapped_into_rows_tall_enough_to_read_it(self):
        cell = next(cell for row in self.sheet.iter_rows() for cell in row if cell.value == REMARK)
        lines = drawn_line_count(cell.font, REMARK, column_pixels(column_width(self.sheet, cell.column)))
        self.assertTrue(cell.alignment.wrap_text and lines > 1, get_column_letter(cell.column))
        self.assertGreaterEqual(self.sheet.row_dimensions[cell.row].height, lines * cell.font.size)


if __name__ == "__main__":
    unittest.main()
