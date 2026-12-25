import copy
import unittest

from openpyxl import load_workbook

from doc_fixture import run_office, write_json
from test_workbook_reading import CompiledOnce
from core.office_result import OfficeFailure
from sheet.compile_workbook import compile_declaration


REPAIRS = {
    "kind": "workbook", "language": "en", "title": "Bicycle repairs",
    "assumptions": [{"name": "Opening cash", "value": 100, "type": "amount", "unit": "EUR"}],
    "tables": [
        {"name": "Jobs", "columns": [{"name": "Job"}, {"name": "Price", "type": "amount", "unit": "EUR"}], "rows": [["Brakes", 30], ["Wheel", 45], ["Chain", 20]]},
        {"name": "Repairs", "blankRows": 4, "rows": [["2027-05-03", "Brakes", 1, 5], ["2027-05-04", "Wheel", 2, 10]], "columns": [
            {"name": "Date"}, {"name": "Job"}, {"name": "Hours", "type": "quantity"}, {"name": "Parts", "type": "amount", "unit": "EUR"},
            {"name": "Income", "formula": "Jobs.Price * Hours"}, {"name": "Cash", "formula": "previous(Cash, Opening cash) + Income - Parts"},
        ]},
    ],
    "views": [{"title": "Income by job", "table": "Repairs", "rows": ["Job"], "measures": ["Hours", "Income"], "totals": True}],
}
SHOWN = {"Brakes": 1, "Wheel": 2, "Chain": 0, "Total": 3}


class RowsToFillTest(CompiledOnce):
    declaration = REPAIRS

    def filled(self, *writes):
        write_json(self.directory / "ops.json", [{"op": "set_range", "sheet": "Repairs", "cell": cell, "values": [values]} for cell, values in writes])
        result = run_office(["apply", "book.xlsx", "ops.json", "--output", "filled.xlsx"], self.directory)
        self.assertNotEqual(result["status"], "error", result)
        return load_workbook(self.directory / "filled.xlsx", data_only=True)

    def test_empty_rows_stand_ready_and_show_nothing(self):
        sheet, values = self.workbook["Repairs"], self.values["Repairs"]
        self.assertEqual([(sheet.cell(row, 5).data_type, values.cell(row, 5).value) for row in range(5, 9)], [("f", None)] * 4)
        self.assertEqual([sheet.cell(5, column).number_format for column in (1, 3, 4)], [sheet.cell(4, column).number_format for column in (1, 3, 4)])
        self.assertIn("0.00", sheet["D5"].number_format)
        self.assertEqual(self.result["details"]["blanks"], [])

    def test_a_row_the_person_fills_reaches_its_own_figures_and_the_summary(self):
        workbook = self.filled(("A5", ["2027-05-06", "Chain", 1.5]))
        self.assertEqual(workbook["Repairs"]["E5"].value, 30)
        summary = {row[0].value: row[1].value for row in workbook["Income by job"].iter_rows(max_col=2)}
        self.assertEqual({name: summary[name] for name in SHOWN}, SHOWN | {"Chain": 1.5, "Total": 4.5})

    def test_a_running_figure_goes_on_through_a_cell_left_empty(self):
        workbook = self.filled(("A5", ["2027-05-06", "Chain", 1]))
        self.assertEqual([workbook["Repairs"].cell(row, 6).value for row in (3, 4, 5, 6)], [125, 205, 225, None])

    def test_a_column_another_table_lists_offers_its_names(self):
        offered, = self.workbook["Repairs"].data_validations.dataValidation
        self.assertEqual((str(offered.sqref), offered.formula1, offered.errorStyle), ("B3:B8", "='Jobs'!$A$3:$A$5", "warning"))


class RefusedRowsToFillTest(unittest.TestCase):
    def refusal(self, change):
        declaration = copy.deepcopy(REPAIRS)
        change(declaration)
        with self.assertRaises(OfficeFailure) as raised:
            compile_declaration(declaration)
        return raised.exception.issues[0]

    def test_a_summary_by_names_nobody_can_know_yet_is_refused(self):
        issue = self.refusal(lambda declared: declared["views"][0].update(rows=["Date"]))
        self.assertEqual(issue.location, "declaration.views[0].rows")
        self.assertIn("sum(Repairs.", issue.suggestion)

    def test_a_running_figure_by_member_needs_the_member(self):
        self.assertIn("still to fill", self.refusal(lambda declared: declared["tables"][1]["columns"][5].update(formula="previous(Cash, Opening cash, Job) + Income")).message)


class LogTest(CompiledOnce):
    declaration = {
        "kind": "workbook", "language": "en", "title": "Workshop visits", "notes": ["One line for each visit."],
        "tables": [
            {"name": "By bench", "columns": [{"name": "Bench"}, {"name": "Hours", "formula": "sum(Visits.Hours)"}], "rows": [["Wood"], ["Metal"]]},
            {"name": "Visits", "blankRows": 3, "columns": [{"name": "Member"}, {"name": "Bench"}, {"name": "Hours", "type": "quantity"}], "rows": [["이샘플", "Wood", 2.5]]},
            {"name": "By member", "blankRows": 2, "columns": [{"name": "Member"}, {"name": "Hours", "formula": "sum(Visits.Hours)"}], "rows": [["이샘플"]]},
        ],
    }

    def test_a_log_opens_its_workbook_and_the_sums_follow(self):
        self.assertEqual(self.workbook.sheetnames, ["Visits", "By bench", "By member"])
        self.assertEqual((self.workbook["Visits"]["A1"].value, self.workbook["By member"]["A1"].value), ("Workshop visits", "By member"))
        self.assertEqual([self.workbook["Visits"].cell(row, 1).value for row in (2, 3, 4)], ["One line for each visit.", "Member", "이샘플"])
        self.assertEqual({str(offered.sqref): offered.formula1 for offered in self.workbook["Visits"].data_validations.dataValidation}, {"A4:A7": "='By member'!$A$3:$A$5", "B4:B7": "='By bench'!$A$3:$A$4"})

    def test_a_name_added_to_the_list_is_added_up(self):
        write_json(self.directory / "ops.json", [{"op": "set_range", "sheet": "Visits", "cell": "A5", "values": [["박예시", "Metal", 4]]}, {"op": "set_cell", "sheet": "By member", "cell": "A4", "value": "박예시"}])
        self.assertNotEqual(run_office(["apply", "book.xlsx", "ops.json", "--output", "filled.xlsx"], self.directory)["status"], "error")
        members = load_workbook(self.directory / "filled.xlsx", data_only=True)["By member"]
        self.assertEqual([members.cell(row, 2).value for row in (3, 4, 5)], [2.5, 4, None])


class FormToFillTest(CompiledOnce):
    declaration = {
        "kind": "workbook", "language": "en",
        "documents": [{
            "title": "Hours worked", "facts": [{"name": "Name", "value": None}, {"name": "Week", "value": None}],
            "items": {"name": "Work", "blankRows": 5, "columns": [{"name": "Day"}, {"name": "Hours", "type": "quantity"}, {"name": "Pay", "formula": "Hours * Hourly pay"}], "rows": []},
            "totals": [{"name": "Total pay", "formula": "sum(Work.Pay)"}],
        }],
        "assumptions": [{"name": "Hourly pay", "value": 14.5, "type": "amount", "unit": "EUR"}],
    }

    def test_a_form_has_a_line_for_every_row_to_come_and_a_total_that_waits(self):
        sheet = self.workbook["Hours worked"]
        lines = [row for row in range(1, sheet.max_row + 1) if sheet.cell(row, 3).data_type == "f"]
        self.assertEqual(len(lines), 6)
        self.assertTrue(all("COUNT" in sheet.cell(row, 3).value for row in lines[:5]))
        self.assertEqual({entry["label"] for entry in self.result["details"]["blanks"]}, {"Name", "Week"})


if __name__ == "__main__":
    unittest.main()
