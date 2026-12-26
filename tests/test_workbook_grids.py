import datetime
from itertools import combinations, groupby
from pathlib import Path
from types import SimpleNamespace
import unittest

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from test_workbook_reading import CompiledOnce
from core.css_color import tinted
from look.theme_part import slot_of
from sheet.declared.styles import LEAST_DISTANCE_OF_CODE_FILLS, code_fills, oklab_distance
from sheet.preview.formula_rules import cells_matching_formula_rules


DAYS = [datetime.date(2027, 3, 1) + datetime.timedelta(days=offset) for offset in range(28)]
DUTIES = {"Alex Sample": "DSXDSXD", "Robin Example": "XSDSDXD", "Sam Specimen": "SDDDXXS"}
ON_DUTY = ("D", "S")
CELLS = {name: [codes[day % len(codes)] for day in range(len(DAYS))] for name, codes in DUTIES.items()}
ROTA = {
    "kind": "workbook", "language": "en", "title": "Desk rota",
    "tables": [{
        "name": "Rota",
        "columns": [
            {"name": "Name"},
            {"name": "Duty", "across": {"Day": ["2027-03-01", "...", "2027-03-28"]}, "codes": {"D": "desk", "S": "stacks", "X": "day off"}},
            {"name": "Duties", "formula": 'count(Duty, "D", "S")'},
            {"name": "Most in a week", "formula": 'mostPerWeek(Duty, "D", "S")'},
            {"name": "Longest run", "formula": 'longest(Duty, "D", "S")'},
            {"name": "Desk after stacks", "formula": 'follows(Duty, "S", "D")'},
        ],
        "rows": [[name, *codes] for name, codes in CELLS.items()],
        "beneath": [{"name": "On the desk", "formula": 'count(Duty, "D")'}, {"name": "Needed", "formula": "if(WEEKDAY(Day, 2) > 5, 1, 2)"}],
    }],
    "views": [{"title": "Rota", "table": "Rota", "rows": ["Name"], "marks": [{"when": "On the desk < Needed", "means": "problem"}], "says": ["The desk is short on {count(On the desk < Needed)} of {count(On the desk >= 0)} days."]}],
}


def longest_run(codes):
    return max((len(list(run)) for is_on, run in groupby(codes, key=lambda code: code in ON_DUTY) if is_on), default=0)


def cells_of(sheet, row, first, count):
    return [sheet.cell(row, column).value for column in range(first, first + count)]


class RotaTest(CompiledOnce):
    declaration = ROTA

    def setUp(self):
        self.sheet, self.shown_values = self.workbook["Rota"], self.values["Rota"]
        self.header = self.row_of(self.sheet, "Name")

    def test_every_day_counted_on_has_a_column_under_its_weekday(self):
        self.assertEqual([day.date() for day in cells_of(self.shown_values, self.header, 2, len(DAYS))], DAYS)
        self.assertEqual(cells_of(self.shown_values, self.header - 1, 2, 7), ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"])

    def test_the_figures_beside_each_name_are_formulas_over_its_cells(self):
        for name, codes in CELLS.items():
            row, first = self.row_of(self.sheet, name), 2 + len(DAYS)
            weeks = [sum(code in ON_DUTY for code in codes[start:start + 7]) for start in range(0, len(DAYS), 7)]
            expected = [sum(code in ON_DUTY for code in codes), max(weeks), longest_run(codes), sum(pair == ("S", "D") for pair in zip(codes, codes[1:]))]
            self.assertEqual(cells_of(self.shown_values, row, first, 4), expected)
            self.assertTrue(all(self.sheet.cell(row, first + index).data_type == "f" for index in range(4)))

    def test_the_lines_beneath_work_out_every_day_and_a_mark_compares_them(self):
        on_the_desk = [sum(codes[day] == "D" for codes in CELLS.values()) for day in range(len(DAYS))]
        needed = [1 if day.weekday() > 4 else 2 for day in DAYS]
        self.assertEqual(cells_of(self.shown_values, self.row_of(self.sheet, "On the desk"), 2, len(DAYS)), on_the_desk)
        self.assertEqual(cells_of(self.shown_values, self.row_of(self.sheet, "Needed"), 2, len(DAYS)), needed)
        short = [f"On the desk {day}" for day, there, wanted in zip(DAYS, on_the_desk, needed) if there < wanted]
        view = self.shown("Rota")
        self.assertEqual(view["marked"][0]["cells"], short)
        self.assertEqual(view["says"], [f"The desk is short on {len(short)} of {len(DAYS)} days."])

    def test_a_person_picks_a_code_and_reads_what_each_means_above_the_grid(self):
        offered, = self.sheet.data_validations.dataValidation
        self.assertEqual((offered.formula1, str(offered.sqref)), ('"D,S,X"', f"B{self.header + 1}:{get_column_letter(1 + len(DAYS))}{self.header + len(CELLS)}"))
        self.assertLess(self.row_of(self.sheet, "D: desk · S: stacks · X: day off"), self.header)

    def test_the_colors_follow_the_code_and_the_weekend(self):
        colored = cells_matching_formula_rules(self.workbook, Path(self.directory, "book.xlsx"))
        by_formula = {rule.formula[0]: colored.get(id(rule), set()) for formatting in self.sheet.conditional_formatting for rule in formatting.rules if rule.formula}
        desk = {(self.row_of(self.sheet, name), 2 + day) for name, codes in CELLS.items() for day, code in enumerate(codes) if code == "D"}
        weekend = {2 + day for day, date in enumerate(DAYS) if date.weekday() > 4}
        self.assertIn(desk, by_formula.values())
        self.assertIn(weekend, [{column for _, column in cells} for cells in by_formula.values()])


class CodeTintTest(unittest.TestCase):
    def test_no_two_codes_wear_tints_a_reader_would_take_for_one(self):
        for accent, support, ink in (("B5762E", "7D9E89", "22382E"), ("E85D1A", "A67C52", "2E2A26"), ("3E5A6B", "64707A", "17191E")):
            colors = {"accent": accent, "support": support, "ink": ink}
            fills = code_fills(SimpleNamespace(print=colors))
            shown = [tinted(colors[next(name for name in colors if slot_of(name) == fill.split()[0])], float(fill.split()[1].strip("+%")) / 100) for fill in fills]
            self.assertGreaterEqual(len(fills), 4)
            self.assertGreaterEqual(min(oklab_distance(*pair) for pair in combinations(shown, 2)), LEAST_DISTANCE_OF_CODE_FILLS)


class GridOfAnyKindTest(CompiledOnce):
    declaration = ROTA

    def grid(self, name, column, rows, **table):
        entry = {"name": "Grid", "columns": [{"name": "Name"}, column, *table.pop("columns", [])], "rows": rows, **table}
        result = self.create({"kind": "workbook", "language": "en", "title": "Grid", "tables": [entry]}, name)
        return result, None if result["status"] == "error" else self.opened(name)

    def opened(self, name):
        return load_workbook(self.directory / f"{name}.xlsx", data_only=True).worksheets[0]

    def test_clock_times_and_numbered_heads_count_on_too(self):
        _, times = self.grid("times", {"name": "Booking", "across": {"Time": ["09:00", "09:30", "...", "11:00"]}}, [["Oak", "Sales"], ["Elm"]], beneath=[{"name": "Free", "formula": "count(Name) - count(Booking)"}])
        header = self.row_of(times, "Name")
        self.assertEqual([head.strftime("%H:%M") for head in cells_of(times, header, 2, 5)], ["09:00", "09:30", "10:00", "10:30", "11:00"])
        self.assertEqual(cells_of(times, self.row_of(times, "Free"), 2, 5), [1, 2, 2, 2, 2])
        _, weeks = self.grid("weeks", {"name": "Lead", "across": {"Week": ["Week 1", "...", "Week 4"]}}, [["Alex Sample", "x"]])
        self.assertEqual(cells_of(weeks, self.row_of(weeks, "Name"), 2, 4), ["Week 1", "Week 2", "Week 3", "Week 4"])

    def test_numbers_under_each_head_are_weighed_and_added_up(self):
        _, sheet = self.grid("scores", {"name": "Score", "type": "quantity", "across": {"Van": ["Van A", "Van B"]}}, [["Price", 7, 9], ["Load", 8, 6]], columns=[{"name": "Weight", "type": "percent", "formula": "if(Name = \"Price\", 60%, 40%)"}, {"name": "Best", "formula": "max(Score)"}], beneath=[{"name": "Weighted", "formula": "SUMPRODUCT(Score, Weight)"}, {"name": "Total", "formula": "sum(Score)"}])
        self.assertEqual([round(value, 2) for value in cells_of(sheet, self.row_of(sheet, "Weighted"), 2, 2)], [7.4, 7.8])
        self.assertEqual(cells_of(sheet, self.row_of(sheet, "Total"), 2, 2), [15, 15])
        self.assertEqual(sheet.cell(self.row_of(sheet, "Price"), 5).value, 9)

    def test_a_register_that_names_only_its_rows_is_finished_and_waits_for_a_pen(self):
        result, sheet = self.grid("register", {"name": "Present", "across": {"Day": ["2027-03-01", "...", "2027-03-05"]}, "codes": {"P": "present"}}, [["Alex Sample"], ["Robin Example"]], columns=[{"name": "Days", "formula": 'count(Present, "P")'}])
        self.assertEqual((result["status"], result["details"].get("blanks", [])), ("ok", []))
        self.assertEqual(sheet.cell(self.row_of(sheet, "Alex Sample"), 7).value, 0)

    def test_an_empty_cell_is_an_absence_only_under_a_day_somebody_filled_in(self):
        day = {"name": "Came", "across": {"Day": ["2027-03-01", "2027-03-08", "2027-03-15"]}, "codes": {"P": "present"}}
        _, sheet = self.grid("absent", day, [["Alex Sample", "P", None], ["Robin Example", "P", "P"], ["Sam Specimen", None, None]], columns=[{"name": "Missed", "formula": 'count(Came, "")'}], beneath=[{"name": "Not there", "formula": 'count(Came, "")'}])
        self.assertEqual([sheet.cell(self.row_of(sheet, name), 5).value for name in ("Alex Sample", "Robin Example", "Sam Specimen")], [1, 0, 2])
        self.assertEqual(cells_of(sheet, self.row_of(sheet, "Not there"), 2, 3), [1, 2, 0])

    def test_a_view_across_the_days_is_the_grid_itself_and_one_that_gathers_rows_is_sent_beneath(self):
        by_name = {"title": "Rota", "table": "Rota", "rows": ["Name"], "columns": "Day", "measure": "Duty"}
        self.assertEqual(self.create({**ROTA, "views": [by_name]}, "across")["status"], "ok")
        table = {**ROTA["tables"][0], "columns": [{"name": "Team"}, *ROTA["tables"][0]["columns"]], "rows": [["North", *row] for row in ROTA["tables"][0]["rows"]]}
        issue, = self.create({**ROTA, "tables": [table], "views": [{**by_name, "rows": ["Team"]}]}, "gathered")["issues"]
        self.assertIn('COUNTIFS(Duty, "D", Team, "North")', issue["suggestion"])

    def test_days_written_as_columns_of_their_own_are_sent_across(self):
        week = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
        entry = {"name": "Rota", "columns": [{"name": "Name"}, *({"name": day} for day in week)], "rows": [["Alex Sample", "D", "D", "S", "X", "D"]]}
        result = self.create({"kind": "workbook", "language": "en", "tables": [entry]}, "wide")
        self.assertEqual(result["issues"][0]["code"], "DECLARATION_INVALID")
        self.assertIn('"across"', result["issues"][0]["suggestion"])


class TypedCountTest(CompiledOnce):
    declaration = ROTA

    def codes_with(self, typed, beneath=()):
        rota = {**ROTA["tables"][0], "beneath": list(beneath)}
        cover = {"name": "Cover", "columns": [{"name": "Day", "type": "date"}, {"name": "At the desk", "type": "quantity"}], "rows": [[day.isoformat(), count] for day, count in zip(DAYS, typed)]}
        result = self.create({"kind": "workbook", "language": "en", "tables": [rota, cover]}, "cover")
        return [issue["code"] for issue in result["issues"]]

    def test_a_typed_count_of_the_grids_cells_is_told_until_a_formula_stands_beside_it(self):
        counted = [sum(codes[day] == "D" for codes in CELLS.values()) for day in range(len(DAYS))]
        self.assertEqual(self.codes_with(counted), ["TYPED_SUM"])
        self.assertEqual(self.codes_with([count + 1 for count in counted]), [])
        self.assertEqual(self.codes_with(counted, [{"name": "On the desk", "formula": 'count(Duty, "D")'}]), [])

    def test_a_typed_count_of_records_is_told_with_the_formula_that_counts_them(self):
        faults = {"name": "Faults", "columns": [{"name": "Site"}, {"name": "State", "codes": {"Open": "", "Closed": ""}}], "rows": [["North", "Open"], ["North", "Open"], ["South", "Open"], ["South", "Closed"], ["East", "Closed"]]}
        sites = {"name": "Sites", "columns": [{"name": "Site"}, {"name": "Still open", "type": "quantity"}], "rows": [["North", 2], ["South", 1], ["East", 0]]}
        issue, = self.create({"kind": "workbook", "language": "en", "tables": [faults, sites], "views": [{"title": "Sites", "table": "Sites", "rows": ["Site"], "measures": ["Still open"]}]}, "faults")["issues"]
        self.assertIn('COUNTIFS(Faults.Site, Site, Faults.State, "Open")', issue["message"])


PLAN = {
    "kind": "workbook", "language": "en", "title": "Move plan",
    "assumptions": [{"name": "Begins", "type": "period", "value": "2027-03-02"}],
    "tables": [
        {"name": "Holidays", "columns": [{"name": "Date", "type": "date"}], "rows": [["2027-03-05"]]},
        {"name": "Tasks", "columns": [
            {"name": "Task"}, {"name": "After"}, {"name": "Days", "type": "quantity"},
            {"name": "Start", "formula": "WORKDAY(latest(End, After, Begins - 1), 1, Holidays.Date)"},
            {"name": "End", "formula": "WORKDAY(Start - 1, Days, Holidays.Date)"},
        ], "rows": [["Lease", None, 3], ["Drawings", "Lease", 2], ["Permit", "Lease", 4], ["Works", "Drawings, Permit", 2]]},
    ],
    "views": [{"title": "Plan", "table": "Tasks", "rows": ["Task"], "measures": ["After", "Days", "Start", "End"], "bars": ["Start", "End"], "says": ["The works end on {last(End)}."]}],
}
SPANS = {"Lease": (2, 4), "Drawings": (8, 9), "Permit": (8, 11), "Works": (12, 15)}


class PlanTest(CompiledOnce):
    declaration = PLAN

    def test_each_task_starts_after_the_last_of_those_it_names_on_a_working_day(self):
        sheet = self.values["Plan"]
        for task, (start, end) in SPANS.items():
            self.assertEqual([day.date() for day in cells_of(sheet, self.row_of(sheet, task), 4, 2)], [datetime.date(2027, 3, start), datetime.date(2027, 3, end)])
        self.assertEqual(self.shown("Plan")["says"], ["The works end on 2027-03-15."])
        self.assertEqual(self.result["details"].get("blanks", []), [])

    def test_the_bars_stand_under_the_days_from_start_to_end(self):
        sheet, days = self.workbook["Plan"], self.values["Plan"]
        header = self.row_of(sheet, "Task")
        colored = cells_matching_formula_rules(self.workbook, Path(self.directory, "book.xlsx"))
        bars, = [colored[id(rule)] for formatting in sheet.conditional_formatting for rule in formatting.rules if rule.formula[0].startswith("AND(ISNUMBER(")]
        drawn = {task: sorted(days.cell(header, column).value.day for row, column in bars if row == self.row_of(sheet, task)) for task in SPANS}
        self.assertEqual({task: (marked[0], marked[-1]) for task, marked in drawn.items()}, SPANS)

    def test_tasks_that_wait_for_each_other_are_refused_by_name(self):
        tasks = PLAN["tables"][1]
        circle = {**PLAN, "tables": [PLAN["tables"][0], {**tasks, "rows": [["Lease", "Permit", 3], ["Permit", "Lease", 4]]}]}
        issue, = self.create(circle, "circle")["issues"]
        self.assertEqual(issue["code"], "DECLARATION_INVALID")
        self.assertIn("Lease", issue["message"])


class ClockTimeTest(CompiledOnce):
    declaration = {
        "kind": "workbook", "language": "en", "title": "Sports day",
        "assumptions": [{"name": "Doors open", "value": "09:30"}],
        "tables": [
            {"name": "Running order", "columns": [{"name": "Item"}, {"name": "Minutes", "type": "quantity"}, {"name": "Start", "formula": "previous(End, Doors open)"}, {"name": "End", "formula": "Start + Minutes / 1440"}], "rows": [["Welcome", 15], ["Relay", 50], ["Prizes", 20]]},
            {"name": "Shifts", "columns": [{"name": "Helper"}, {"name": "From", "type": "time"}, {"name": "Until", "type": "time"}, {"name": "Hours", "formula": "(Until - From) * 24"}], "rows": [["Alex Sample", "13:15", "17:00"], ["Robin Example", "8:30", "13:15"]]},
        ],
        "views": [
            {"title": "Order", "table": "Running order", "rows": ["Item"], "measures": ["Start", "End", "Minutes"], "says": ["Doors open at {Doors open} and the day ends at {last(End)}."]},
            {"title": "Helpers", "table": "Shifts", "rows": ["Helper"], "measures": ["From", "Until", "Hours"]},
        ],
    }

    def test_times_are_worked_out_and_said_as_times_of_day(self):
        self.assertEqual(self.shown("Order")["says"], ["Doors open at 09:30 and the day ends at 10:55."])
        self.assertEqual([row[1:3] for row in self.shown("Order")["rows"][1:]], [["09:30", "09:45"], ["09:45", "10:35"], ["10:35", "10:55"]])

    def test_a_list_with_times_stands_in_their_order_and_counts_its_hours(self):
        self.assertEqual([[row[0], float(row[3])] for row in self.shown("Helpers")["rows"][1:]], [["Robin Example", 4.75], ["Alex Sample", 3.75]])


if __name__ == "__main__":
    unittest.main()
