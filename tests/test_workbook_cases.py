import copy
import json
from pathlib import Path
import unittest

from openpyxl import load_workbook

from test_workbook_reading import CompiledOnce
from core.office_result import OfficeFailure
from sheet.compile_workbook import compile_declaration
from sheet.declaration_claims import declaration_claims


FARES = {
    "kind": "workbook", "language": "en", "title": "Ferry fares",
    "scenarios": [{"name": "Today", "set": {"Fuel price": 1.2, "Routes.Berth fee": 40}}, {"name": "Next season"}],
    "assumptions": [{"name": "Fuel price", "value": 1.5, "type": "amount", "unit": "EUR", "note": "from the supplier's letter"}, {"name": "Target margin", "value": "35%", "type": "percent"}],
    "tables": [{
        "name": "Routes",
        "columns": [
            {"name": "Route"}, {"name": "Fuel", "type": "quantity", "unit": "l"}, {"name": "Berth fee", "type": "amount", "unit": "EUR"}, {"name": "Takings", "type": "amount", "unit": "EUR"},
            {"name": "Cost", "formula": "Fuel * Fuel price + Berth fee"}, {"name": "Margin rate", "formula": "(Takings - Cost) / Takings"}, {"name": "Extra cost", "formula": "Cost (Next season) - Cost (Today)"},
        ],
        "rows": [["Island", 100, 50, 300], ["Harbour", 200, 60, 400]],
    }],
    "views": [{
        "title": "Margin by route", "rows": ["Route"], "measures": ["Takings", "Cost", "Margin rate", "Extra cost"], "marks": [{"when": "Margin rate < Target margin", "means": "problem"}],
        "says": ["{whereLowest(Margin rate)} earns least next season, {lowest(Margin rate)}; today it earns {lowest(Margin rate (Today))}."],
    }],
}


class CaseTest(CompiledOnce):
    declaration = FARES

    def test_what_a_case_sets_reaches_every_figure_and_the_rest_is_written_once(self):
        names, heads, *rows = self.shown("Margin by route")["rows"]
        self.assertEqual([name for name in names if name], ["Berth fee", "Cost", "Margin rate"])
        self.assertEqual(heads, ["Route", "Fuel (l)", "Today", "Next season", "Takings", "Today", "Next season", "Today", "Next season", "Extra cost"])
        self.assertEqual([row[2:4] + row[5:] for row in rows], [["€40", "€50", "€160", "€200", "46.7%", "33.3%", "€40"], ["€40", "€60", "€280", "€360", "30.0%", "10.0%", "€80"]])

    def test_each_case_is_marked_and_a_sentence_speaks_of_the_last_unless_it_names_one(self):
        view = self.shown("Margin by route")
        self.assertEqual([mark["cells"] for mark in view["marked"]], [["Harbour"], ["Island", "Harbour"]])
        self.assertEqual(view["says"], ["Harbour earns least next season, 10.0%; today it earns 30.0%."])

    def test_the_inputs_of_each_case_are_cells_of_their_own(self):
        shown = {entry["name"]: entry["value"] for entry in self.result["details"]["assumptions"]} if "assumptions" in self.result["details"] else {}
        inputs = {row[0].value: row[1].value for row in self.workbook.worksheets[0].iter_rows(max_col=2) if row[1].style == "Input"} | shown
        self.assertLessEqual({"Fuel price (Today)": 1.2, "Fuel price (Next season)": 1.5}.items(), inputs.items())

    def test_a_case_is_checked_against_the_request(self):
        self.assertLessEqual({"Today", "Next season"}, {claim["text"] for claim in declaration_claims(FARES)})


class CaseByFormulaTest(CompiledOnce):
    declaration = FARES | {
        "scenarios": [{"name": "Today"}, {"name": "Next season", "set": {"Fuel price": "Fuel price * (1 + Fuel rise)"}}],
        "assumptions": [*FARES["assumptions"], {"name": "Fuel rise", "value": "20%", "type": "percent"}],
    }

    def test_a_value_a_case_works_out_is_a_formula_and_no_input(self):
        opening = self.workbook.worksheets[0]
        cells = {row[0].value: row[1] for row in opening.iter_rows(max_col=2)}
        today, rise, next_season = (cells[name] for name in ("Fuel price (Today)", "Fuel rise", "Fuel price (Next season)"))
        self.assertEqual((next_season.value, next_season.style, today.style, rise.style), (f"={today.coordinate.replace('B', '$B$')}*(1+{rise.coordinate.replace('B', '$B$')})", "Row", "Input", "Input"))
        recorded = {entry["name"]: entry for entry in json.loads(Path(self.directory, "book.xlsx.source.json").read_text(encoding="utf-8"))["assumptions"]}
        self.assertEqual((recorded["Fuel price (Next season)"]["value"], recorded["Fuel rise"]["changesWhenEdited"]), ("€1.80", ["Margin by route"]))

    def test_an_input_nothing_reads_is_a_plain_figure_and_comes_back_with_what_to_write(self):
        result = self.create(FARES | {"assumptions": [*FARES["assumptions"], {"name": "Crew", "value": 6}, {"name": "Rise since", "value": "25%", "type": "percent"}]}, "unread")
        crew, rise = result["issues"]
        self.assertEqual((crew["code"], crew["severity"]), ("HOLDS_NOTHING", "warning"))
        self.assertIn('write "set": {"Fuel price": "Fuel price * (1 + Rise since)"}', rise["suggestion"])
        styles = {row[0].value: row[1].style for row in load_workbook(self.directory / "unread.xlsx").worksheets[0].iter_rows(max_col=2)}
        self.assertEqual((styles["Crew"], styles["Target margin"]), ("Row", "Input"))


class ScheduleCaseTest(unittest.TestCase):
    def test_a_schedule_runs_through_one_case_and_then_the_next(self):
        rows = [{"name": "Sales", "formula": "Price * 10"}, {"name": "Rent", "formula": "Lease"}, {"name": "Cash", "formula": "previous(Cash, 0) + Sales - Rent"}]
        assumptions = [{"name": name, "value": value, "type": "amount", "unit": "EUR"} for name, value in (("Price", 9), ("Lease", 40))]
        declaration = {"kind": "workbook", "scenarios": [{"name": "Now"}, {"name": "Dearer", "set": {"Price": 10}}], "assumptions": assumptions, "schedules": [{"title": "Plan", "firstPeriod": "2027-01", "periods": 2, "rows": rows}], "charts": [{"view": "Plan", "type": "line", "series": ["Cash"]}]}
        compiler = compile_declaration(declaration)
        placed, = compiler.views
        self.assertEqual([placed.cells[(row, 1)] for row in placed.body_rows], ["Sales (Now)", "Rent", "Cash (Now)", "Sales (Dearer)", "Cash (Dearer)"])
        self.assertEqual([placed.values[(row, 3)] for row in placed.body_rows], [90, 40, 100, 100, 120])
        self.assertEqual([series.name for series in compiler.charts[0].plot.series], ["Cash (Now)", "Cash (Dearer)"])


class RefusedCaseTest(unittest.TestCase):
    def refusal(self, **changed):
        with self.assertRaises(OfficeFailure) as raised:
            compile_declaration(copy.deepcopy(FARES) | changed)
        return raised.exception.issues[0]

    def test_a_case_sets_inputs_only_and_has_a_name_of_its_own(self):
        self.assertIn("'Cost' is no input", self.refusal(scenarios=[{"name": "A", "set": {"Routes.Cost": 3}}, {"name": "B"}]).message.replace("Routes.Cost", "Cost"))
        self.assertEqual(self.refusal(scenarios=[{"name": "A"}]).location, "declaration.scenarios")
        self.assertEqual(self.refusal(scenarios=[{"name": "A"}, {"name": "A"}]).location, "declaration.scenarios")

    def test_a_fault_in_a_formula_is_told_where_the_declaration_has_it(self):
        tables = copy.deepcopy(FARES["tables"])
        tables[0]["columns"][5]["formula"] = "Takings / Crew"
        self.assertEqual(self.refusal(tables=tables).location, "declaration.tables[0].columns[5].formula")


if __name__ == "__main__":
    unittest.main()
