import datetime
import json
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook

from doc_fixture import run_office, write_json
from render_fixture import can_render
from core.number_format import displayed
from look.plain import plain_look
from schemas.expression import parse_expression
from sheet.declared.member_order import in_reading_order
from sheet.declared.periods import period_labels
from sheet.declared.plots import ChartSpot, PlacedChart, Plot, Point, Series
from sheet.declared.source_tables import source_table
from sheet.declared.styles import ground_tint
from sheet.declared.units import Unit, given_decimals, number_format, projected_amount_format, projected_decimals, written_number
from sheet.declared.view_formulas import excel_text
from sheet.preview.colors import tinted


ORDERS = [
    ["Paper", "Mar", 93.8, "Two boxes"], ["Glue", "Mar", 756, None], ["Paper", "Jan", 120.25, "The supplier replaced one torn ream and delivered the rest a week later than it had promised in writing"],
    ["Glue", "Feb", 41.4, None], ["Chalk", "Jan", 12, None], ["Paper", "Feb", 60, None], ["Glue", "Jan", 9.99, None],
]
BUDGETS = [["Paper", 250], ["Glue", 900], ["Chalk", 10]]
SCHOOL = {
    "kind": "workbook", "language": "en", "title": "School supplies",
    "tables": [
        {"name": "Orders", "columns": [{"name": "Category"}, {"name": "Month"}, {"name": "Amount", "type": "amount", "unit": "USD"}, {"name": "Remark"}], "rows": ORDERS},
        {"name": "Budget", "columns": [{"name": "Category"}, {"name": "Budget", "type": "amount", "unit": "USD"}], "rows": BUDGETS},
    ],
    "assumptions": [{"name": "Alert level", "value": "90%"}],
    "views": [
        {"sheet": "Summary", "title": "Spend by category and month", "rows": ["Category"], "columns": "Month", "measure": "Amount", "totals": True},
        {"sheet": "Summary", "title": "Against budget", "rows": ["Category"], "measures": ["Budget", "Amount"], "totals": True, "add": [{"name": "Used", "expression": "Amount / Budget"}], "marks": [{"when": "Amount > Budget", "means": "problem"}, {"when": "Used > Alert level"}]},
    ],
    "charts": [{"view": "Spend by category and month", "type": "column"}],
}
PLAN = {
    "kind": "workbook", "language": "en",
    "assumptions": [{"name": "Opening cash", "value": "€5,000.50"}, {"name": "Monthly income", "value": 1200, "type": "amount", "unit": "EUR"}, {"name": "Growth", "value": "10%"}, {"name": "Rent", "value": 1500, "type": "amount", "unit": "EUR"}],
    "schedules": [{
        "sheet": "Plan", "title": "Cash plan", "firstPeriod": "2026-11", "periods": 6,
        "rows": [
            {"name": "Income", "formula": "previous(Income, Monthly income) * (1 + Growth)"},
            {"name": "Rent paid", "formula": "Rent", "total": True},
            {"name": "Closing cash", "formula": "previous(Closing cash, Opening cash) + Income - Rent paid"},
        ],
        "find": [{"row": "Closing cash", "find": "lowest"}],
        "marks": [{"when": "Closing cash < Opening cash", "means": "problem"}],
    }],
}


class CompiledOnce(unittest.TestCase):
    declaration = None

    @classmethod
    def setUpClass(cls):
        cls.temporary_directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary_directory.cleanup)
        cls.directory = Path(cls.temporary_directory.name)
        cls.result = cls.create(cls.declaration)
        cls.workbook = load_workbook(cls.directory / "book.xlsx")
        cls.values = load_workbook(cls.directory / "book.xlsx", data_only=True)

    @classmethod
    def create(cls, declaration, name="book"):
        write_json(cls.directory / f"{name}.workbook.json", declaration)
        return run_office(["create", f"{name}.xlsx", f"{name}.workbook.json"], cls.directory)

    def shown(self, title):
        return next(view for view in self.result["details"]["views"] if view["title"] == title)


class ReadingOrderTest(CompiledOnce):
    declaration = SCHOOL

    def test_a_reader_lands_on_the_views_then_finds_inputs_then_source_data(self):
        self.assertEqual(self.workbook.sheetnames, ["Summary", "Assumptions", "Orders", "Budget"])
        self.assertEqual(self.workbook.active.title, "Summary")
        self.assertEqual([sheet.cell(1, 1).value for sheet in self.workbook.worksheets], ["School supplies", "Assumptions", "Orders", "Budget"])

    def test_periods_run_in_time_order_and_categories_by_size_with_totals_on_both_edges(self):
        rows = self.shown("Spend by category and month")["rows"]
        self.assertEqual(rows[0], ["Category", "Jan", "Feb", "Mar", "Total"])
        self.assertEqual([row[0] for row in rows[1:]], ["Glue", "Paper", "Chalk", "Total"])
        self.assertEqual(rows[-1][-1], f"${sum(Decimal(str(order[2])) for order in ORDERS):,.2f}")
        self.assertEqual(rows[2], ["Paper", "$120.25", "$60.00", "$93.80", "$274.05"])

    def test_every_figure_of_a_view_is_a_live_formula(self):
        sheet = self.workbook["Summary"]
        self.assertTrue(all(str(sheet.cell(row, column).value).startswith("=") for row in range(6, 10) for column in range(2, 6)))

    def test_one_column_has_one_format_and_no_cents_are_hidden(self):
        orders, summary = self.workbook["Orders"], self.workbook["Summary"]
        self.assertEqual({orders.cell(row, 3).number_format for row in range(3, 3 + len(ORDERS))}, {'#,##0.00;"−"#,##0.00'})
        self.assertEqual([{summary.cell(row, column).number_format for column in range(2, 6)} for row in range(6, 10)], [{'[$$-409]#,##0.00;"−"[$$-409]#,##0.00'}, {'#,##0.00;"−"#,##0.00'}, {'#,##0.00;"−"#,##0.00'}, {'[$$-409]#,##0.00;"−"[$$-409]#,##0.00'}])
        self.assertEqual(self.workbook["Budget"]["B3"].number_format, '#,##0;"−"#,##0')

    def test_a_cross_tab_is_charted_with_one_series_per_member(self):
        self.assertEqual(len(self.workbook["Summary"]._charts[0].series), 3)

    def test_a_budget_in_another_table_is_compared_and_the_breaking_cells_are_marked(self):
        view = self.shown("Against budget")
        self.assertEqual(view["marked"], [{"mark": "Amount > Budget", "means": "problem", "cells": ["Paper", "Chalk"]}, {"mark": "Used > Alert level", "means": "notice", "cells": ["Paper", "Chalk"]}])
        rules = [rule for formatting in self.workbook["Summary"].conditional_formatting for rule in formatting.rules]
        self.assertEqual([rule.type for rule in rules], ["expression", "expression"])
        self.assertIn("'Assumptions'!$B$3", rules[1].formula[0])

    def test_numbers_and_their_headers_are_right_aligned(self):
        orders = self.workbook["Orders"]
        self.assertEqual([orders.cell(row, 3).alignment.horizontal for row in (2, 3)], ["right", "right"])
        self.assertEqual([orders.cell(row, 1).alignment.horizontal for row in (2, 3)], ["left", "left"])

    def test_every_sheet_prints_one_page_wide_with_its_header_repeated_and_its_text_wrapped(self):
        self.assertEqual({(sheet.sheet_properties.pageSetUpPr.fitToPage, sheet.page_setup.fitToWidth) for sheet in self.workbook.worksheets}, {(True, 1)})
        self.assertEqual({self.workbook[name].print_title_rows for name in ("Assumptions", "Orders", "Budget")}, {"$1:$2"})
        self.assertTrue(self.workbook["Orders"]["D5"].alignment.wrap_text)
        self.assertGreater(self.workbook["Orders"].row_dimensions[5].height, 30)

    def test_the_checker_asks_for_nothing_more(self):
        self.assertEqual(run_office(["check", "book.xlsx"], self.directory)["issues"], [])

    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_the_preview_warns_only_of_the_cells_a_declared_problem_marks(self):
        rendered = run_office(["render", "book.xlsx", "--sheet", "Summary"], self.directory)
        preview = Path(self.directory, rendered["details"]["preview"]).read_text(encoding="utf-8")
        self.assertEqual({drawing["shown"] for page in rendered["details"]["pageContents"] for drawing in page.get("drawings", [])}, {"whole"})
        colors = plain_look().print
        for text_color, fill_color in (("negative", "negative"), ("accent-text", "accent")):
            ground = tinted(colors[fill_color], ground_tint(colors[text_color], colors[fill_color]))
            self.assertEqual(preview.lower().count(f"background:#{ground}".lower()), 2, fill_color)


class ScheduleTest(CompiledOnce):
    declaration = PLAN

    def expected_cash(self):
        income, cash, balances = Decimal(1200), Decimal("5000.50"), []
        for _ in range(6):
            income *= Decimal("1.1")
            cash += income - 1500
            balances.append(cash)
        return balances

    def test_each_period_reads_the_one_before_it_and_the_assumptions(self):
        sheet, values = self.workbook["Plan"], self.values["Plan"]
        self.assertEqual([sheet.cell(8, column).value for column in range(2, 8)], ["2026-11", "2026-12", "2027-01", "2027-02", "2027-03", "2027-04"])
        self.assertEqual(sheet["B11"].value, "='Assumptions'!$B$3+B9-B10")
        self.assertEqual(sheet["C11"].value, "=B11+C9-C10")
        for column, expected in enumerate(self.expected_cash(), start=2):
            self.assertAlmostEqual(values.cell(11, column).value, float(expected), places=6)

    def test_the_lowest_period_is_named_and_a_flow_is_totalled(self):
        balances = self.expected_cash()
        lowest = ["2026-11", "2026-12", "2027-01", "2027-02", "2027-03", "2027-04"][balances.index(min(balances))]
        self.assertEqual(self.shown("Cash plan")["found"], [f"Lowest Closing cash: {lowest}, €{min(balances):,.2f}"])
        self.assertEqual([self.values["Plan"][cell].value for cell in ("A4", "A6")], ["Lowest Closing cash", lowest])
        self.assertAlmostEqual(self.values["Plan"]["A5"].value, float(min(balances)))
        self.assertEqual(self.values["Plan"]["H10"].value, 9000)
        self.assertIsNone(self.values["Plan"]["H11"].value)

    def test_the_record_beside_the_file_says_which_views_an_assumption_changes(self):
        recorded = json.loads(Path(self.directory, "book.xlsx.source.json").read_text(encoding="utf-8"))["assumptions"]
        self.assertEqual([entry["value"] for entry in recorded], ["€5,000.50", "€1,200", "10%", "€1,500"])
        self.assertEqual({tuple(entry["changesWhenEdited"]) for entry in recorded}, {("Cash plan",)})

    def test_a_row_has_one_format_and_an_input_looks_like_one(self):
        plan, inputs = self.workbook["Plan"], self.workbook["Assumptions"]
        self.assertEqual({plan.cell(11, column).number_format for column in range(2, 8)}, {'[$€-2]#,##0.00;"−"[$€-2]#,##0.00;"–"'})
        self.assertEqual([inputs.cell(row, 2).number_format for row in range(3, 7)], ['[$€-2]#,##0.00;"−"[$€-2]#,##0.00', '[$€-2]#,##0;"−"[$€-2]#,##0', '0%;"−"0%', '[$€-2]#,##0;"−"[$€-2]#,##0'])
        self.assertEqual({inputs.cell(row, 2).style for row in range(3, 7)}, {"Input"})

    def test_a_missing_assumption_leaves_what_needs_it_blank(self):
        assumptions = [{**entry, "value": None} if entry["name"] == "Opening cash" else entry for entry in PLAN["assumptions"]]
        result = self.create({**PLAN, "assumptions": assumptions}, "blank")
        self.assertEqual(result["details"]["blanks"], [{"field": "Assumptions!B3", "label": "Opening cash"}])
        rows = result["details"]["views"][0]["rows"]
        self.assertEqual(rows[3][1:], [""] * 7)
        self.assertEqual(rows[2][1], "€1,500")

    def test_rows_that_need_each_other_in_one_period_are_refused(self):
        schedule = {"sheet": "Plan", "title": "Loop", "firstPeriod": "Month 1", "periods": 2, "rows": [{"name": "Interest", "formula": "Debt * 5%"}, {"name": "Debt", "formula": "Interest + 100"}]}
        issue = self.create({"kind": "workbook", "schedules": [schedule]}, "loop")["issues"][0]
        self.assertEqual(issue["code"], "DECLARATION_INVALID")
        self.assertIn("Interest → Debt → Interest", issue["message"])


class PeriodInputTest(CompiledOnce):
    declaration = {
        "kind": "workbook", "language": "en",
        "assumptions": [
            {"name": "Opening sales", "value": 1000, "type": "amount", "unit": "USD"}, {"name": "Growth", "value": "10%"},
            {"name": "Base wages", "value": 400, "type": "amount", "unit": "USD"}, {"name": "New hire", "value": 150, "type": "amount", "unit": "USD"}, {"name": "Hiring month", "type": "period", "value": "2027-03"},
            {"name": "Van", "value": 900, "type": "amount", "unit": "USD"}, {"name": "Purchase month", "type": "period", "value": "2027-02"},
        ],
        "schedules": [{"sheet": "Plan", "title": "Year plan", "firstPeriod": "2027-01", "periods": 4, "rows": [
            {"name": "Sales", "formula": "first(Opening sales, previous(Sales) * (1 + Growth))"},
            {"name": "Wages", "formula": "Base wages + from(Hiring month, New hire)", "total": True},
            {"name": "Equipment", "formula": "in(Purchase month, Van)", "total": True},
            {"name": "Left over", "formula": "Sales - Wages - Equipment"},
        ]}],
    }

    def row(self, name):
        return next(row[1:] for row in self.shown("Year plan")["rows"] if row[0].startswith(name))

    def test_a_one_off_falls_in_its_period_and_a_change_holds_from_its_period_on(self):
        self.assertEqual(self.row("Sales")[:4], ["$1,000", "$1,100", "$1,210", "$1,331"])
        self.assertEqual(self.row("Wages"), ["$400", "$400", "$550", "$550", "$1,900"])
        self.assertEqual(self.row("Equipment"), ["–", "$900", "–", "–", "$900"])
        self.assertEqual(self.row("Left over")[:4], ["$600", "−$200", "$660", "$781"])

    def test_the_period_is_an_input_the_formulas_read_and_offers_the_periods_of_the_schedule(self):
        plan, inputs = self.workbook["Plan"], self.workbook["Assumptions"]
        self.assertEqual(plan["C6"].value, "=IF(C$3='Assumptions'!$B$9,'Assumptions'!$B$8,0)")
        self.assertEqual(plan["C5"].value, "='Assumptions'!$B$5+IF(ISNUMBER(MATCH('Assumptions'!$B$7,$B$3:C$3,0)),'Assumptions'!$B$6,0)")
        self.assertEqual((inputs["B9"].value, inputs["B9"].number_format), ("2027-02", "@"))
        offered = {str(choice.sqref): choice.formula1 for choice in inputs.data_validations.dataValidation}
        self.assertEqual(offered, {"B7": "='Plan'!$B$3:$E$3", "B9": "='Plan'!$B$3:$E$3"})

    def test_moving_the_period_moves_the_amount(self):
        edited = load_workbook(self.directory / "book.xlsx")
        edited["Assumptions"]["B9"], edited["Assumptions"]["B7"] = "2027-04", "2027-02"
        edited.save(self.directory / "moved.xlsx")
        write_json(self.directory / "note.json", [{"op": "set_cell", "sheet": "Assumptions", "cell": "E1", "value": "moved"}])
        result = run_office(["apply", "moved.xlsx", "note.json"], self.directory)
        self.assertNotEqual(result["status"], "error", result)
        moved = load_workbook(Path(self.directory, "moved.xlsx"), data_only=True)["Plan"]
        self.assertEqual([moved.cell(6, column).value for column in range(2, 6)], [0, 0, 0, 900])
        self.assertEqual([moved.cell(5, column).value for column in range(2, 6)], [400, 550, 550, 550])

    def test_a_period_the_schedule_does_not_have_and_a_period_used_as_an_amount_are_refused(self):
        def refused(assumption, formula):
            schedule = {"sheet": "Plan", "title": "Plan", "firstPeriod": "2027-01", "periods": 4, "rows": [{"name": "Tax", "formula": formula}]}
            return self.create({"kind": "workbook", "language": "en", "assumptions": [assumption], "schedules": [schedule]}, "refused")["issues"][0]["message"]

        due = {"name": "Tax month", "type": "period", "value": "2028-04"}
        self.assertIn("run from 2027-01 to 2027-04", refused(due, "in(Tax month, 5)"))
        self.assertIn("Tax month", refused({**due, "value": "2027-04"}, "Tax month * 2"))
        self.assertIn("of type period", refused({"name": "Tax", "value": 5}, "in(Tax, 5)"))

    def test_a_period_nobody_gave_leaves_its_row_blank(self):
        assumptions = [{**entry, "value": None} if entry["name"] == "Purchase month" else entry for entry in self.declaration["assumptions"]]
        result = self.create({**self.declaration, "assumptions": assumptions}, "unknown")
        self.assertEqual(result["details"]["blanks"], [{"field": "Assumptions!B9", "label": "Purchase month"}])
        self.assertEqual(result["details"]["views"][0]["rows"][3][1:5], [""] * 4)


class FirstPeriodTest(CompiledOnce):
    declaration = {
        "kind": "workbook", "language": "en",
        "assumptions": [{"name": "Outlay", "value": 500, "type": "amount", "unit": "USD"}, {"name": "Monthly profit", "value": 200, "type": "amount", "unit": "USD"}, {"name": "Target", "value": 450, "type": "amount", "unit": "USD"}],
        "schedules": [{"sheet": "Plan", "title": "Payback", "firstPeriod": "2027-01", "periods": 5, "rows": [
            {"name": "Profit", "formula": "Monthly profit"},
            {"name": "Position", "formula": "previous(Position, 0 - Outlay) + Profit"},
        ], "find": [{"find": "first", "when": "Position > 0"}, {"find": "first", "when": "Position >= Target"}, {"find": "first", "when": "Position > Profit * 3"}, {"find": "lowest", "row": "Position"}]}],
    }

    def found(self, declaration, name):
        return self.create(declaration, name)["details"]["views"][0].get("found", [])

    def with_assumption(self, name, value):
        return {**self.declaration, "assumptions": [{**entry, "value": value} if entry["name"] == name else entry for entry in self.declaration["assumptions"]]}

    def test_the_first_period_that_holds_is_named_with_its_value_and_one_that_never_comes_is_said(self):
        self.assertEqual(self.shown("Payback")["found"], ["First period with Position > 0: 2027-03, $100", "First period with Position ≥ Target: 2027-05, $500", "First period with Position > Profit * 3: Not in these periods, ", "Lowest Position: 2027-01, −$300"])

    def test_the_named_period_follows_the_assumptions(self):
        edited = load_workbook(self.directory / "book.xlsx")
        edited["Assumptions"]["B3"] = 700
        edited.save(self.directory / "larger.xlsx")
        write_json(self.directory / "note.json", [{"op": "set_cell", "sheet": "Assumptions", "cell": "E1", "value": "larger"}])
        result = run_office(["apply", "larger.xlsx", "note.json"], self.directory)
        self.assertNotEqual(result["status"], "error", result)
        plan = load_workbook(self.directory / "larger.xlsx", data_only=True)["Plan"]
        self.assertEqual([[plan.cell(row, 1).value for row in rows] for rows in ((5, 6), (9, 10))], [["2027-04", 100], ["Not in these periods", None]])

    def test_nothing_is_said_about_a_period_that_cannot_be_known(self):
        self.assertEqual(self.found(self.with_assumption("Outlay", None), "unknown"), [])
        self.assertEqual(self.found(self.with_assumption("Target", None), "no-target")[1:], ["First period with Position > Profit * 3: Not in these periods, ", "Lowest Position: 2027-01, −$300"])

    def test_a_schedule_that_runs_down_the_sheet_names_it_too(self):
        long = {**self.declaration, "schedules": [{**self.declaration["schedules"][0], "periods": 24}]}
        self.assertEqual(self.found(long, "long")[2], "First period with Position > Profit * 3: 2027-06, $700")

    def test_a_row_that_starts_in_the_second_period_is_searched_from_there(self):
        rows = [*self.declaration["schedules"][0]["rows"], {"name": "Change", "formula": "Position - previous(Position)"}]
        changing = {**self.declaration, "schedules": [{**self.declaration["schedules"][0], "rows": rows, "find": [{"find": "first", "when": "Change > 0"}]}]}
        self.assertEqual(self.found(changing, "changing"), ["First period with Change > 0: 2027-02, $200"])

    def test_a_finding_that_mixes_or_misses_its_fields_is_refused(self):
        def refused(finding):
            return self.create({**self.declaration, "schedules": [{**self.declaration["schedules"][0], "find": [finding]}]}, "refused")["issues"][0]["message"]

        self.assertIn("first takes when", refused({"find": "first", "row": "Position"}))
        self.assertIn("lowest takes row", refused({"find": "lowest", "when": "Position > 0"}))
        self.assertIn("without min()", refused({"find": "first", "when": "min(Position, 0) < 0"}))
        self.assertIn("not a row", refused({"find": "first", "when": "Target > 0"}))


class SourceCellTest(CompiledOnce):
    declaration = {
        "kind": "workbook", "language": "en",
        "tables": [{"name": "Inputs", "columns": [{"name": "Code"}, {"name": "Input"}, {"name": "Value", "type": "amount", "unit": "USD"}], "rows": [["007", "Price", 49], ["008", "Fee", "4%"], ["009", "Rent", 3200.5]]}],
        "views": [{"sheet": "Overview", "title": "Inputs at a glance", "rows": ["Input"], "measures": ["Value"], "totals": True}],
    }

    def test_a_value_keeps_the_format_of_its_own_unit_and_unlike_units_are_never_totalled(self):
        self.assertEqual(self.shown("Inputs at a glance")["rows"], [["Input", "Value"], ["Price", "$49.00"], ["Fee", "4%"], ["Rent", "$3,200.50"]])

    def test_a_code_keeps_its_leading_zeros(self):
        self.assertEqual([self.values["Inputs"].cell(row, 1).value for row in (3, 4, 5)], ["007", "008", "009"])


class RuleTest(unittest.TestCase):
    def test_decimals_come_from_the_currency_and_the_values(self):
        cases = (("KRW", ["1500", "20"], "#,##0"), ("USD", ["756", "93.8"], "[$$-409]#,##0.00"), ("USD", ["756"], "[$$-409]#,##0"), ("JPY", ["1200.5"], "[$¥-411]#,##0.0"), ("KWD", ["1.5"], "#,##0.000"))
        for currency, values, expected in cases:
            with self.subTest(currency=currency, values=values):
                unit = Unit("amount", currency)
                self.assertEqual(number_format(unit, given_decimals(unit, [Decimal(value) for value in values])).code, f'{expected};"−"{expected}')

    def test_projected_amounts_show_smaller_digits_only_when_rounding_would_be_noticed(self):
        dollars = Unit("amount", "USD")
        for values, given, expected in ((["48500", "5803.2", "0"], 0, 0), (["2.08", "48500"], 0, 2), (["48500", "5803.2"], 2, 2)):
            with self.subTest(values=values, given=given):
                self.assertEqual(projected_decimals(dollars, [Decimal(value) for value in values], given), expected)
        self.assertEqual([displayed(value, projected_amount_format(dollars, 0).code).text for value in (0, 5803.2, -24135.17)], ["–", "$5,803", "−$24,135"])

    def test_amounts_of_one_currency_in_one_table_show_the_same_decimals(self):
        entry = {"name": "Bills", "columns": [{"name": "Net", "type": "amount", "unit": "USD"}, {"name": "Tax", "type": "amount", "unit": "USD"}, {"name": "Items", "type": "quantity"}], "rows": [[938, 93.8, 3]]}
        table = source_table(entry, "tables[0]", "en")
        self.assertEqual([table.decimals(column, column.unit) for column in table.columns], [2, 2, 0])

    def test_a_written_number_brings_its_unit(self):
        self.assertEqual(written_number("4%"), (Decimal("0.04"), Unit("percent")))
        self.assertEqual(written_number("1,500원"), (Decimal(1500), Unit("amount", "KRW")))
        self.assertEqual(written_number("12 months"), (Decimal(12), Unit("quantity", "months")))

    def test_an_axis_of_few_whole_counts_steps_by_one(self):
        def steps_by_one(kind, *values):
            series = [Series(str(index), "B1", [Point("B2", Decimal(value))]) for index, value in enumerate(values)]
            return PlacedChart(ChartSpot("Summary", 1, 1, 3, 0, 1), kind, "Visits", Plot(["A2"], series, False), 7.5).counts_by_ones

        self.assertTrue(steps_by_one("stacked", "1", "2"))
        self.assertTrue(steps_by_one("column", "3", "4"))
        self.assertFalse(steps_by_one("stacked", "3", "4"))
        self.assertFalse(steps_by_one("column", "1.5", "2"))

    def test_a_number_written_in_words_is_never_cut_to_its_first_digits(self):
        for text in ("1억 2천만원", "3-5", "10:30", "2026-01-05"):
            with self.subTest(text=text):
                self.assertIsNone(written_number(text))

    def test_members_that_count_or_name_the_calendar_run_in_order_and_others_by_size(self):
        sizes = {"North": 1, "South": 3, "East": 2}
        self.assertEqual(in_reading_order(["North", "South", "East"], sizes.get), ["South", "East", "North"])
        for members in (["Mon", "Tue", "Sun"], ["1월", "2월", "12월"], ["Week 2", "Week 10"], ["2025 Q4", "2026 Q1"], ["0-9", "10-19", "65+"], [datetime.date(2026, 1, 9), datetime.date(2026, 1, 10)]):
            with self.subTest(members=members):
                self.assertEqual(in_reading_order(members[::-1], lambda member: 0), members)

    def test_periods_are_counted_on_from_the_first_as_it_is_written(self):
        cases = ((("2026 Q4", 2), ["2026 Q4", "2027 Q1"]), (("2026년 12월", 2), ["2026년 12월", "2027년 1월"]), (("Dec 2026", 2), ["Dec 2026", "Jan 2027"]), ((2026, 2), [2026, 2027]), (("Month 9", 2), ["Month 9", "Month 10"]))
        for (first, count), expected in cases:
            with self.subTest(first=first):
                self.assertEqual(period_labels(first, count, "firstPeriod"), expected)

    def test_a_formula_keeps_the_parentheses_its_meaning_needs(self):
        for text in ("(A-B)/C", "A-(B-C)", "A*(1+B)", "-(A+B)", "A/(B*C)"):
            with self.subTest(text=text):
                self.assertEqual(excel_text(parse_expression(text, "formula", ("A", "B", "C")), lambda call: None, lambda name: name), text)


if __name__ == "__main__":
    unittest.main()
