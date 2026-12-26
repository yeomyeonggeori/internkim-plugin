import datetime
import json
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook

from doc_fixture import run_office, write_json
from render_fixture import can_render
from core.css_color import tinted
from core.number_format import displayed
from core.office_result import OfficeFailure
from look.plain import plain_look
from schemas.expression import parse_expression
from sheet.compile_workbook import compile_declaration
from sheet.declared.member_order import in_reading_order
from sheet.declared.particles import with_fitting_particle
from sheet.declared.periods import period_labels
from sheet.declared.plots import ChartSpot, PlacedChart, Plot, Point, Series
from sheet.declared.source_tables import source_table
from sheet.declared.styles import ground_tint
from sheet.declared.units import Unit, computed_decimals, given_decimals, number_format, projected_amount_format, projected_decimals, unit_label, written_number
from sheet.declared.view_formulas import excel_text


ORDERS = [
    ["Paper", "Mar", 93.8, "Two boxes"], ["Glue", "Mar", 756, None], ["Paper", "Jan", 120.25, "The supplier replaced one torn ream and delivered the rest a week later than it had promised in writing"],
    ["Glue", "Feb", 41.4, None], ["Chalk", "Jan", 12, None], ["Paper", "Feb", 60, None], ["Glue", "Jan", 9.99, None],
]
BUDGETS = [["Paper", 250], ["Glue", 900], ["Chalk", 10]]
SCHOOL = {
    "kind": "workbook", "language": "en", "title": "School supplies",
    "tables": [
        {"name": "Orders", "columns": [{"name": "Category"}, {"name": "Month"}, {"name": "Amount", "type": "amount", "unit": "USD"}, {"name": "Remark"}], "rows": ORDERS},
        {"name": "Budget", "columns": [{"name": "Category"}, {"name": "Budget", "type": "amount", "unit": "USD"}, {"name": "Spent", "type": "amount", "unit": "USD", "formula": "sum(Orders.Amount)"}, {"name": "Used", "type": "percent", "formula": "Spent / Budget"}], "rows": BUDGETS},
    ],
    "assumptions": [{"name": "Alert level", "value": "90%"}],
    "views": [
        {"title": "Spend by category and month", "rows": ["Category"], "columns": "Month", "measure": "Amount", "totals": True},
        {"title": "Against budget", "rows": ["Category"], "measures": ["Budget", "Spent", "Used"], "totals": True, "marks": [{"when": "Spent > Budget", "means": "problem"}, {"when": "Used > Alert level"}]},
    ],
    "charts": [{"view": "Spend by category and month", "type": "column"}],
}
PLAN = {
    "kind": "workbook", "language": "en",
    "assumptions": [{"name": "Opening cash", "value": "€5,000.50"}, {"name": "Monthly income", "value": 1200, "type": "amount", "unit": "EUR"}, {"name": "Growth", "value": "10%"}, {"name": "Rent", "value": 1500, "type": "amount", "unit": "EUR"}],
    "schedules": [{
        "title": "Cash plan", "firstPeriod": "2026-11", "periods": 6,
        "rows": [
            {"name": "Income", "formula": "previous(Income, Monthly income) * (1 + Growth)"},
            {"name": "Rent paid", "formula": "Rent", "total": True},
            {"name": "Closing cash", "formula": "previous(Closing cash, Opening cash) + Income - Rent paid"},
        ],
        "says": ["Cash is lowest in {whereLowest(Closing cash)}, at {lowest(Closing cash)}."],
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

    @staticmethod
    def row_of(sheet, label):
        return next(row for row in range(1, sheet.max_row + 1) if sheet.cell(row, 1).value == label)


class ReadingOrderTest(CompiledOnce):
    declaration = SCHOOL

    def test_a_reader_lands_on_the_views_then_finds_inputs_then_source_data(self):
        self.assertEqual(self.workbook.sheetnames, ["Spend by category and month", "Orders"])
        self.assertEqual(self.workbook.active.title, "Spend by category and month")
        self.assertEqual([sheet.cell(1, 1).value for sheet in self.workbook.worksheets], ["School supplies", "Orders"])

    def test_a_few_inputs_stand_above_the_figures_they_move(self):
        summary = self.workbook["Spend by category and month"]
        rows = [self.row_of(summary, label) for label in ("School supplies", "Alert level", "Spend by category and month", "Against budget")]
        self.assertEqual(rows, sorted(rows))
        self.assertEqual((summary.cell(rows[1], 2).style, summary.cell(rows[1], 2).value), ("Input", 0.9))

    def test_periods_run_in_time_order_and_categories_by_size_with_totals_on_both_edges(self):
        rows = self.shown("Spend by category and month")["rows"]
        self.assertEqual(rows[0], ["Category", "Jan", "Feb", "Mar", "Total"])
        self.assertEqual([row[0] for row in rows[1:]], ["Glue", "Paper", "Chalk", "Total"])
        self.assertEqual(rows[-1][-1], f"${sum(Decimal(str(order[2])) for order in ORDERS):,.2f}")
        self.assertEqual(rows[2], ["Paper", "$120.25", "$60.00", "$93.80", "$274.05"])

    def test_every_figure_of_a_view_is_a_live_formula(self):
        sheet = self.workbook["Spend by category and month"]
        first = self.row_of(sheet, "Glue")
        self.assertTrue(all(str(sheet.cell(row, column).value).startswith("=") for row in range(first, first + 4) for column in range(2, 6)))

    def test_one_column_has_one_format_and_no_cents_are_hidden(self):
        orders, summary = self.workbook["Orders"], self.workbook["Spend by category and month"]
        first = self.row_of(summary, "Glue")
        self.assertEqual({orders.cell(row, 3).number_format for row in range(3, 3 + len(ORDERS))}, {'#,##0.00;"−"#,##0.00'})
        self.assertEqual([{summary.cell(row, column).number_format for column in range(2, 6)} for row in range(first, first + 4)], [{'[$$-409]#,##0.00;"−"[$$-409]#,##0.00'}, {'#,##0.00;"−"#,##0.00'}, {'#,##0.00;"−"#,##0.00'}, {'[$$-409]#,##0.00;"−"[$$-409]#,##0.00'}])

    def test_a_cross_tab_is_charted_with_one_series_per_member(self):
        self.assertEqual(len(self.workbook["Spend by category and month"]._charts[0].series), 3)

    def test_a_budget_in_another_table_is_compared_and_the_breaking_cells_are_marked(self):
        view = self.shown("Against budget")
        self.assertEqual(view["marked"], [{"mark": "Spent > Budget", "means": "problem", "cells": ["Paper", "Chalk"]}, {"mark": "Used > Alert level", "means": "notice", "cells": ["Paper", "Chalk"]}])
        sheet = self.workbook["Spend by category and month"]
        rules = [rule for formatting in sheet.conditional_formatting for rule in formatting.rules]
        self.assertEqual([rule.type for rule in rules], ["expression", "expression"])
        self.assertIn(f"$B${self.row_of(sheet, 'Alert level')}", rules[1].formula[0])

    def test_numbers_and_their_headers_are_right_aligned(self):
        orders = self.workbook["Orders"]
        self.assertEqual([orders.cell(row, 3).alignment.horizontal for row in (2, 3)], ["right", "right"])
        self.assertEqual([orders.cell(row, 1).alignment.horizontal for row in (2, 3)], ["left", "left"])

    def test_every_sheet_prints_one_page_wide_with_its_header_repeated_and_its_text_wrapped(self):
        self.assertEqual({(sheet.sheet_properties.pageSetUpPr.fitToPage, sheet.page_setup.fitToWidth) for sheet in self.workbook.worksheets}, {(True, 1)})
        self.assertEqual(self.workbook["Orders"].print_title_rows, "$1:$2")
        self.assertTrue(self.workbook["Orders"]["D5"].alignment.wrap_text)
        self.assertGreater(self.workbook["Orders"].row_dimensions[5].height, 30)

    def test_the_checker_asks_for_nothing_more(self):
        self.assertEqual(run_office(["check", "book.xlsx"], self.directory)["issues"], [])

    @unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
    def test_the_preview_warns_only_of_the_cells_a_declared_problem_marks(self):
        rendered = run_office(["render", "book.xlsx", "--sheet", "Spend by category and month"], self.directory)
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
        sheet, values = self.workbook["Cash plan"], self.values["Cash plan"]
        header, income, paid, cash, opening = (self.row_of(sheet, label) for label in ("Item", "Income", "Rent paid", "Closing cash", "Opening cash"))
        self.assertEqual([sheet.cell(header, column).value for column in range(2, 8)], ["2026-11", "2026-12", "2027-01", "2027-02", "2027-03", "2027-04"])
        self.assertEqual(sheet.cell(cash, 2).value, f"=$B${opening}+B{income}-B{paid}")
        self.assertEqual(sheet.cell(cash, 3).value, f"=B{cash}+C{income}-C{paid}")
        for column, expected in enumerate(self.expected_cash(), start=2):
            self.assertAlmostEqual(values.cell(cash, column).value, float(expected), places=6)

    def test_the_lowest_period_is_named_and_a_flow_is_totalled(self):
        balances = self.expected_cash()
        lowest = ["2026-11", "2026-12", "2027-01", "2027-02", "2027-03", "2027-04"][balances.index(min(balances))]
        sentence, plan = f"Cash is lowest in {lowest}, at €{min(balances):,.2f}.", self.values["Cash plan"]
        self.assertEqual((self.shown("Cash plan")["says"], plan["A2"].value), ([sentence], sentence))
        self.assertEqual(plan.cell(self.row_of(plan, "Rent paid"), 8).value, 9000)
        self.assertIsNone(plan.cell(self.row_of(plan, "Closing cash"), 8).value)

    def test_the_record_beside_the_file_says_which_views_an_assumption_changes(self):
        recorded = json.loads(Path(self.directory, "book.xlsx.source.json").read_text(encoding="utf-8"))["assumptions"]
        self.assertEqual([entry["value"] for entry in recorded], ["€5,000.50", "€1,200", "10%", "€1,500"])
        self.assertEqual({tuple(entry["changesWhenEdited"]) for entry in recorded}, {("Cash plan",)})

    def test_a_row_has_one_format_and_an_input_looks_like_one(self):
        plan = self.workbook["Cash plan"]
        cash, inputs = self.row_of(plan, "Closing cash"), [plan.cell(self.row_of(plan, entry["name"]), 2) for entry in PLAN["assumptions"]]
        self.assertEqual({plan.cell(cash, column).number_format for column in range(2, 8)}, {'[$€-2]#,##0.00;"−"[$€-2]#,##0.00;"–"'})
        self.assertEqual([cell.number_format for cell in inputs], ['[$€-2]#,##0.00;"−"[$€-2]#,##0.00', '[$€-2]#,##0;"−"[$€-2]#,##0', '0%;"−"0%', '[$€-2]#,##0;"−"[$€-2]#,##0'])
        self.assertEqual({cell.style for cell in inputs}, {"Input"})

    def test_a_missing_assumption_leaves_what_needs_it_blank(self):
        assumptions = [{**entry, "value": None} if entry["name"] == "Opening cash" else entry for entry in PLAN["assumptions"]]
        result = self.create({**PLAN, "assumptions": assumptions}, "blank")
        self.assertEqual(result["details"]["blanks"], [{"field": "Cash plan!B4", "label": "Opening cash"}])
        rows = result["details"]["views"][0]["rows"]
        self.assertEqual(rows[3][1:], [""] * 7)
        self.assertEqual(rows[2][1], "€1,500")

    def test_rows_that_need_each_other_in_one_period_are_refused(self):
        schedule = {"title": "Loop", "firstPeriod": "Month 1", "periods": 2, "rows": [{"name": "Interest", "formula": "Debt * 5%"}, {"name": "Debt", "formula": "Interest + 100"}]}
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
        "schedules": [{"title": "Year plan", "firstPeriod": "2027-01", "periods": 4, "rows": [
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
        plan, inputs = self.workbook["Year plan"], self.workbook["Inputs"]
        self.assertEqual(plan["C5"].value, "=IF(C$2='Inputs'!$B$9,'Inputs'!$B$8,0)")
        self.assertEqual(plan["C4"].value, "='Inputs'!$B$5+IF(ISNUMBER(MATCH('Inputs'!$B$7,$B$2:C$2,0)),'Inputs'!$B$6,0)")
        self.assertEqual((inputs["B9"].value, inputs["B9"].number_format), ("2027-02", "@"))
        offered = {str(choice.sqref): choice.formula1 for choice in inputs.data_validations.dataValidation}
        self.assertEqual(offered, {"B7": "='Year plan'!$B$2:$E$2", "B9": "='Year plan'!$B$2:$E$2"})

    def test_moving_the_period_moves_the_amount(self):
        edited = load_workbook(self.directory / "book.xlsx")
        edited["Inputs"]["B9"], edited["Inputs"]["B7"] = "2027-04", "2027-02"
        edited.save(self.directory / "moved.xlsx")
        write_json(self.directory / "note.json", [{"op": "set_cell", "sheet": "Inputs", "cell": "E1", "value": "moved"}])
        result = run_office(["apply", "moved.xlsx", "note.json"], self.directory)
        self.assertNotEqual(result["status"], "error", result)
        moved = load_workbook(Path(self.directory, "moved.xlsx"), data_only=True)["Year plan"]
        self.assertEqual([moved.cell(5, column).value for column in range(2, 6)], [0, 0, 0, 900])
        self.assertEqual([moved.cell(4, column).value for column in range(2, 6)], [400, 550, 550, 550])

    def test_a_period_the_schedule_does_not_have_and_a_period_used_as_an_amount_are_refused(self):
        def refused(assumption, formula):
            schedule = {"title": "Plan", "firstPeriod": "2027-01", "periods": 4, "rows": [{"name": "Tax", "formula": formula}]}
            return self.create({"kind": "workbook", "language": "en", "assumptions": [assumption], "schedules": [schedule]}, "refused")["issues"][0]["message"]

        due = {"name": "Tax month", "type": "period", "value": "2028-04"}
        self.assertIn("run from 2027-01 to 2027-04", refused(due, "in(Tax month, 5)"))
        self.assertIn("Tax month", refused({**due, "value": "2027-04"}, "Tax month * 2"))
        self.assertIn("of type period", refused({"name": "Tax", "value": 5}, "in(Tax, 5)"))

    def test_a_period_nobody_gave_leaves_its_row_blank(self):
        assumptions = [{**entry, "value": None} if entry["name"] == "Purchase month" else entry for entry in self.declaration["assumptions"]]
        result = self.create({**self.declaration, "assumptions": assumptions}, "unknown")
        self.assertEqual(result["details"]["blanks"], [{"field": "Inputs!B9", "label": "Purchase month"}])
        self.assertEqual(result["details"]["views"][0]["rows"][3][1:5], [""] * 4)


class FirstPeriodTest(CompiledOnce):
    ROWS = [{"name": "Profit", "formula": "Monthly profit"}, {"name": "Position", "formula": "previous(Position, 0 - Outlay) + Profit"}]
    declaration = {
        "kind": "workbook", "language": "en",
        "assumptions": [{"name": "Outlay", "value": 500, "type": "amount", "unit": "USD"}, {"name": "Monthly profit", "value": 200, "type": "amount", "unit": "USD"}, {"name": "Target", "value": 450, "type": "amount", "unit": "USD"}],
        "schedules": [{"title": "Payback", "firstPeriod": "2027-01", "periods": 5, "rows": ROWS, "says": [
            "It pays back in {whereFirst(Position > 0)} and passes {Target} in {whereFirst(Position >= Target)}.", "It ends at {last(Position)}, {last(Position) - Target} over the target.",
            '{if(count(Position > Profit * 3) = 0, "Three times the profit is never passed.", "Three times the profit is passed in " & whereFirst(Position > Profit * 3) & ", at " & last(Position) & " in the end.")}',
        ]}],
    }

    def said(self, declaration, name):
        return self.create(declaration, name)["details"]["views"][0]["says"]

    def with_schedule(self, **changed):
        return {**self.declaration, "schedules": [{**self.declaration["schedules"][0], **changed}]}

    def test_the_first_period_that_holds_is_named_and_one_that_never_comes_is_said(self):
        self.assertEqual(self.shown("Payback")["says"], ["It pays back in 2027-03 and passes $450 in 2027-05.", "It ends at $500, $50 over the target.", "Three times the profit is never passed."])

    def compiled(self, sentence):
        compiler = compile_declaration(self.with_schedule(says=[sentence, "The target is {Target}."]))
        return compiler.views[0].sentences[0].shown, compiler.issues

    def test_a_sentence_with_nothing_to_name_says_so_and_brings_the_text_for_both_cases(self):
        shown, (issue,) = self.compiled("A thousand is passed in {whereFirst(Position > 1000)}, not before.")
        self.assertEqual((shown, issue.kind.code), ("Position > $1,000: none.", "HOLDS_NOTHING"))
        _, _, worded = issue.suggestion.partition(": ")
        self.assertEqual(self.compiled(worded), ("There is none.", []))
        self.assertEqual(self.compiled("Even is {whereFirst(Position > 0)}, triple {whereFirst(Position > Profit * 3)}.")[0], "Position > $0: 2027-03. Position > Profit*3: none.")

    def test_a_figure_of_the_view_is_read_by_either_name(self):
        self.assertEqual(self.compiled("It runs from {min(Position)} to {max(Position)}.")[0], self.compiled("It runs from {lowest(Position)} to {highest(Position)}.")[0])

    def test_every_row_that_ties_is_named(self):
        def said(count):
            visits = {"name": "Visits", "columns": [{"name": "Day"}, {"name": "Guests", "type": "quantity"}], "rows": [[f"Day {number:02}", 9 if number in (2, 5) else 4] for number in range(1, count + 1)]}
            views = [{"title": "Guests by day", "rows": ["Day"], "measures": ["Guests"], "says": ["{whereHighest(Guests)} had {highest(Guests)}."]}]
            compiled = self.create({"kind": "workbook", "language": "en", "tables": [visits], "views": views}, "ties")["details"]["views"][0]["says"]
            values = load_workbook(self.directory / "ties.xlsx", data_only=True).worksheets[0]
            self.assertEqual(compiled, [values["A2"].value])
            return compiled[0]

        self.assertEqual([said(6), said(40)], ["Day 02, Day 05 had 9.", "Day 02 and 1 more had 9."])

    def test_a_korean_particle_fits_the_word_the_slot_says(self):
        cases = {("도매", "으로 간다"): "로 간다", ("서울", "으로,"): "로,", ("부산", "로"): "으로", ("하우스 블렌드", "은 5일"): "는 5일", ("오픈마켓", "가 앞선다"): "이 앞선다", ("7월", "를"): "을", ("120", "이 남는다"): "이 남는다",
                 ("38%", "을 넘는다"): "를 넘는다", ("작", "고 싸다"): "고 싸다", ("도매", "이며 끝난다"): "이며 끝난다", ("Seoul", "은 멀다"): "은 멀다", ("도매", "이상이다"): "이상이다", ("도매", " 은행"): " 은행"}
        self.assertEqual({key: with_fitting_particle(key[1], key[0]) for key in cases}, cases)

    def test_a_figure_in_braces_inside_the_words_of_a_case_is_computed_too(self):
        nested = '{if(count(Position > 0) = 0, "Never above {Target}.", "Above zero {count(Position > 0)} times, up to {highest(Position)}.")}'
        self.assertEqual(self.compiled(nested)[0], "Above zero 3 times, up to $500.")
        for loose in ("It ends at {last(Position)}}.", "It ends at {last(Position), or so."):
            with self.assertRaisesRegex(OfficeFailure, "brace"):
                self.compiled(loose)

    def test_two_whole_sentences_and_an_ending_written_twice_read_as_one_text(self):
        cases = 'if(count(Position > 0) = 0, "It never pays back.", "It pays back in " & whereFirst(Position > 0) & ".")'
        self.assertEqual(self.compiled("{" + cases + "} It ends at {last(Position)}."), ("It pays back in 2027-03. It ends at $500.", []))
        self.assertEqual(self.compiled("{" + cases + "}.")[0], "It pays back in 2027-03.")
        self.assertEqual(self.compiled('In all, {if(last(Position) > 0, "it has paid back", "it has not paid back")} paid back.')[0], "In all, it has paid back.")

    def test_the_sentences_follow_the_inputs(self):
        edited = load_workbook(self.directory / "book.xlsx")
        sheet = edited["Payback"]
        sheet.cell(self.row_of(sheet, "Outlay"), 2).value = 700
        edited.save(self.directory / "larger.xlsx")
        write_json(self.directory / "note.json", [{"op": "set_cell", "sheet": "Payback", "cell": "J1", "value": "larger"}])
        self.assertNotEqual(run_office(["apply", "larger.xlsx", "note.json"], self.directory)["status"], "error")
        plan = load_workbook(self.directory / "larger.xlsx", data_only=True)["Payback"]
        self.assertEqual([plan["A2"].value, plan["A3"].value], ["Position > $0: 2027-04. Position >= Target: none.", "It ends at $300, −$150 over the target."])

    def test_a_figure_that_cannot_be_known_is_said_as_a_dash(self):
        assumptions = [{**entry, "value": None} if entry["name"] == "Outlay" else entry for entry in self.declaration["assumptions"]]
        self.assertEqual(self.said({**self.with_schedule(says=["It ends at {last(Position)}, against {Target}."]), "assumptions": assumptions}, "dash"), ["It ends at –, against $450."])

    def test_a_schedule_that_runs_down_the_sheet_names_it_too(self):
        self.assertEqual(self.said(self.with_schedule(periods=24), "long")[2], "Three times the profit is passed in 2027-06, at $4,300 in the end.")

    def test_a_row_that_starts_in_the_second_period_is_searched_from_there(self):
        rows = [*self.ROWS, {"name": "Change", "formula": "Position - previous(Position)"}]
        self.assertEqual(self.said(self.with_schedule(rows=rows, says=["It first grows in {whereFirst(Change > 0)}, towards {Target}."]), "changing"), ["It first grows in 2027-02, towards $450."])

    def test_a_sentence_that_types_a_figure_or_holds_none_is_refused(self):
        def refused(sentence):
            return self.create(self.with_schedule(says=[sentence]), "refused")["issues"][0]["message"]

        self.assertIn("'450' types a figure", refused("The target of 450 is passed in {whereFirst(Position > 0)}."))
        self.assertIn("types a figure", refused("$20 is left in {whereFirst(Position > 0)}."))
        self.assertIn("at least one figure", refused("The position improves."))
        self.assertIn("Positions", refused("It ends at {last(Positions)}."))


class SourceCellTest(CompiledOnce):
    declaration = {
        "kind": "workbook", "language": "en",
        "tables": [{"name": "Inputs", "columns": [{"name": "Code"}, {"name": "Input"}, {"name": "Value", "type": "amount", "unit": "USD"}], "rows": [["007", "Price", 49], ["008", "Fee", "4%"], ["009", "Rent", 3200.5]]}],
        "views": [{"title": "Inputs at a glance", "rows": ["Input"], "measures": ["Value"], "totals": True}],
    }

    def test_a_value_keeps_the_format_of_its_own_unit_and_unlike_units_are_never_totalled(self):
        self.assertEqual(self.shown("Inputs at a glance")["rows"], [["Input", "Code", "Value"], ["Price", "007", "$49.00"], ["Fee", "008", "4%"], ["Rent", "009", "$3,200.50"]])

    def test_a_code_keeps_its_leading_zeros(self):
        self.assertEqual(self.workbook.sheetnames, ["Inputs at a glance"])
        self.assertEqual([self.values["Inputs at a glance"].cell(row, 2).value for row in (3, 4, 5)], ["007", "008", "009"])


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

    def test_won_is_written_as_a_korean_reads_it_whatever_type_the_column_has(self):
        units = (Unit("amount", "KRW"), Unit("quantity", "KRW"), Unit("quantity", "KRW/kg"), Unit("quantity", "kg"))
        self.assertEqual([unit_label(unit, "ko") for unit in units], ["원", "원", "원/kg", "kg"])
        self.assertEqual([unit_label(unit, "en") for unit in units], ["KRW", "KRW", "KRW/kg", "kg"])
        self.assertEqual([computed_decimals(unit, [Decimal("4.13")]) for unit in units], [0, 0, 0, 2])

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
