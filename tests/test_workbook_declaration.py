import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook

from doc_fixture import OFFICE_ENTRY, RUNTIME_CONTEXT_FILE, run_office, write_json
from host_fixture import FakeHost
from task_context_fixture import environment_with_context, write_context_at


def everything_from_the_sources(body: dict) -> dict:
    return {"answers": {name: {"type": "choice", "choice": "source", "probabilities": {"source": 1.0}} for name in body["questions"]}, "modelName": "jev", "usage": {"costUSD": 0}}


SALES = {"2025": {"Q1": [820, 410], "Q2": [870, 395], "Q3": [905, 450], "Q4": [990, 480]}, "2026": {"Q1": [940, 455], "Q2": [1010, None]}}
SALES_ROWS = [[int(year), quarter, region, value] for year, quarters in SALES.items() for quarter, values in quarters.items() for region, value in zip(["North", "South"], values)]
SALES_TABLE = {"name": "Data", "columns": [{"name": "Year"}, {"name": "Quarter"}, {"name": "Region"}, {"name": "Revenue", "type": "amount", "unit": "USD"}], "rows": SALES_ROWS}


def sales_declaration(views, charts=()):
    return {"kind": "workbook", "language": "en", "tables": [SALES_TABLE], "views": views, "charts": list(charts)}


BY_QUARTER = {"title": "By quarter", "rows": ["Quarter"], "columns": "Year", "measure": "Revenue", "totals": True, "add": [{"name": "YoY", "expression": "percentChange(Revenue, Year)"}]}
BY_REGION = {"title": "By region", "rows": ["Region"], "columns": "Year", "measure": "Revenue", "totals": True, "add": [{"name": "Share", "expression": "share(Revenue, Region)"}]}
BUDGET = {
    "kind": "workbook",
    "tables": [{"name": "Data", "columns": [{"name": "Category"}, {"name": "Budget", "type": "amount", "unit": "USD"}, {"name": "Actual", "type": "amount", "unit": "USD"},
        {"name": "Variance", "type": "amount", "unit": "USD", "formula": "Actual - Budget"}, {"name": "Variance %", "type": "percent", "formula": "(Actual - Budget) / Budget"},
    ], "rows": [["Cloud", 100, 120], ["Travel", 50, None], ["Training", 0, 10]]}],
    "views": [{"title": "Budget vs actual", "rows": ["Category"], "measures": ["Budget", "Actual", "Variance", "Variance %"], "totals": True}],
}


class DeclaredWorkbookFixture(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def create(self, declaration):
        self.view_sheet = [*declaration.get("views", []), *declaration.get("schedules", [])][0]["title"]
        write_json(Path(self.directory.name, "book.workbook.json"), declaration)
        return run_office(["create", "book.xlsx", "book.workbook.json"], self.directory.name)

    def values(self, sheet=None, cell_range=None):
        arguments = ["read", "book.xlsx", "--sheet", sheet or self.view_sheet] + (["--range", cell_range] if cell_range else [])
        return run_office(arguments, self.directory.name)["details"]["range"]["values"]

    def table_rows(self):
        return self.values()[1:]

    def drawn_labels(self):
        chart = run_office(["read", "book.xlsx"], self.directory.name)["details"]["sheets"][0]["charts"][0]
        labels = self.values(cell_range=chart["data"][1].split("!")[1].replace("$", ""))
        return [str(row[0]) for row in labels]

    def formats(self, cell_range, sheet=None):
        details = run_office(["read", "book.xlsx", "--sheet", sheet or self.view_sheet, "--range", cell_range, "--formats"], self.directory.name)["details"]
        return {cell["cell"]: cell.get("numberFormat") for cell in details["range"]["cells"]}


class ViewValueTest(DeclaredWorkbookFixture):
    def test_cells_sum_the_source_rows_of_their_coordinate(self):
        self.create(sales_declaration([BY_QUARTER]))
        rows = self.table_rows()
        self.assertEqual(rows[0][:4], ["Quarter", 2025, 2026, "YoY"])
        self.assertEqual(rows[1][:3], ["Q1", 1230, 1395])
        self.assertEqual(rows[5][:2], ["Total", 5320])

    def test_a_sum_missing_a_value_adds_only_the_values_given_and_says_so(self):
        result = self.create(sales_declaration([BY_QUARTER]))
        rows = self.table_rows()
        self.assertEqual(rows[2][2], 1010)
        self.assertEqual(rows[5][2], 2405)
        view = result["details"]["views"][0]
        self.assertEqual(view["rows"][2][2], "$1,010*")
        self.assertTrue(view["notes"][0].endswith("Revenue (2026 Q2 South)"), view["notes"])

    def test_measures_missing_the_same_records_name_them_once(self):
        columns = [{"name": "Code"}, {"name": "Item"}, {"name": "Site"}, {"name": "Counted", "type": "quantity"}, {"name": "Cost", "type": "amount", "unit": "USD"}]
        rows = [["P-1", "Bolt", "East", 4, 8], ["P-2", "Nut", "East", None, None], ["P-3", "Cap", "West", 2, 6]]
        stock = {"kind": "workbook", "language": "en", "tables": [{"name": "Stock", "columns": columns, "rows": rows}], "views": [{"title": "By site", "rows": ["Site"], "measures": ["Counted", "Cost"]}]}
        view = self.create(stock)["details"]["views"][0]
        self.assertTrue(view["notes"][0].endswith("Not given: Counted, Cost (P-2)"), view["notes"])

    def test_a_word_left_empty_is_no_missing_value_and_a_list_with_none_of_its_own_names_none(self):
        columns = [{"name": "Code"}, {"name": "Cost", "type": "amount", "unit": "USD"}, {"name": "Flag", "type": "text", "formula": 'if(Cost > 7, "Dear", "")'}]
        stock = {"name": "Stock", "columns": columns, "rows": [["P-1", 8], ["P-2", None], ["P-3", 6]]}
        figures = {"name": "Figures", "columns": [{"name": "Mean cost", "type": "amount", "unit": "USD", "formula": "average(Stock.Cost)"}], "rows": [[]]}
        views = self.create({"kind": "workbook", "language": "en", "tables": [stock, figures], "views": [{"title": "Costs", "rows": ["Code"], "measures": ["Cost", "Flag"], "totals": True}]})["details"]["views"]
        counted = "* Only the values given are counted in."
        self.assertEqual([view["notes"][0] for view in views], [f"{counted} Not given: Cost (P-2)", counted])

    def test_a_period_with_no_rows_is_blank(self):
        self.create(sales_declaration([BY_QUARTER]))
        self.assertIsNone(self.table_rows()[4][2])

    def test_year_over_year_compares_only_cells_that_cover_the_same_rows(self):
        self.create(sales_declaration([BY_QUARTER]))
        rows = self.table_rows()
        self.assertAlmostEqual(rows[1][3], 1395 / 1230 - 1)
        self.assertIsNone(rows[2][3])
        self.assertIsNone(rows[5][3])

    def test_a_share_divides_by_its_column_total(self):
        self.create(sales_declaration([BY_REGION]))
        rows = {row[0]: row for row in self.values() if row}
        self.assertAlmostEqual(rows["North"][3], (820 + 870 + 905 + 990) / 5320)
        self.assertEqual(rows["Total"][3], 1)

    def test_a_small_view_stands_under_the_first_on_one_sheet(self):
        by_region = {"title": "By region", "rows": ["Region"], "measures": ["Revenue"], "totals": True}
        result = self.create({**sales_declaration([BY_QUARTER, by_region]), "title": "Sales so far"})
        first_cells = [row[0] for row in self.values()]
        self.assertEqual([view["sheet"] for view in result["details"]["views"]], ["By quarter", "By quarter"])
        self.assertEqual([text for text in first_cells if text in ("Sales so far", "By quarter", "Quarter", "By region", "Region")], ["Sales so far", "By quarter", "Quarter", "By region", "Region"])


class MeasureArithmeticTest(DeclaredWorkbookFixture):
    def test_variance_and_its_percent_are_computed_per_row_and_on_the_total(self):
        self.create(BUDGET)
        rows = self.table_rows()
        self.assertEqual(rows[0][:5], ["Category", "Budget", "Actual", "Variance", "Variance %"])
        self.assertEqual(rows[1][1:4], [100, 120, 20])
        self.assertAlmostEqual(rows[1][4], 0.2)

    def test_a_variance_is_computed_only_over_the_same_records(self):
        self.create(BUDGET)
        rows = self.table_rows()
        self.assertEqual(rows[2][2:5], [None, None, None])
        self.assertEqual(rows[4][2], 130)
        self.assertEqual(rows[4][3:5], [30, 0.3])

    def test_a_zero_budget_leaves_the_percent_blank_instead_of_an_error(self):
        self.create(BUDGET)
        self.assertIsNone(self.table_rows()[3][4])

    def test_the_result_lists_each_blank_input_cell(self):
        result = self.create(BUDGET)
        self.assertEqual(result["details"]["blanks"], [{"field": "Budget vs actual!C4", "label": "Travel Actual"}])

    def test_the_result_shows_each_view_as_it_displays(self):
        result = self.create(sales_declaration([BY_QUARTER]))
        view = result["details"]["views"][0]
        self.assertEqual(view["title"], "By quarter")
        self.assertEqual(view["rows"][1], ["Q1", "$1,230", "$1,395", "13.4%"])
        self.assertEqual(view["rows"][3][2:], ["", ""])


class NumberFormatTest(DeclaredWorkbookFixture):
    def test_formats_follow_each_column_unit_and_each_computed_type(self):
        self.create(BUDGET)
        formats = self.formats("B3:E6")
        self.assertEqual([formats[cell] for cell in ("B3", "B4", "B6")], ['[$$-409]#,##0;"−"[$$-409]#,##0', '#,##0;"−"#,##0', '[$$-409]#,##0;"−"[$$-409]#,##0'])
        self.assertEqual(formats["E3"], '0.0%;"−"0.0%')

    def test_a_unit_is_said_once_and_a_measure_in_another_names_its_own(self):
        units = {"kind": "workbook", "tables": [{"name": "Data", "columns": [{"name": "Item"}, {"name": "Weight", "type": "quantity", "unit": "kg"}, {"name": "Revenue", "type": "amount", "unit": "USD"}], "rows": [["A", 1, 10]]}],
                 "views": [{"title": "By item", "rows": ["Item"], "measures": ["Weight", "Revenue"]}]}
        self.create(units)
        self.assertEqual(self.values()[1], ["Item", "Weight (kg)", "Revenue"])
        units["tables"][0]["columns"][2]["unit"] = "KRW"
        self.create(units)
        self.assertEqual(self.values()[1], ["Item", "Weight (kg)", "Revenue (KRW)"])
        units["tables"][0]["columns"][1] = {"name": "Cost", "type": "amount", "unit": "KRW"}
        units["views"][0]["measures"] = ["Cost", "Revenue"]
        self.create(units)
        self.assertEqual(self.values()[1:3], [["Unit: KRW", None, None], ["Item", "Cost", "Revenue"]])
        units["tables"][0]["columns"][1] = {"name": "Weight", "type": "quantity", "unit": "kg"}
        units["views"][0]["measures"] = ["Revenue"]
        units["tables"][0]["columns"][2]["name"] = units["views"][0]["measures"][0] = "Revenue (KRW)"
        self.create(units)
        self.assertEqual(self.values()[1], ["Item", "Weight (kg)", "Revenue (KRW)"])

    def test_a_numeric_dimension_is_written_as_it_is(self):
        typed_year = {**SALES_TABLE, "columns": [{"name": "Year", "type": "quantity", "role": "dimension"}, *SALES_TABLE["columns"][1:]]}
        self.create({"kind": "workbook", "language": "en", "tables": [typed_year], "views": [BY_QUARTER]})
        formats = self.formats("A3:D3", "Data")
        self.assertIn(formats.get("A3"), (None, "General"))
        self.assertEqual(formats["D3"], '#,##0;"−"#,##0')


class ChartTest(DeclaredWorkbookFixture):
    def test_a_chart_draws_missing_values_as_gaps(self):
        self.create(sales_declaration([BY_QUARTER], [{"view": "By quarter", "type": "line", "title": "Revenue"}]))
        sheet = run_office(["read", "book.xlsx"], self.directory.name)["details"]["sheets"][0]
        self.assertEqual(len(sheet["charts"]), 1)
        series_cells = sheet["charts"][0]["data"][2].split("!")[1].replace("$", "")
        values = self.values(cell_range=series_cells)
        self.assertEqual([row[0] for row in values], [1395, 1010, "#N/A", "#N/A"])

    def test_a_partial_sum_is_drawn_with_the_mark_its_table_carries(self):
        self.create(sales_declaration([BY_QUARTER], [{"view": "By quarter", "type": "column"}]))
        self.assertEqual(self.drawn_labels(), ["Q1", "Q2*", "Q3", "Q4"])

    def test_the_mark_follows_a_partial_sum_when_a_chart_turns_its_series_around(self):
        self.create(sales_declaration([BY_REGION], [{"view": "By region", "type": "line"}]))
        self.assertEqual(self.drawn_labels(), ["2025", "2026*"])

    def test_a_view_with_two_row_dimensions_is_charted_with_joined_labels(self):
        by_year_quarter = {"title": "By year and quarter", "rows": ["Year", "Quarter"], "columns": "Region", "measure": "Revenue"}
        result = self.create(sales_declaration([by_year_quarter], [{"view": "By year and quarter", "type": "line"}]))
        self.assertEqual(result["status"], "ok", result)
        sheet = run_office(["read", "book.xlsx"], self.directory.name)["details"]["sheets"][0]
        category_cells = sheet["charts"][0]["data"][1].split("!")[1].replace("$", "")
        labels = [row[0] for row in self.values(cell_range=category_cells)]
        self.assertEqual(labels[:2], ["2025 Q1", "2025 Q2"])
        self.assertEqual(labels[-1], "2026 Q2")

    def test_a_line_over_periods_never_runs_from_one_member_into_the_next(self):
        self.create(sales_declaration([{"title": "By store", "rows": ["Region", "Quarter"], "measures": ["Revenue"]}], [{"view": "By store", "type": "line", "series": ["Revenue"]}]))
        self.assertEqual(self.drawn_labels(), ["Q1", "Q2*", "Q3", "Q4"])
        sheet = run_office(["read", "book.xlsx"], self.directory.name)["details"]["sheets"][0]
        self.assertEqual(len(sheet["charts"][0]["data"]), 4)


    def test_lines_run_over_the_months_across_a_table_whatever_numbers_its_rows(self):
        sites = {"name": "Meters", "columns": [{"name": "Site"}, {"name": "Month"}, {"name": "Power", "type": "quantity", "unit": "MWh"}], "rows": [[f"Site {site}", month, site * 10 + index] for site in (1, 2) for index, month in enumerate(("Jan", "Feb", "Mar"))]}
        self.create({"kind": "workbook", "language": "en", "tables": [sites], "views": [{"title": "By month", "rows": ["Site"], "columns": "Month", "measure": "Power"}], "charts": [{"view": "By month", "type": "line"}]})
        self.assertEqual(self.drawn_labels(), ["Jan", "Feb", "Mar"])


class PartialPropagationTest(DeclaredWorkbookFixture):
    def test_a_share_of_a_total_missing_an_input_is_marked_on_every_row(self):
        cumulative = {"title": "Share", "rows": ["Region"], "measures": ["Revenue"], "totals": True, "add": [{"name": "Share", "expression": "share(Revenue, Region)"}]}
        result = self.create(sales_declaration([cumulative]))
        shown = result["details"]["views"][0]["rows"]
        self.assertTrue(all(row[2].endswith("*") for row in shown[1:]), shown)

    def test_a_chart_point_summing_a_missing_input_is_marked(self):
        by_period = {"title": "By period", "rows": ["Year", "Quarter"], "measures": ["Revenue"]}
        self.create(sales_declaration([by_period], [{"view": "By period", "type": "line"}]))
        sheet = run_office(["read", "book.xlsx"], self.directory.name)["details"]["sheets"][0]
        series_cells = sheet["charts"][0]["data"][0].split("!")[1].replace("$", "")
        self.assertEqual([row[0] for row in self.values(cell_range=series_cells)][-1], 1010)
        self.assertEqual(self.drawn_labels()[-2:], ["2026 Q1", "2026 Q2*"])

    def test_the_preview_draws_a_missing_point_as_a_gap(self):
        self.create(sales_declaration([BY_QUARTER], [{"view": "By quarter", "type": "line"}]))
        rendered = run_office(["render", "book.xlsx", "--sheet", self.view_sheet], self.directory.name)
        self.assertNotEqual(rendered["status"], "error", rendered)
        preview = Path(self.directory.name, rendered["details"]["preview"]).read_text(encoding="utf-8")
        self.assertEqual(preview.count("<circle"), 6)


class CheckTest(DeclaredWorkbookFixture):
    def test_a_compiled_workbook_passes_check(self):
        self.create(sales_declaration([BY_QUARTER, BY_REGION], [{"view": "By quarter", "type": "line"}]))
        result = run_office(["check", "book.xlsx"], self.directory.name)
        self.assertEqual([issue["message"] for issue in result["issues"]], [])


class DeclarationErrorTest(DeclaredWorkbookFixture):
    def test_a_measure_named_where_a_dimension_belongs_is_refused(self):
        result = self.create(sales_declaration([{**BY_QUARTER, "columns": "Revenue"}]))
        self.assertEqual(result["issues"][0]["code"], "DECLARATION_INVALID")

    def test_an_unknown_column_names_the_ones_that_exist(self):
        result = self.create(sales_declaration([{**BY_QUARTER, "rows": ["Month"]}]))
        self.assertIn("Year, Quarter, Region, Revenue", result["issues"][0]["message"])


class UnevenComparisonTest(DeclaredWorkbookFixture):
    BY_YEAR = {"title": "By year", "rows": ["Year"], "measures": ["Revenue"]}
    GROWTH = {"name": "Growth", "expression": "percentChange(Revenue, Year)"}

    def assert_nothing_about_coverage_is_written(self, result):
        self.assertEqual([note for view in result["details"]["views"] for note in view.get("notes", []) if not note.startswith("*")], [])

    def test_a_change_between_unevenly_covered_periods_is_blank_and_reported_outside_the_sheet(self):
        for view, member in ((BY_QUARTER, "Total 2026"), ({**self.BY_YEAR, "add": [self.GROWTH]}, "2026")):
            with self.subTest(view=view["title"]):
                result = self.create(sales_declaration([view]))
                self.assertEqual([issue["code"] for issue in result["issues"]], ["COMPARISON_LEFT_BLANK"])
                self.assertIn(f"blank for {member}", result["issues"][0]["message"])
                self.assert_nothing_about_coverage_is_written(result)

    def test_figures_shown_without_a_comparison_raise_nothing(self):
        result = self.create(sales_declaration([{"title": "By year", "rows": ["Year"], "columns": "Region", "measure": "Revenue", "totals": True}]))
        self.assertEqual(result["issues"], [])
        self.assert_nothing_about_coverage_is_written(result)

    def test_transactions_of_uneven_number_are_still_compared(self):
        orders = {"name": "Orders", "columns": [{"name": "Month"}, {"name": "Customer"}, {"name": "Amount", "type": "amount", "unit": "USD"}], "rows": [["2026-01", "A", 10], ["2026-02", "B", 20], ["2026-02", "C", 10], ["2026-02", "A", 5]]}
        by_month = {"title": "By month", "rows": ["Month"], "measures": ["Amount"], "add": [{"name": "Change", "expression": "percentChange(Amount, Month)"}]}
        result = self.create({"kind": "workbook", "language": "en", "tables": [orders], "views": [by_month]})
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["details"]["views"][0]["rows"][2], ["2026-02", "$35", "250.0%"])


BUDGET_CSV = "category,month,budget,actual\nCloud,2026-07,100,120\nTravel,2026-07,50,\n"
BUDGET_COLUMNS = [{"name": "category"}, {"name": "month"}, {"name": "budget", "type": "amount", "unit": "USD"}, {"name": "actual", "type": "amount", "unit": "USD"}]
BUDGET_VIEW = {"title": "By category", "rows": ["category"], "measures": ["budget", "actual"], "totals": True}


class AttachedTableTest(DeclaredWorkbookFixture):
    def create_with_attachment(self, table, attachment_name="budget.csv", text=BUDGET_CSV):
        attachment = Path(self.directory.name, "attachments", attachment_name)
        attachment.parent.mkdir()
        attachment.write_text(text, encoding="utf-8")
        facts = {"requester": {"name": "이샘플", "email": "sample@example.com"}, "today": "2026-10-04", "attachments": [{"name": attachment_name, "path": str(attachment)}]}
        context_path = write_context_at(Path(self.directory.name, "context.json"), facts)
        write_json(Path(self.directory.name, "book.workbook.json"), {"kind": "workbook", "language": "en", "tables": [table], "views": [BUDGET_VIEW]})
        environment = environment_with_context(context_path)
        completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), "create", "book.xlsx", "book.workbook.json"], capture_output=True, text=True, cwd=self.directory.name, env=environment)
        return json.loads(completed.stdout)

    def test_an_attached_csv_typed_into_rows_is_refused_and_csv_path_named(self):
        result = self.create_with_attachment({"name": "Data", "columns": BUDGET_COLUMNS, "rows": [["Cloud", "2026-07", 100, 120], ["Travel", "2026-07", 50, None]]})
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["issues"][0]["code"], "DECLARATION_INVALID")
        self.assertIn("budget.csv", result["issues"][0]["message"])
        self.assertIn('"csvPath"', result["issues"][0]["suggestion"])

    def test_an_attached_csv_read_through_csv_path_compiles(self):
        result = self.create_with_attachment({"name": "Data", "columns": BUDGET_COLUMNS, "csvPath": "attachments/budget.csv"})
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["details"]["blanks"], [])
        self.assertEqual(result["details"]["views"][0]["rows"][-1], ["Total", "", "$150", "$120*"])

    def test_an_attached_tsv_is_read_with_tabs(self):
        result = self.create_with_attachment({"name": "Data", "columns": BUDGET_COLUMNS, "csvPath": "attachments/budget.tsv"}, "budget.tsv", BUDGET_CSV.replace(",", "\t"))
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(self.values("By category")[2][:4], ["Cloud", "2026-07", 100, 120])


class DeclarationOnlyTest(DeclaredWorkbookFixture):
    def test_a_workbook_spec_with_sheets_is_refused_for_the_declaration(self):
        write_json(Path(self.directory.name, "spec.json"), {"sheets": [{"title": "S", "rows": [["a", "b"], [1, "=A2*2"]]}]})
        result = run_office(["create", "book.xlsx", "spec.json"], self.directory.name)
        self.assertEqual(result["issues"][0]["code"], "DECLARATION_REQUIRED")
        self.assertFalse(Path(self.directory.name, "book.xlsx").exists())

    def test_a_csv_is_not_typed_into_a_new_workbook(self):
        Path(self.directory.name, "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        result = run_office(["create", "book.xlsx", "data.csv"], self.directory.name)
        self.assertEqual(result["issues"][0]["code"], "DECLARATION_REQUIRED")
        self.assertIn("csvPath", result["issues"][0]["message"])


class CompiledCellsTest(DeclaredWorkbookFixture):
    def apply(self, operations, *extra):
        write_json(Path(self.directory.name, "ops.json"), operations)
        return run_office(["apply", "book.xlsx", "ops.json", *extra], self.directory.name)

    def test_create_records_the_declaration_and_its_compiled_ranges_beside_the_workbook(self):
        self.create(BUDGET)
        source = json.loads(Path(self.directory.name, "book.xlsx.source.json").read_text(encoding="utf-8"))
        self.assertEqual(source["declaration"], str(Path(self.directory.name, "book.workbook.json").resolve()))
        self.assertIn({"sheet": "Budget vs actual", "range": "A2:E9"}, source["compiled"])
        self.assertEqual(source["blanks"], [{"field": "Budget vs actual!C4", "label": "Travel Actual"}])

    def test_create_records_what_the_workbook_holds_beside_it(self):
        self.create(sales_declaration([BY_QUARTER], [{"view": "By quarter", "type": "line", "title": "Revenue trend"}]))
        source = json.loads(Path(self.directory.name, "book.xlsx.source.json").read_text(encoding="utf-8"))
        table = source["tables"][0]
        self.assertEqual((table["name"], table["columns"], table["rowCount"]), ("Data", ["Year", "Quarter", "Region", "Revenue"], len(SALES_ROWS)))
        self.assertEqual((len(table["rows"]), table["rows"][0]), (len(SALES_ROWS), ["2025", "Q1", "North", "$820"]))
        self.assertEqual(source["views"][0]["title"], "By quarter")
        self.assertEqual(source["views"][0]["rows"][1], ["Q1", "$1,230", "$1,395", "13.4%"])
        self.assertEqual(source["charts"], [{"view": "By quarter", "type": "line", "title": "Revenue trend"}])

    def deliver(self, task):
        context_path = Path(self.directory.name, task, RUNTIME_CONTEXT_FILE)
        write_context_at(context_path, {"requester": {"name": "이샘플"}, "today": "2026-10-04"})
        with FakeHost(decide=everything_from_the_sources):
            completed = subprocess.run([sys.executable, str(OFFICE_ENTRY), "delivery-check", "book.xlsx"], capture_output=True, text=True, cwd=self.directory.name, env=environment_with_context(context_path), check=True)
        return json.loads(completed.stdout)

    def holds_delivered(self, task):
        self.deliver(task)
        return json.loads(Path(self.directory.name, "book.xlsx.meta.json").read_text(encoding="utf-8"))["holds"]

    def test_a_delivered_workbook_is_kept_with_the_declaration_it_was_made_from(self):
        self.create(sales_declaration([BY_QUARTER]))
        declared = Path(self.directory.name, "book.workbook.json").read_bytes()
        kept = Path(self.deliver("first")["summary"].partition("is kept in ")[2])
        self.addCleanup(shutil.rmtree, kept)
        self.assertEqual((kept / "book.workbook.json").read_bytes(), declared)
        self.assertEqual((kept / "book.xlsx").read_bytes(), Path(self.directory.name, "book.xlsx").read_bytes())

    def test_the_metadata_beside_the_workbook_holds_what_its_snapshot_says_it_holds(self):
        self.create(sales_declaration([BY_QUARTER], [{"view": "By quarter", "type": "line", "title": "Revenue trend"}]))
        source = json.loads(Path(self.directory.name, "book.xlsx.source.json").read_text(encoding="utf-8"))
        self.assertEqual(self.holds_delivered("first"), {name: source[name] for name in ("tables", "views", "charts", "blanks")})

    def test_a_follow_up_is_told_what_left_the_version_delivered_before_it(self):
        self.create(sales_declaration([BY_QUARTER, BY_REGION]))
        self.assertNotIn("comparedWithTheVersionDeliveredBefore", self.holds_delivered("first"))
        self.create(sales_declaration([BY_QUARTER]))
        for attempt in ("first try", "second try"):
            with self.subTest(attempt):
                comparison = self.holds_delivered("follow-up")["comparedWithTheVersionDeliveredBefore"]
                self.assertEqual((comparison["itHad"], comparison["itHasNow"]), ("1 tables, 2 views", "1 tables, 1 views"))
                self.assertIn("By region", comparison["removedFrom"]["views 2"])
                self.assertEqual(comparison["addedTo"], {})

    def test_apply_refuses_to_write_into_a_compiled_view(self):
        self.create(BUDGET)
        before = Path(self.directory.name, "book.xlsx").read_bytes()
        result = self.apply([{"op": "set_cell", "sheet": "Budget vs actual", "cell": "C4", "value": 125}])
        self.assertEqual(result["issues"][0]["code"], "COMPILED_CELLS")
        self.assertIn("Budget vs actual!C4", result["issues"][0]["message"])
        self.assertIn("book.workbook.json", result["issues"][0]["suggestion"])
        self.assertEqual(Path(self.directory.name, "book.xlsx").read_bytes(), before)

    def test_apply_refuses_to_fill_a_declared_blank_input(self):
        self.create(BUDGET)
        result = self.apply([{"op": "set_cell", "sheet": "Budget vs actual", "cell": "C4", "value": "집계 전"}])
        self.assertEqual(result["issues"][0]["code"], "COMPILED_CELLS")
        self.assertIn("Budget vs actual!C4", result["issues"][0]["message"])

    def test_apply_refuses_to_shift_compiled_rows(self):
        self.create(BUDGET)
        result = self.apply([{"op": "insert_rows", "sheet": "Budget vs actual", "at": 2, "count": 1}])
        self.assertEqual(result["issues"][0]["code"], "COMPILED_CELLS")

    def test_apply_refuses_to_rename_a_compiled_sheet(self):
        self.create(BUDGET)
        result = self.apply([{"op": "rename_sheet", "sheet": "Budget vs actual", "name": "요약"}])
        self.assertEqual(result["issues"][0]["code"], "COMPILED_CELLS")
        self.assertIn("sheet Budget vs actual", result["issues"][0]["message"])

    def test_apply_still_formats_compiled_cells_and_writes_outside_them(self):
        self.create(BUDGET)
        result = self.apply([
            {"op": "format_range", "sheet": "Budget vs actual", "range": "A2:E2", "bold": True},
            {"op": "add_sheet", "name": "Notes"},
            {"op": "set_cell", "sheet": "Notes", "cell": "A1", "value": "memo"},
        ])
        self.assertNotEqual(result["status"], "error", result)
        self.assertTrue(Path(self.directory.name, "book.xlsx.source.json").is_file())

    CHECKS = [["Checks against the bank"], [], ["Week", "Paid in", "Charges", "Net"], [1, 1200, 35.5, "=B4-C4"], [2, 980, 12, "=B5-C5"], ["Total", "=SUM(B4:B5)", "=SUM(C4:C5)", "=SUM(D4:D5)"], [], ["The bank posts card payments two days after the sale."]]

    def styles_of(self, sheet):
        return {cell.coordinate: cell.style for row in load_workbook(Path(self.directory.name, "book.xlsx"))[sheet].iter_rows() for cell in row if cell.value is not None}

    def test_a_sheet_added_by_hand_takes_the_look_of_the_workbook(self):
        self.create(BUDGET)
        result = self.apply([{"op": "add_sheet", "name": "Checks"}, {"op": "set_range", "sheet": "Checks", "cell": "A1", "values": self.CHECKS}])
        self.assertEqual((result["status"], result["details"]["handMade"]), ("ok", ["Checks"]))
        dressed = self.styles_of("Checks")
        self.assertEqual({dressed[cell] for cell in ("A3", "B3", "D3")}, {"Column Header"})
        self.assertEqual([dressed[cell] for cell in ("A1", "B4", "D4", "D6", "A8")], ["Title", "Input", "Row", "Total", "Explanatory Text"])
        self.assertEqual(self.apply([{"op": "set_cell", "sheet": "Checks", "cell": "A10", "value": "Checked by hand."}])["details"]["handMade"], ["Checks"])
        self.assertEqual(self.styles_of("Checks")["A10"], "Explanatory Text")

    def test_an_added_sheet_refuses_a_look_of_its_own_and_takes_a_named_style(self):
        self.create(BUDGET)
        added = [{"op": "add_sheet", "name": "Checks"}, {"op": "set_range", "sheet": "Checks", "cell": "A1", "values": self.CHECKS}]
        painted = self.apply([*added, {"op": "format_range", "sheet": "Checks", "range": "A3:D3", "fill": "1F3864"}])
        self.assertEqual([(issue["code"], issue["location"]) for issue in painted["issues"]], [("LOOK_FIXED", "ops[2].fill")])
        self.assertEqual(self.apply([*added, {"op": "format_range", "sheet": "Checks", "range": "A5:D5", "style": "subtotal"}])["status"], "ok")
        self.assertEqual(self.styles_of("Checks")["D5"], "Subtotal")

    def test_a_sheet_a_person_added_keeps_their_look(self):
        self.create(BUDGET)
        path = Path(self.directory.name, "book.xlsx")
        workbook = load_workbook(path)
        workbook.create_sheet("Mine")["A1"] = "Mine"
        workbook.save(path)
        result = self.apply([{"op": "set_cell", "sheet": "Mine", "cell": "A2", "value": 3}, {"op": "format_range", "sheet": "Mine", "range": "A1", "fill": "1F3864"}])
        self.assertNotIn("handMade", result["details"])
        self.assertEqual(self.styles_of("Mine")["A1"], "Normal")


if __name__ == "__main__":
    unittest.main()
