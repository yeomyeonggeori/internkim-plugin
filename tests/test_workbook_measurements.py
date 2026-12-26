import unittest

from openpyxl import load_workbook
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

    def test_the_points_of_a_figure_stand_out_where_a_verdict_on_it_is_marked(self):
        pieces = {**READINGS["tables"][0], "columns": [*READINGS["tables"][0]["columns"], {"name": "Verdict", "formula": 'if(Bore > Upper limit, "out", "in")'}]}
        view = {**READINGS["views"][0], "measures": ["Piece", "Bore", "Verdict"], "marks": [{"when": 'Verdict = "out"', "means": "problem"}]}
        self.create({**READINGS, "tables": [pieces, READINGS["tables"][1]], "views": [view]}, "verdict")
        chart, = load_workbook(self.directory / "verdict.xlsx")["Every piece"]._charts
        drawn = load_workbook(self.directory / "verdict.xlsx", data_only=True)["Every piece"][chart.series[-1].val.numRef.f.rpartition("!")[2].replace("$", "")]
        self.assertEqual([cell.value for row in drawn for cell in row if cell.value != "#N/A"], [bore for bore in BORES if bore > UPPER])

    def test_a_figure_of_the_whole_is_sent_to_a_table_of_one_row(self):
        pieces = {**READINGS["tables"][0], "columns": [*READINGS["tables"][0]["columns"], {"name": "Mean of all", "formula": "average(Bore)"}, {"name": "Upper line", "formula": "Mean of all + 0.01"}, {"name": "Off the mean", "formula": "Bore - average(Bore)"}]}
        issue, = self.create({**READINGS, "tables": [pieces, READINGS["tables"][1]]}, "whole")["issues"]
        self.assertIn("Mean of all, Upper line:", issue["message"])

    def test_figures_line_up_with_the_figures_of_the_table_below_them(self):
        slips = {"name": "Slips", "columns": [{"name": "Kind"}, {"name": "What happened"}, {"name": "Effect", "type": "amount", "unit": "GBP"}], "rows": [["Typing slip", REMARK, 48], ["Not entered", REMARK, -9]]}
        total = {"name": "Balance", "columns": [{"name": "In the book", "type": "amount", "unit": "GBP"}, {"name": "At the bank", "formula": "In the book + sum(Slips.Effect)"}], "rows": [[4210.5]]}
        views = [{"title": "Balance", "table": "Balance", "measures": ["In the book", "At the bank"]}, {"title": "Slips", "table": "Slips", "rows": ["Kind", "What happened"], "measures": ["Effect"], "totals": True}]
        self.create({"kind": "workbook", "language": "en", "title": "Account", "tables": [total, slips], "views": views}, "balance")
        sheet = load_workbook(self.directory / "balance.xlsx", data_only=True)["Balance"]
        self.assertEqual([sheet.cell(self.row_of(sheet, label), 3).value for label in ("At the bank", "Total")], [4249.5, 39])

    def test_a_ledger_that_fills_one_side_of_each_line_misses_nothing(self):
        lines = [["2027-05-03", "Milk", None, 3.2], ["2027-05-06", "Stamps", None, 9.6], ["2027-05-10", "From the bank", 50, None]]
        money = {"type": "amount", "unit": "GBP"}
        book = {"name": "Petty cash", "columns": [{"name": "Date", "type": "date"}, {"name": "What for"}, {"name": "In", **money}, {"name": "Out", **money}, {"name": "Left", "formula": "previous(Left, Float) + In - Out"}], "rows": lines}
        declaration = {"kind": "workbook", "language": "en", "title": "Petty cash", "assumptions": [{"name": "Float", "value": 80, **money}], "tables": [book], "views": [{"title": "Petty cash", "table": "Petty cash", "rows": ["Date", "What for"], "measures": ["In", "Out", "Left"], "totals": True}]}
        details = self.create(declaration, "ledger")["details"]
        self.assertEqual(details.get("blanks", []), [])
        self.assertEqual([row[-1] for row in details["views"][0]["rows"][1:-1]], ["£76.80", "£67.20", "£117.20"])
        self.assertEqual(details["views"][0]["rows"][-1][2:4], ["£50.00", "£12.80"])

    def test_a_column_nobody_has_filled_in_yet_is_one_blank_and_not_one_for_each_row(self):
        games = {"name": "Games", "columns": [{"name": "Game"}, {"name": "Goals", "type": "quantity"}, {"name": "Referee"}, {"name": "Remarks"}], "rows": [[f"Game {number}", None, None, "Cup" if number == 1 else None] for number in range(1, 31)]}
        teams = {"name": "Teams", "columns": [{"name": "Team"}, {"name": "Fee", "type": "amount", "unit": "GBP"}], "rows": [["Old Examples", 20], ["Sample Town", None]]}
        views = [{"title": name, "table": name, "rows": [row], "measures": [measure]} for name, row, measure in (("Games", "Game", "Goals"), ("Teams", "Team", "Fee"))]
        blanks = self.create({"kind": "workbook", "language": "en", "tables": [games, teams], "views": views}, "to-fill")["details"]["blanks"]
        self.assertEqual([blank["label"] for blank in blanks], ["Goals (Games)", "Referee (Games)", "Sample Town Fee"])

    def test_a_view_of_records_that_all_bear_one_date_lists_them(self):
        entries = {"name": "Entries", "columns": [{"name": "Date", "type": "date"}, {"name": "Entry"}, {"name": "Effect", "type": "amount", "unit": "GBP"}], "rows": [["2027-05-31", "Bank charge", -12.5], ["2027-05-31", "Refund", 48]]}
        shown = self.create({"kind": "workbook", "language": "en", "tables": [entries], "views": [{"title": "Entries", "table": "Entries", "measures": ["Effect"]}]}, "one-date")["details"]["views"][0]["rows"]
        self.assertEqual([row[1] for row in shown], ["Entry", "Bank charge", "Refund"])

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
