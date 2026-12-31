from pathlib import Path
import re
import unittest
from zipfile import ZipFile

from openpyxl import load_workbook

from doc_fixture import run_office, write_json
from render_fixture import can_render
from sheet.column_fit import title_width
from test_workbook_declaration import DeclaredWorkbookFixture


def table(rows, dimensions, measure="Units"):
    return {"name": "Data", "columns": [{"name": name} for name in dimensions] + [{"name": measure, "type": "quantity"}], "rows": rows}


def grid(first, second, third=None):
    rows = []
    for one_index, one in enumerate(first):
        for two_index, two in enumerate(second):
            for three_index, three in enumerate(third or [None]):
                rows.append([one, two] + ([three] if third else []) + [10 + one_index * 7 + two_index * 3 + three_index])
    return rows


def declaration(data, views, charts=()):
    return {"kind": "workbook", "language": "en", "tables": [data], "views": views, "charts": list(charts)}


def view(title, rows, columns, add=(), measure="Units"):
    return {"title": title, "rows": rows, "columns": columns, "measure": measure, "totals": True, "add": list(add)}


STORES = ["North store", "South store", "Harbor store"]
MONTHS = ["Jan", "Feb", "Mar", "Apr"]
YEARS = [2022, 2023, 2024]
TEAMS = ["Alpha", "Beta", "Gamma", "Delta"]


class LayoutFixture(DeclaredWorkbookFixture):
    def build(self, content):
        envelope = self.create(content)
        self.assertEqual(envelope["status"], "ok", envelope)
        return load_workbook(Path(self.directory.name) / "book.xlsx").worksheets[0]

    def render_pages(self):
        envelope = run_office(["render", "book.xlsx"], self.directory.name)
        self.assertNotEqual(envelope["status"], "error", envelope)
        return envelope["details"]["pageContents"]

    def header_rows(self, sheet):
        header_row = next(row for row in range(1, sheet.max_row + 1) if sheet.cell(row, 1).style == "Column Header")
        has_group_row = any(merged.min_row == header_row - 1 for merged in sheet.merged_cells.ranges)
        return header_row - 1 if has_group_row else None, header_row


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class ChartPageTest(LayoutFixture):
    def assert_charts_whole(self, content, chart_count):
        self.build(content)
        drawings = [drawing for page in self.render_pages() for drawing in page.get("drawings", [])]
        self.assertEqual(len(drawings), chart_count)
        self.assertEqual([drawing["shown"] for drawing in drawings], ["whole"] * chart_count, drawings)

    def weekly(self, weeks, charts):
        data = table(grid([f"Week {number}" for number in range(1, weeks + 1)], YEARS), ["Week", "Year"])
        return declaration(data, [view("By week", ["Week"], "Year")], charts)

    def test_a_chart_that_would_start_near_the_foot_of_a_page_prints_whole(self):
        self.assert_charts_whole(self.weekly(33, [{"view": "By week", "type": "line"}]), 1)

    def test_a_chart_under_a_longer_view_prints_whole(self):
        self.assert_charts_whole(self.weekly(36, [{"view": "By week", "type": "column"}]), 1)

    def test_a_chart_is_lowered_before_it_leaves_its_plan_and_the_notes_close_the_page(self):
        lines = [{"name": f"Cost {number}", "type": "amount", "unit": "EUR", "formula": f"{number}000000 + {number}"} for number in range(1, 13)]
        plan = {"title": "Plan", "firstPeriod": "2027-01", "periods": 12, "rows": lines}
        self.create({"kind": "workbook", "language": "en", "schedules": [plan], "charts": [{"view": "Plan", "type": "line", "series": ["Cost 1", "Cost 2"]}], "notes": ["One remark.", "Another remark."]})
        page, = self.render_pages()
        self.assertEqual([drawing["shown"] for drawing in page["drawings"]], ["whole"])
        self.assertEqual(load_workbook(Path(self.directory.name) / "book.xlsx")["Plan"][f"A{page['cells'].split('M')[-1]}"].value, "Another remark.")

    def test_every_chart_of_several_prints_whole(self):
        self.assert_charts_whole(self.weekly(10, [{"view": "By week", "type": kind} for kind in ("line", "column", "bar")]), 3)

    def test_a_chart_after_a_short_view_prints_whole(self):
        data = table(grid(STORES, MONTHS), ["Store", "Month"])
        self.assert_charts_whole(declaration(data, [view("By store", ["Store"], "Month")], [{"view": "By store", "type": "column"}]), 1)


class GroupedHeaderTest(LayoutFixture):
    def merged_headers(self, sheet):
        return {str(merged): sheet.cell(merged.min_row, merged.min_col).value for merged in sheet.merged_cells.ranges}

    def assert_header_names_the_member_once(self, sheet, group_row, header_row, group, members):
        spans = [merged for merged in sheet.merged_cells.ranges if merged.min_row == group_row and sheet.cell(group_row, merged.min_col).value == group]
        self.assertEqual(len(spans), 1)
        columns = range(spans[0].min_col, spans[0].max_col + 1)
        self.assertEqual([sheet.cell(header_row, column).value for column in columns], members)

    def test_a_change_added_down_the_rows_of_a_view_with_columns_gets_one_group_over_its_columns(self):
        data = table(grid(MONTHS, STORES), ["Month", "Store"])
        sheet = self.build(declaration(data, [view("Units", ["Month"], "Store", [{"name": "Month on month", "expression": "change(Units, Month)"}])]))
        group_row, header_row = self.header_rows(sheet)
        self.assertEqual(sheet.cell(group_row, 5).value, "Month on month")
        self.assert_header_names_the_member_once(sheet, group_row, header_row, "Month on month", STORES)

    def test_a_share_added_to_a_view_with_year_columns_gets_one_group(self):
        data = table(grid(TEAMS, YEARS), ["Team", "Year"])
        sheet = self.build(declaration(data, [view("Units", ["Team"], "Year", [{"name": "Share of team", "expression": "share(Units, Team)"}])]))
        group_row, header_row = self.header_rows(sheet)
        self.assert_header_names_the_member_once(sheet, group_row, header_row, "Share of team", YEARS)

    def test_a_change_across_several_years_gets_one_group_of_the_later_years(self):
        data = table(grid(STORES, YEARS), ["Store", "Year"])
        sheet = self.build(declaration(data, [view("Units", ["Store"], "Year", [{"name": "Growth", "expression": "percentChange(Units, Year)"}])]))
        group_row, header_row = self.header_rows(sheet)
        self.assert_header_names_the_member_once(sheet, group_row, header_row, "Growth", YEARS[1:])

    def test_the_added_name_is_written_once_however_many_columns_it_adds(self):
        data = table(grid(MONTHS, STORES, YEARS), ["Month", "Store", "Year"])
        sheet = self.build(declaration(data, [view("Units", ["Month"], "Store", [{"name": "Month on month", "expression": "change(Units, Month)"}])]))
        _, header_row = self.header_rows(sheet)
        names = [sheet.cell(row, column).value for row in range(1, header_row + 1) for column in range(1, sheet.max_column + 1)]
        self.assertEqual(names.count("Month on month"), 1)

    def test_a_single_added_column_keeps_its_plain_header_and_no_group_row(self):
        data = table(grid(MONTHS, STORES[:1]), ["Month", "Store"])
        sheet = self.build(declaration(data, [view("Units", ["Month"], "Store", [{"name": "Month on month", "expression": "change(Units, Month)"}])]))
        group_row, header_row = self.header_rows(sheet)
        self.assertIsNone(group_row)
        self.assertEqual([sheet.cell(header_row, column).value for column in range(1, 4)], ["Month", "North store", "Month on month"])
        self.assertEqual(sheet.merged_cells.ranges, set())

    def test_the_values_under_a_group_are_the_same_as_without_one(self):
        data = table(grid(MONTHS, STORES), ["Month", "Store"])
        sheet = self.build(declaration(data, [view("Units", ["Month"], "Store", [{"name": "Month on month", "expression": "change(Units, Month)"}])]))
        shown = self.create(declaration(data, [view("Units", ["Month"], "Store", [{"name": "Month on month", "expression": "change(Units, Month)"}])]))["details"]["views"][0]["rows"]
        self.assertEqual(shown[0][4:], ["Month on month", "", ""])
        self.assertEqual(shown[1][4:], STORES)
        self.assertEqual(shown[3][4:], ["7", "7", "7"])


class HeaderWidthTest(LayoutFixture):
    LONG = "Change against the same period of the previous year"

    def with_added_column(self, header):
        data = {"name": "Data", "columns": [{"name": "Month"}, {"name": "Units", "type": "quantity"}, {"name": "Plan", "type": "quantity"}, {"name": header, "type": "quantity", "formula": "Units - Plan"}], "rows": [[month, 10 + index, 12] for index, month in enumerate(MONTHS)]}
        sheet = self.build(declaration(data, [{"title": "Units", "rows": ["Month"], "measures": ["Units", "Plan", header]}]))
        return sheet, sheet.row_dimensions[self.header_rows(sheet)[1]].height

    def test_a_long_header_wraps_instead_of_widening_its_column(self):
        sheet, header_height = self.with_added_column(self.LONG)
        self.assertLess(sheet.column_dimensions["D"].width, len(self.LONG))
        self.assertGreater(header_height, 20)

    def test_a_header_that_fits_keeps_one_line_and_no_taller_row(self):
        self.assertIsNone(self.with_added_column("Gap")[1])

    def test_a_single_long_word_is_never_cut(self):
        sheet, _ = self.with_added_column("Extraordinarily")
        header = sheet.cell(self.header_rows(sheet)[1], 4)
        self.assertGreaterEqual(sheet.column_dimensions["D"].width, title_width(header))

    def test_body_text_still_sets_the_width_of_its_column(self):
        data = {"name": "Data", "columns": [{"name": "Department"}, {"name": "Units", "type": "quantity"}], "rows": [["Customer relationship management", 3], ["Legal", 4]]}
        sheet = self.build(declaration(data, [{"title": "By department", "rows": ["Department"], "measures": ["Units"]}]))
        self.assertGreaterEqual(sheet.column_dimensions["A"].width, len("Customer relationship management") + 2)


class LongNoteTest(LayoutFixture):
    def test_a_note_takes_the_width_the_page_leaves_before_it_wraps(self):
        notes = {**{f"Fee {letter}": "" for letter in "ABCDE"}, "One": "The rate the landlord wrote in the signed offer", "Two": "The landlord may raise this once a year, by no more than the published index, and has to say so in writing three months before"}
        assumptions = [{"name": name, "value": 5, "note": note} for name, note in notes.items()]
        self.create({"kind": "workbook", "language": "en", "assumptions": assumptions, "schedules": [{"title": "Plan", "firstPeriod": "2027-01", "periods": 3, "rows": [{"name": "Sum", "formula": " + ".join(notes)}]}]})
        sheet = load_workbook(Path(self.directory.name) / "book.xlsx")["Inputs"]
        self.assertGreater(sheet.column_dimensions["C"].width, len(notes["One"]))
        self.assertIsNone(sheet.row_dimensions[8].height)
        self.assertGreater(sheet.row_dimensions[9].height, 30)
        self.assertEqual(sheet.page_setup.orientation, "portrait")


class SheetOfItsOwnTest(LayoutFixture):
    MEASURES = [f"Count {letter}" for letter in "ABCDEFGHI"]
    DATA = {"name": "Data", "columns": [{"name": "Site"}, {"name": "Shift"}, *({"name": name, "type": "quantity"} for name in MEASURES)], "rows": [[f"Site {number}", shift, *range(1, 10)] for number in range(1, 21) for shift in ("Day", "Night")]}

    def sheets_of(self, *views):
        self.build(declaration(self.DATA, [{"rows": ["Shift"], "measures": self.MEASURES[:2], "title": "By shift"}, *views]))
        workbook = load_workbook(Path(self.directory.name) / "book.xlsx")
        return [sheet.title for sheet in workbook.worksheets if sheet.title != "Data"]

    def test_short_views_stand_under_one_another_and_a_long_one_takes_its_own_sheet(self):
        small = {"rows": ["Shift"], "measures": self.MEASURES[2:4], "title": "More by shift"}
        wide = {"rows": ["Shift"], "measures": self.MEASURES, "title": "Every count"}
        long = {"rows": ["Site", "Shift"], "measures": self.MEASURES[:2], "title": "By site"}
        self.assertEqual(self.sheets_of(small), ["By shift"])
        self.assertEqual(self.sheets_of(wide, long), ["By shift", "By site"])

    def test_the_first_sheet_takes_a_later_view_it_has_room_for_and_names_the_ones_it_has_not(self):
        long = {"rows": ["Site", "Shift"], "measures": self.MEASURES[:2], "title": "By site"}
        small = {"rows": ["Shift"], "measures": self.MEASURES[2:4], "title": "More by shift"}
        self.assertEqual(self.sheets_of(long, small), ["By shift", "By site"])
        first = load_workbook(Path(self.directory.name) / "book.xlsx")["By shift"]
        texts = [cell.value for row in first.iter_rows() for cell in row if isinstance(cell.value, str)]
        self.assertIn("More by shift", texts)
        self.assertIn("On sheets of their own: By site.", texts)

    def test_two_things_compared_by_many_figures_stand_side_by_side(self):
        measures = [f"Figure {number}" for number in range(12)]
        offers = {"name": "Offers", "columns": [{"name": "Offer"}, *({"name": name, "type": "quantity"} for name in measures), {"name": "Sum", "formula": "Figure 0 + Figure 1"}], "rows": [["First", *range(12)], ["Second", *range(12, 24)]]}
        view = {"title": "Offers compared", "rows": ["Offer"], "measures": [*measures, "Sum"], "says": ["{whereHighest(Sum)} is ahead."], "marks": [{"when": "Sum > 10"}]}
        shown, = self.create(declaration(offers, [view]))["details"]["views"]
        self.assertEqual((shown["rows"][0], shown["rows"][-1]), (["Item", "First", "Second"], ["Sum", "1", "25"]))
        self.assertEqual((shown["says"], shown["marked"][0]["cells"]), (["Second is ahead."], ["Sum Second"]))
        self.assertEqual(self.create(declaration(offers, [view | {"measures": measures[:4], "says": [], "marks": []}]))["details"]["views"][0]["rows"][0][0], "Offer")

    def test_many_things_named_across_run_down_the_page_instead(self):
        measures = ["Earned", "Taken", "Left", "Owed"]
        staff = {"name": "Leave", "columns": [{"name": "Person"}, *({"name": name, "type": "quantity"} for name in measures)], "rows": [[f"P{100 + number}", 15, number % 9, 15 - number % 9, number] for number in range(38)]}
        listed, = self.create(declaration(staff, [{"title": "Leave left", "columns": "Person", "measures": measures}]))["details"]["views"]
        self.assertEqual((listed["rows"][0], listed["rows"][1], len(listed["rows"])), (["Person", *measures], ["P100", "15", "0", "15", "0"], 39))
        crossed, = self.create(declaration(table(grid(STORES, [f"P{100 + number}" for number in range(30)]), ["Store", "Person"]), [view("Units by person", ["Store"], "Person")]))["details"]["views"]
        self.assertEqual((crossed["rows"][0], len(crossed["rows"])), (["Person", *STORES, "Total"], 32))

    def test_time_across_the_top_stays_across_while_the_page_holds_it(self):
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        sales = {"name": "Sales", "columns": [{"name": "Month"}, {"name": "Revenue", "type": "amount", "unit": "USD"}, {"name": "Cost", "type": "amount", "unit": "USD"}], "rows": [[month, 1200 + index, 800 + index] for index, month in enumerate(months)]}
        shown, = self.create(declaration(sales, [{"title": "By month", "columns": "Month", "measures": ["Revenue", "Cost"]}]))["details"]["views"]
        self.assertEqual(shown["rows"][0][1:], months)

    def test_a_table_that_only_gathers_another_stands_with_the_views(self):
        gathered = {"name": "Shift totals", "columns": [{"name": "Shift"}, {"name": "Counted", "formula": "sum(Data.Count A)"}], "rows": [["Day"], ["Night"]]}
        shown = self.create({"kind": "workbook", "language": "en", "tables": [self.DATA, gathered], "views": [{"rows": ["Shift"], "measures": self.MEASURES[:2], "title": "By shift"}]})["details"]["views"]
        self.assertEqual([(view["title"], view["sheet"]) for view in shown], [("By shift", "By shift"), ("Shift totals", "By shift")])

    def test_two_views_that_ask_the_same_are_one_with_the_sentences_and_charts_of_both(self):
        first = {"rows": ["Shift"], "measures": self.MEASURES[:2], "title": "By shift", "says": ["{total(Count A)} were counted."]}
        again = {"rows": ["Shift"], "measures": self.MEASURES[1::-1], "title": "By shift again", "says": ["{highest(Count B)} is the most."]}
        result = self.create(declaration(self.DATA, [first, again], [{"view": "By shift again", "type": "column", "series": ["Count A"]}]))
        view, = result["details"]["views"]
        self.assertEqual((view["title"], view["says"]), ("By shift", ["40 were counted.", "40 is the most."]))
        self.assertEqual(len(load_workbook(Path(self.directory.name) / "book.xlsx").worksheets[0]._charts), 1)

    def test_a_view_of_what_a_table_already_adds_up_is_that_table(self):
        gathered = {"name": "Shift totals", "columns": [{"name": "Shift"}, {"name": "Records", "formula": "count(Data.Site)"}, {"name": "Count A", "formula": "sum(Data.Count A)"}], "rows": [["Day"], ["Night"]]}
        content = {"kind": "workbook", "language": "en", "tables": [self.DATA, gathered], "views": [{"table": "Data", "rows": ["Shift"], "measures": ["Count A"], "title": "Counted by shift"}]}
        view, = self.create(content)["details"]["views"]
        self.assertEqual((view["title"], view["rows"]), ("Counted by shift", [["Shift", "Records", "Count A"], ["Day", "20", "20"], ["Night", "20", "20"]]))
        fewer = content | {"tables": [self.DATA, gathered | {"rows": [["Day"]]}]}
        self.assertEqual(len(self.create(fewer)["details"]["views"]), 2)


class ChartUnitTest(LayoutFixture):
    def chart_of_two_units(self, **chosen):
        data = {"name": "Data", "columns": [{"name": "Store"}, {"name": "Packs", "type": "quantity", "unit": "packs"}, {"name": "Cost", "type": "amount", "unit": "USD"}], "rows": [["Alpha", 3, 120], ["Beta", 4, 90]]}
        return self.create(declaration(data, [{"title": "By store", "rows": ["Store"], "measures": ["Packs", "Cost"]}], [{"view": "By store", "type": "column", "title": "Cost by store", **chosen}]))

    def test_a_chart_of_measures_in_two_units_says_which_it_draws(self):
        issue = self.chart_of_two_units()["issues"][0]
        self.assertEqual((issue["code"], issue["location"]), ("DECLARATION_INVALID", "declaration.charts[0].series"))
        self.assertIn("Packs (packs), Cost (USD)", issue["message"])
        self.assertEqual(self.chart_of_two_units(series=["Cost"])["status"], "ok")

    def grouping_of(self, *measures):
        columns = [{"name": "Site"}, *({"name": name, "type": "amount", "unit": "USD", **({"formula": formula} if formula else {})} for name, formula in (("Plan", None), ("Spent", None), ("Left", "Plan - Spent"), ("Fee", "Spent * 0.1")))]
        data = {"name": "Data", "columns": columns, "rows": [["North", 90, 40], ["South", 70, 50]]}
        sheet = self.build(declaration(data, [{"title": "By site", "rows": ["Site"], "measures": ["Plan", "Spent", "Left", "Fee"]}], [{"view": "By site", "type": "stacked", "series": list(measures)}]))
        return sheet._charts[0].grouping

    def test_only_parts_of_one_whole_are_stacked(self):
        self.assertEqual([self.grouping_of(*measures) for measures in (("Plan", "Spent", "Left"), ("Plan", "Left"), ("Spent", "Left"), ("Spent", "Fee"))], ["clustered", "clustered", "stacked", "stacked"])

    def test_compared_groups_each_have_their_part_of_the_axis(self):
        data = {"name": "Data", "columns": [{"name": "Site"}, {"name": "Month"}, {"name": "Planned", "type": "quantity"}, {"name": "Used", "type": "quantity"}], "rows": [[site, month, 5, 6 + index] for site in ("North", "South") for index, month in enumerate(MONTHS)]}
        self.build(declaration(data, [{"title": "By month", "rows": ["Site", "Month"], "measures": ["Planned", "Used"]}], [{"view": "By month", "type": "column"}]))
        with ZipFile(Path(self.directory.name, "book.xlsx")) as package:
            chart = package.read("xl/charts/chart1.xml").decode("utf-8")
        months, sites = re.findall(r"<c:lvl>(.*?)</c:lvl>|<lvl>(.*?)</lvl>", chart, re.DOTALL)[:2]
        self.assertEqual([re.findall(r"idx=\"(\d)\".*?v>(\w+)<", "".join(level), re.DOTALL) for level in (months, sites)], [[(str(index), month) for index, month in enumerate(MONTHS * 2)], [("0", "North"), ("4", "South")]])

    def test_only_the_incomplete_bar_of_a_chart_is_marked(self):
        data = table([["Alpha", None], ["Alpha", 5], ["Beta", 4]], ["Store"])
        sheet = self.build(declaration(data, [{"title": "By store", "rows": ["Store"], "measures": ["Units"]}], [{"view": "By store", "type": "column"}]))
        self.assertNotIn("*", sheet._charts[0].dLbls.numFmt)
        marked = [cell.value for row in sheet.iter_rows() for cell in row if isinstance(cell.value, str) and cell.value.endswith('"*"')]
        self.assertEqual(len(marked), 1)


class SourceTableTest(LayoutFixture):
    def test_a_list_asked_for_as_a_list_is_a_whole_workbook_and_two_tables_without_an_answer_are_not(self):
        data = table([["North", 3], ["South", 4]], ["Store"])
        write_json(Path(self.directory.name, "list.json"), {"kind": "workbook", "language": "en", "title": "Stores we count", "tables": [data], "notes": ["Counted by hand."]})
        self.assertEqual(run_office(["create", "list.xlsx", "list.json"], self.directory.name)["status"], "ok")
        sheet = load_workbook(Path(self.directory.name, "list.xlsx"))["Data"]
        self.assertEqual([sheet.cell(row, 1).value for row in (1, 2, 3)], ["Stores we count", "Counted by hand.", "Store"])
        write_json(Path(self.directory.name, "two.json"), {"kind": "workbook", "tables": [data, {**data, "name": "More"}]})
        self.assertIn("nothing answers", run_office(["create", "two.xlsx", "two.json"], self.directory.name)["issues"][0]["message"])

    def source_sheet(self, rows, view_measure="Units"):
        data = {"name": "Data", "columns": [{"name": "Store"}, {"name": "Units", "type": "quantity"}, {"name": "Pack size (units per pack)", "type": "quantity"}, {"name": "Remark"}], "rows": rows}
        self.build(declaration(data, [{"title": "By store", "measures": [view_measure]}]))
        return load_workbook(Path(self.directory.name) / "book.xlsx")["Data"]

    def test_a_column_that_only_counts_a_record_is_hidden_beside_the_records_and_off_the_page(self):
        columns = [{"name": "Visit"}, {"name": "Clinic"}, {"name": "Came back", "formula": 'if(Outcome = "Return", 1, 0)'}, {"name": "Outcome"}, {"name": "Visits", "formula": "1"}, {"name": "Return rate", "formula": "Came back / Visits"}, {"name": "Fee", "type": "amount", "unit": "USD"}]
        rows = [[f"V{number}", "East" if number % 3 else "West", "Return" if number % 2 else "Once", 40] for number in range(1, 13)]
        self.build(declaration({"name": "Data", "columns": columns, "rows": rows}, [{"title": "By clinic", "rows": ["Clinic"], "measures": ["Visits", "Return rate", "Fee"], "totals": True}]))
        path = Path(self.directory.name) / "book.xlsx"
        sheet, values = load_workbook(path)["Data"], load_workbook(path, data_only=True)["By clinic"]
        self.assertEqual([cell.value for cell in sheet[2]], ["Visit", "Clinic", "Outcome", "Fee (USD)", "Came back", "Visits", "Return rate"])
        self.assertEqual([letter for letter in "ABCDEFG" if sheet.column_dimensions[letter].hidden], ["E", "F", "G"])
        self.assertEqual((sheet.print_area.split("$")[-2], sheet.auto_filter.ref), ("D", "A2:D14"))
        self.assertEqual(sheet["G3"].value, "=E3/F3")
        self.assertEqual(next([cell.value for cell in row[:4]] for row in values.iter_rows() if row[0].value == "Total"), ["Total", 12, 0.5, 480])

    def test_a_computed_word_is_never_cut_to_make_a_wide_table_narrower(self):
        numbers = [{"name": f"Measured quantity {index}", "type": "quantity"} for index in range(18)]
        verdict = {"name": "Verdict", "formula": 'if(Measured quantity 0 < 5, "Below the level agreed", "At or above the level agreed")'}
        data = {"name": "Data", "columns": [{"name": "Store"}, *numbers, verdict], "rows": [[store, *range(3, 21)] for store in STORES]}
        self.build(declaration(data, [{"title": "By store", "rows": ["Store"], "measures": ["Measured quantity 1"]}]))
        sheet = load_workbook(Path(self.directory.name) / "book.xlsx")["Data"]
        self.assertGreaterEqual(sheet.column_dimensions["T"].width, len("Below the level agreed"))

    def inputs(self, sheet):
        return [cell.coordinate for row in sheet.iter_rows() for cell in row if cell.style == "Input"]

    def test_a_blank_a_figure_needs_is_an_input_and_the_sheet_says_what_the_tint_means(self):
        sheet = self.source_sheet([["Alpha", None, None, None], ["Beta", 4, 12, None]])
        self.assertEqual(self.inputs(sheet), ["B3"])
        self.assertEqual(sheet["A6"].style, "Explanatory Text")
        self.assertIn("tinted", sheet["A6"].value.casefold())
        self.assertTrue(sheet.print_area.endswith("$6"), sheet.print_area)

    def test_blanks_no_formula_reads_leave_no_mark_and_no_note(self):
        sheet = self.source_sheet([["Alpha", 3, None, None], ["Beta", 4, 12, None]])
        self.assertEqual((self.inputs(sheet), sheet["A6"].value), ([], None))

    def test_a_typed_number_a_formula_reads_is_an_input_and_a_computed_one_never_is(self):
        data = {"name": "Data", "columns": [{"name": "Store"}, {"name": "Units", "type": "quantity"}, {"name": "Price", "type": "amount", "unit": "USD"}, {"name": "Floor area", "type": "quantity"}, {"name": "Sales", "type": "amount", "unit": "USD", "formula": "Units * Price"}], "rows": [["Alpha", 2, 3, 40], ["Beta", 4, 5, 60]]}
        self.build(declaration(data, [{"title": "By store", "measures": ["Sales", "Floor area"]}]))
        workbook = load_workbook(Path(self.directory.name) / "book.xlsx")
        self.assertEqual(self.inputs(workbook["Data"]), ["B3", "C3", "B4", "C4"])
        self.assertIn("on: Data", self.text_of(workbook["By store"]))

    def text_of(self, sheet):
        return " ".join(str(cell.value) for row in sheet.iter_rows() for cell in row)

    def test_a_view_of_every_record_is_the_table_itself_with_its_inputs_tinted(self):
        data = {"name": "Data", "columns": [{"name": "Store"}, {"name": "Units", "type": "quantity"}, {"name": "Price", "type": "amount", "unit": "USD"}, {"name": "Sales", "formula": "Units * Price"}], "rows": [["Alpha", 2, 3], ["Beta", 4, 5]]}
        sheet = self.build(declaration(data, [{"title": "By store", "rows": ["Store"], "measures": ["Sales"], "totals": True}]))
        self.assertEqual([other.title for other in sheet.parent.worksheets], ["By store"])
        row = next(row for row in range(1, sheet.max_row) if sheet.cell(row, 1).value == "Alpha")
        self.assertEqual([sheet.cell(row, column).value for column in range(1, 5)], ["Alpha", 2, 3, f"=B{row}*C{row}"])
        self.assertEqual(self.inputs(sheet), [f"B{row}", f"C{row}", f"B{row + 1}", f"C{row + 1}"])
        self.assertEqual([sheet.cell(row + 2, column).value for column in (2, 4)], [None, f"=SUM($D${row}:$D${row + 1})"])
        self.assertIn("Tinted cells are inputs. Change one", self.text_of(sheet))

    def test_single_figures_stand_as_a_short_list_under_the_view_and_are_said_by_name(self):
        data = {"name": "Data", "columns": [{"name": "Store"}, {"name": "Hours", "type": "quantity", "unit": "hours"}], "rows": [["Alpha", 6], ["Beta", 4]]}
        week = {"name": "The week", "columns": [{"name": "Hours open", "formula": "sum(Data.Hours)"}, {"name": "Hours short", "formula": "Hours wanted - Hours open"}], "rows": [[]]}
        view = {"title": "By store", "rows": ["Store"], "measures": ["Hours"], "says": ['The stores opened {Hours open} hours and {if(Hours short > 0, "fell short", "kept up")}.']}
        sheet = self.build({**declaration(data, [view]), "tables": [data, week], "assumptions": [{"name": "Hours wanted", "value": 12, "unit": "hours"}]})
        self.assertEqual([other.title for other in sheet.parent.worksheets], ["By store"])
        rows = [[cell.value for cell in row[:2]] for row in sheet.iter_rows()]
        first = next(index for index, row in enumerate(rows) if row[0] == "The week")
        self.assertEqual([row[0] for row in rows[first + 1:first + 3]], ["Hours open", "Hours short"])
        said = load_workbook(Path(self.directory.name) / "book.xlsx", data_only=True).worksheets[0]["A2"].value
        self.assertEqual(said, "The stores opened 10 hours and fell short.")

    def test_a_long_header_takes_no_more_width_than_its_own_words_need(self):
        sheet = self.source_sheet([["Alpha", 3, 20, "Counted twice by two people on the same afternoon"], ["Beta", 4, 12, "ok"]])
        self.assertLess(sheet.column_dimensions["C"].width, 1.5 * sheet.column_dimensions["B"].width)


if __name__ == "__main__":
    unittest.main()
