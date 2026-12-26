import copy
import datetime
from pathlib import Path
import tempfile
import unittest

from doc_fixture import run_office
from core.number_format import displayed
from core.office_result import OfficeFailure
from sheet.compile_workbook import compile_declaration
from test_workbook_reading import CompiledOnce


CREW = {"name": "Crew", "columns": [{"name": "Worker"}, {"name": "Trade"}, {"name": "Hourly rate", "type": "amount", "unit": "GBP"}], "rows": [["Dana Sample", "Bricklayer", 20], ["Lee Example", "Labourer", 15]]}
SHIFTS = {
    "name": "Time sheet",
    "columns": [
        {"name": "Day", "type": "date"}, {"name": "Worker"}, {"name": "Hours", "type": "quantity", "unit": "hours"}, {"name": "Billed", "type": "amount", "unit": "GBP"},
        {"name": "Pay", "formula": "Hours * Crew.Hourly rate"}, {"name": "Margin", "formula": "Billed - Pay"}, {"name": "Margin rate", "formula": "Margin / Billed"},
        {"name": "Overtime", "formula": "max(Hours - Overtime from, 0)"},
    ],
    "rows": [["2027-04-05", "Dana Sample", 8, 300], ["2027-04-05", "Lee Example", 6, 100], ["2027-04-06", "Dana Sample", 2, 100]],
}
WORKERS = {"name": "Workers", "columns": [{"name": "Worker"}, {"name": "Paid", "formula": "sum(Time sheet.Pay)"}, {"name": "Trade", "formula": "Crew.Trade"}], "rows": [["Dana Sample"], ["Lee Example"]]}
PAY = {
    "kind": "workbook", "language": "en", "title": "Crew pay", "tables": [CREW, SHIFTS, WORKERS],
    "assumptions": [{"name": "Overtime from", "value": 8, "unit": "hours"}],
    "views": [{"title": "Crew pay", "table": "Time sheet", "rows": ["Worker"], "measures": ["Hours", "Billed", "Pay", "Margin rate"], "totals": True}, {"title": "By trade", "table": "Workers", "rows": ["Worker"], "measures": ["Trade", "Paid"], "totals": True}],
}


def table_of(*columns, rows, name="Lines"):
    return {"name": name, "columns": list(columns), "rows": rows}


def workbook_of(*tables, **parts):
    first = tables[0]
    return {"kind": "workbook", "language": "en", "tables": list(tables), "views": [{"title": "Shown", "measures": [first["columns"][-1]["name"]]}], **parts}


def compiled_table(declaration, name="Lines"):
    return next(table for table in compile_declaration(declaration).tables if table.name == name)


def computed(formula, *columns, rows, others=(), **parts):
    table = compiled_table(workbook_of(table_of(*columns, {"name": "Result", "formula": formula, **parts.pop("result", {})}, rows=rows), *others, **parts))
    return [table.formulas[(position, "Result")] for position in range(len(rows))], [row[-1] for row in table.rows], table


ITEM, QUANTITY, PRICE = {"name": "Item"}, {"name": "Quantity", "type": "quantity"}, {"name": "Unit price", "type": "amount", "unit": "USD"}


class TotalledTest(unittest.TestCase):
    def total_of(self, formula, *others):
        shops = table_of({"name": "Shop"}, {"name": "Region"}, {"name": "Visits", "type": "quantity"}, {"name": "Orders", "type": "quantity"}, *others, {"name": "Result", "formula": formula}, rows=[["Alder", "North", 40, 10], ["Birch", "South", 60, 30], ["Cedar", "North", 0, 0]])
        rent = [{"name": "Rent", "value": 900, "type": "amount", "unit": "GBP"}] if "Rent" in formula else []
        declaration = workbook_of(shops, assumptions=rent, views=[{"title": "Shown", "rows": ["Shop"], "measures": ["Visits", "Result"], "totals": True}])
        placed = compile_declaration(declaration).views[0]
        return placed.values.get((placed.total_row, placed.last_column))

    def test_a_ratio_guarded_against_zero_is_worked_out_again_for_the_total(self):
        for formula in ("if(Visits = 0, 0, Orders / Visits)", "if(Visits <> 0, Orders / Visits, 0)", "IFERROR(Orders / Visits, 0)"):
            with self.subTest(formula=formula):
                self.assertAlmostEqual(float(self.total_of(formula)), 40 / 100)

    def test_a_share_of_one_amount_by_a_count_of_the_rows_adds_up(self):
        self.assertEqual(self.total_of('if(Region = "North", Rent / COUNTIFS(Region, "North"), 0)'), 900)
        self.assertIsNone(self.total_of("Rent / COUNTIFS(Region, Region)"))


    def test_money_in_a_table_stays_exact_and_says_when_its_rounded_lines_miss_the_total(self):
        lines = table_of({"name": "Batch"}, {"name": "Pieces", "type": "quantity"}, {"name": "Cost", "type": "amount", "unit": "KRW"}, {"name": "Cost per piece", "formula": "Cost / Pieces"}, {"name": "Pay", "type": "amount", "unit": "KRW", "formula": "Pieces * Rate"}, rows=[["A", 3, 100], ["B", 5, 200]])
        declaration = workbook_of(lines, assumptions=[{"name": "Rate", "value": 47.5, "type": "amount", "unit": "KRW"}], views=[{"title": "Pay", "rows": ["Batch"], "measures": ["Cost per piece", "Pay"], "totals": True}])
        placed = compile_declaration(declaration).views[0]
        pay = [placed.values[(row, placed.last_column)] for row in placed.rows_with_total]
        self.assertEqual(pay, [142.5, 237.5, 380])
        self.assertEqual([placed.cells[(row, 1)] for row in placed.note_rows], ["Amounts are shown rounded, so the lines may not add up to the total exactly."])

    def test_an_amount_read_once_for_each_row_adds_up_and_one_read_twice_does_not(self):
        areas = table_of({"name": "Unit"}, {"name": "Area", "type": "quantity", "unit": "m2"}, rows=[["A", 40], ["B", 60]], name="Areas")
        view = {"title": "Shown", "rows": ["Unit"], "measures": ["Area"], "totals": True}
        for members, total in ((["A", "B"], 100), (["A", "A", "B"], None)):
            bills = table_of({"name": "Bill"}, {"name": "Unit"}, {"name": "Area", "formula": "Areas.Area"}, rows=[[f"Bill {index}", member] for index, member in enumerate(members)], name="Bills")
            placed = compile_declaration(workbook_of(areas, bills, views=[view | {"table": "Bills", "rows": ["Bill"]}])).views[0]
            with self.subTest(members=members):
                self.assertEqual(placed.values.get((placed.total_row, placed.last_column)), total)


class TypedSumTest(unittest.TestCase):
    def issues(self, value):
        parts = table_of({"name": "Part"}, PRICE, {"name": "Share", "formula": "Unit price / Parts total"}, rows=[["Frame", 210.4], ["Wheel", 88.25], ["Chain", 19.9]], name="Parts")
        return compile_declaration(workbook_of(parts, assumptions=[{"name": "Parts total", "value": value, "type": "amount", "unit": "USD"}])).issues

    def test_a_typed_figure_that_a_column_adds_up_to_is_pointed_out(self):
        issue, = self.issues(318.55)
        self.assertEqual((issue.kind.code, "sum(Parts.Unit price)" in issue.message), ("TYPED_SUM", True))
        self.assertEqual(self.issues(318.5), [])

    def test_a_figure_typed_for_one_member_is_pointed_out_too(self):
        parts = table_of({"name": "Bike"}, {"name": "Part"}, PRICE, rows=[["Tourer", "Frame", 210.4], ["Tourer", "Chain", 19.95], ["Racer", "Frame", 640]], name="Parts")
        bikes = table_of({"name": "Bike"}, {"name": "Parts cost", "type": "amount", "unit": "USD"}, rows=[["Tourer", 230.35], ["Racer", 640]], name="Bikes")
        issue, = compile_declaration(workbook_of(parts, bikes)).issues
        self.assertIn("Tourer Parts cost is sum(Parts.Unit price)", issue.message)
        self.assertNotIn("Racer", issue.message)

    def test_records_of_an_attached_table_are_not_typed_out_beside_it(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "readings.csv")
            path.write_text("Day,Meter,Reading\n1,North,410\n2,North,455\n3,North,502\n", encoding="utf-8")
            columns = [{"name": "Day"}, {"name": "Meter"}, {"name": "Reading", "type": "quantity"}]
            readings = {"name": "Readings", "columns": columns, "csvPath": str(path)}
            worked_out = table_of(*columns, {"name": "Used", "type": "quantity"}, rows=[[1, "North", 410, None], [2, "North", 455, 45], [3, "North", 502, 47]], name="Usage")
            with self.assertRaises(OfficeFailure) as raised:
                compile_declaration(workbook_of(readings, worked_out))
        issue = raised.exception.issues[0]
        self.assertEqual(issue.location, "declaration.tables[1].rows")
        self.assertIn("give Readings a formula column", issue.suggestion)

    def test_figures_of_different_columns_are_added_up_in_a_table_of_one_row(self):
        parts = table_of({"name": "Part"}, PRICE, rows=[["Frame", 210], ["Wheel", 88]], name="Parts")
        with self.assertRaises(OfficeFailure) as raised:
            compile_declaration(workbook_of(parts, table_of({"name": "Kind"}, {"name": "Sum", "formula": "sum(Parts.Unit price)"}, rows=[["Labour"], ["Material"]], name="Kinds")))
        self.assertIn("a table of one row", raised.exception.issues[0].suggestion)


class RefusedFormulaTest(unittest.TestCase):
    def refusal(self, formula, name="Time sheet"):
        declaration = copy.deepcopy(PAY)
        table = next(table for table in declaration["tables"] if table["name"] == name)
        table["columns"].append({"name": "Result", "formula": formula})
        with self.assertRaises(OfficeFailure) as raised:
            compile_declaration(declaration)
        return raised.exception.issues[0]

    def test_each_wrong_formula_is_refused_with_what_to_write(self):
        cases = {
            "C7 * 2": "C7 is a cell address",
            "$C$7 * 2": "never a cell address, a sheet or a range",
            "Hours * Rate": "'Rate' is not a name this workbook declares",
            "Hours * Hourly rte": "'Hourly rte' is not a name this workbook declares",
            "Hours * Hourly rate": "write Crew.Hourly rate",
            "Hours * Workers.Paid + Result": "Result reads Result",
            "fetch(Hours)": "'fetch' is neither one of",
            "OFFSET(Hours, 1, 0)": "works on cell positions or chance",
            "round(Hours, 1, 2)": "takes 1 to 2 arguments, not 3",
            "Hours > Overtime from": "a comparison is true or false and no figure",
            "sum(Hours * Billed)": "sum() takes one column of a table",
            "LOOKUP(-1, Hours, Hours)": "gives #N/A",
        }
        for formula, message in cases.items():
            with self.subTest(formula=formula):
                issue = self.refusal(formula)
                self.assertIn(message, issue.message)
                self.assertEqual((issue.kind.code, issue.location), ("DECLARATION_INVALID", "declaration.tables[1].columns[8].formula"))

    def test_a_table_read_by_name_needs_the_shared_column_and_one_row_per_name(self):
        self.assertIn("'Worker'", self.refusal("Time sheet.Hours", "Crew").message)
        self.assertIn("Overtime", self.refusal("Overtime", "Crew").message)

    def test_a_cell_given_to_a_computed_column_is_refused(self):
        declaration = copy.deepcopy(PAY)
        declaration["tables"][1]["rows"][0].append(160)
        with self.assertRaises(OfficeFailure) as raised:
            compile_declaration(declaration)
        self.assertIn("5 cells for 4 typed columns (Day, Worker, Hours, Billed); a column with a formula takes no cell", str(raised.exception.issues[0].message))


class NameTest(unittest.TestCase):
    def test_labels_are_matched_as_they_are_written(self):
        columns = [{"name": "품목"}, {"name": "1인 원가", "type": "amount", "unit": "KRW"}, {"name": "1인 원가율", "type": "percent"}, {"name": "Pick-up fee", "type": "amount", "unit": "KRW"}]
        for formula, value in {"1인 원가 * 1인 원가율": 500, "1인 원가 - Pick-up fee": 800, "= `1인 원가`*2": 2000, "Lines.1인 원가 / 4": 250}.items():
            with self.subTest(formula=formula):
                self.assertEqual(computed(formula, *columns, rows=[["흙", 1000, "50%", 200]])[1], [value])


    def test_a_name_written_as_code_is_refused_with_the_words_to_write(self):
        def refusal(*names):
            columns = [{"name": name} for name in names]
            with self.assertRaises(OfficeFailure) as raised:
                compile_declaration({"kind": "workbook", "tables": [table_of(*columns, rows=[["x"] * len(names)])]})
            return raised.exception.issues[0]

        self.assertEqual(refusal("Site", "work_date").location, "declaration.tables[0].columns[1].name")
        self.assertIn("'Work date'", refusal("Site", "work_date").suggestion)
        self.assertIn("'Hourly VAT rate'", refusal("hourlyVATRate", "netPay", "Site").suggestion)
        for names in (("Site", "YouTube"), ("LS-202", "VAT")):
            compile_declaration({"kind": "workbook", "tables": [table_of(*({"name": name} for name in names), rows=[["x", "y"]])]})


    def test_a_rate_per_something_keeps_its_currency_and_enough_digits(self):
        runs = table_of({"name": "Route"}, {"name": "Paid", "type": "amount", "unit": "GBP"}, {"name": "Distance", "type": "quantity", "unit": "km"}, {"name": "Cost per km", "type": "amount", "unit": "GBP per km", "formula": "Paid / Distance"}, {"name": "Planned", "formula": "Cost per km * Distance"}, rows=[["North", 30, 250], ["South", 41, 300]])
        compiler = compile_declaration({"kind": "workbook", "tables": [runs]})
        table = compiler.tables[0]
        self.assertEqual([table.header(column) for column in table.columns[1:]], ["Paid (GBP)", "Distance (km)", "Cost per km (GBP)", "Planned (GBP)"])
        self.assertEqual(displayed(float(table.rows[0][3]), table.cell_format(0, table.named("Cost per km")).code).text, "£0.12")


    def test_a_mark_finds_the_lowest_row_and_follows_it(self):
        yields = table_of({"name": "Batch"}, {"name": "Yield", "type": "percent"}, rows=[["One", 0.91], ["Two", 0.84], ["Three", 0.88]])
        view = {"title": "Yields", "rows": ["Batch"], "measures": ["Yield"], "marks": [{"when": "Yield = lowest(Yield)"}]}
        mark, = compile_declaration({"kind": "workbook", "tables": [yields], "views": [view]}).views[0].marks
        self.assertEqual(mark.marked, ["Two"])
        self.assertRegex(mark.formula, r"MIN\(\$B\$\d+:\$B\$\d+\)")

    def test_a_mark_on_a_rate_holds_wherever_the_rate_stands(self):
        rate = {"name": "Reject rate", "formula": "Rejects / Made"}
        shifts = table_of({"name": "Line"}, {"name": "Shift"}, {"name": "Made", "type": "quantity"}, {"name": "Rejects", "type": "quantity"}, rate, rows=[["A", "Early", 100, 9], ["A", "Late", 900, 11], ["B", "Early", 500, 5]], name="Shifts")
        lines = table_of({"name": "Line"}, {"name": "Made", "formula": "sum(Shifts.Made)"}, {"name": "Rejects", "formula": "sum(Shifts.Rejects)"}, rate, rows=[["A"], ["B"]], name="By line")
        view = {"title": "By line", "table": "By line", "rows": ["Line"], "measures": ["Made", "Reject rate"], "marks": [{"when": "Reject rate > Limit"}, {"when": "Made < 600"}]}
        compiler = compile_declaration(workbook_of(shifts, lines, assumptions=[{"name": "Limit", "value": "5%", "type": "percent"}], views=[view]))
        self.assertEqual([mark.marked for mark in compiler.views[0].marks], [[], ["B"]])
        mark, = compiler.table_marks["Shifts"]
        self.assertEqual((mark.marked, mark.range), (["A Early"], "E3:E5"))
        self.assertRegex(mark.formula, r"^=AND\(ISNUMBER\(E3\),E3>'By line'!\$B\$\d+\)$")

    def test_a_total_reaches_every_row_it_adds_up(self):
        rows = [{"name": "Sales", "formula": "Price"}, {"name": "Rent", "formula": "Lease"}, {"name": "Profit", "formula": "Sales - Rent", "total": True}, {"name": "Cash", "formula": "previous(Cash, 0) + Profit"}]
        declaration = {"kind": "workbook", "assumptions": [{"name": name, "value": value, "type": "amount", "unit": "EUR"} for name, value in (("Price", 900), ("Lease", 400))], "schedules": [{"title": "Plan", "firstPeriod": "2027-01", "periods": 3, "rows": rows}]}
        placed, = compile_declaration(declaration).views
        self.assertEqual([placed.values.get((row, placed.total_column)) for row in placed.body_rows], [2700, 1200, 1500, None])


class WrittenFormulaTest(unittest.TestCase):
    def test_what_a_formula_reads_decides_what_is_written(self):
        prices = table_of(ITEM, {"name": "Price", "type": "amount", "unit": "USD"}, rows=[["Pen", 2], ["Ink", 5]], name="Prices")
        rises = table_of(ITEM, {"name": "Rise", "type": "percent"}, rows=[["Ink", "10%"]], name="Rises")
        rows = [["Pen", 3], ["Ink", 4]]
        cases = {
            "Quantity * Prices.Price": ("=B3*INDEX('Prices'!$B$3:$B$4,MATCH(A3,'Prices'!$A$3:$A$4,0))", [6, 20]),
            "Quantity * (1 + IFERROR(Rises.Rise, 0))": ("=B3*(1+IFERROR(INDEX('Rises'!$B$3:$B$3,MATCH(A3,'Rises'!$A$3:$A$3,0)),0))", [3, 4.4]),
            "Quantity / sum(Quantity)": ("=B3/SUM('Lines'!$B$3:$B$4)", [3 / 7, 4 / 7]),
            "RANK(Quantity, Quantity)": ("=RANK(B3,'Lines'!$B$3:$B$4)", [2, 1]),
            "ROUNDUP(Quantity / 3, 0)": ("=ROUNDUP(B3/3,0)", [1, 2]),
            'if(Quantity > 3, "many", "few")': ('=IF(B3>3,"many","few")', ["few", "many"]),
            'Item & " x" & Quantity': ('=A3&" x"&B3', ["Pen x3", "Ink x4"]),
        }
        for formula, (written, values) in cases.items():
            with self.subTest(formula=formula):
                formulas, found, _ = computed(formula, ITEM, QUANTITY, rows=rows, others=(prices, rises))
                self.assertEqual(formulas[0], written)
                for value, expected in zip(found, values):
                    self.assertAlmostEqual(value, expected) if isinstance(expected, float) else self.assertEqual(value, expected)

    def test_a_table_of_one_row_adds_up_whole_tables_and_is_read_from_anywhere(self):
        lines = table_of(ITEM, QUANTITY, rows=[["Rope", 2], ["Tar", 3]])
        totals = table_of({"name": "Case"}, {"name": "Pieces", "formula": "sum(Lines.Quantity)"}, rows=[["All"]], name="Totals")
        shares = table_of(ITEM, {"name": "Share", "formula": "Lines.Quantity / Totals.Pieces"}, rows=[["Rope"], ["Tar"]], name="Shares")
        declaration = workbook_of(lines, totals, shares)
        self.assertEqual(compiled_table(declaration, "Totals").rows, [["All", 5]])
        self.assertEqual([round(float(row[1]), 2) for row in compiled_table(declaration, "Shares").rows], [0.4, 0.6])

    def test_a_running_balance_reads_the_row_above(self):
        formulas, values, table = computed("previous(Result, Opening) + Quantity", ITEM, QUANTITY, rows=[["Mon", 5], ["Tue", -2]], assumptions=[{"name": "Opening", "value": 10}])
        self.assertEqual((formulas, values), (["='Shown'!$B$3+B3", "=C3+B4"], [15, 13]))
        self.assertFalse(table.named("Result").adds_up)

    def test_the_row_above_may_be_the_one_of_the_same_member(self):
        formulas, values, _ = computed("Quantity - previous(Quantity, 0, Item)", ITEM, QUANTITY, rows=[["North meter", 5], ["South meter", 40], ["North meter", 8], ["South meter", 45]])
        self.assertEqual((formulas[2:], values), (["=B5-B3", "=B6-B4"], [5, 40, 3, 5]))

    def test_a_table_with_two_keys_is_read_by_both(self):
        size, material = {"name": "Size"}, {"name": "Material"}
        prices = table_of(size, material, {"name": "Price", "type": "amount", "unit": "USD"}, rows=[["S", "Oak", 4], ["S", "Ash", 3], ["L", "Oak", 9]], name="Prices")
        _, values, _ = computed("Prices.Price", ITEM, size, material, rows=[["Tray", "L", "Oak"], ["Box", "S", "Ash"]], others=(prices,))
        self.assertEqual(values, [9, 3])

    def test_matching_rows_are_added_by_every_column_that_names_a_row(self):
        month, team = {"name": "Month"}, {"name": "Team"}
        spent = table_of(month, team, {"name": "Spent", "type": "amount", "unit": "USD"}, rows=[["Jan", "A", 5], ["Jan", "A", 7], ["Jan", "B", 1], ["Feb", "A", 2]], name="Spending")
        _, values, _ = computed("sum(Spending.Spent)", month, team, rows=[["Jan", "A"], ["Jan", "B"], ["Feb", "B"]], others=(spent,))
        self.assertEqual(values, [12, 1, 0])


class WorkedOutTypeTest(unittest.TestCase):
    def column(self, formula, **result):
        columns = ({"name": "Sent", "type": "date"}, {"name": "Due", "type": "date"}, {"name": "Weight", "type": "quantity", "unit": "kg"}, {"name": "Rate", "type": "amount", "unit": "EUR"})
        _, values, table = computed(formula, *columns, rows=[["2027-03-01", "2027-03-31", 4, 2.5]], result=result)
        column = table.named("Result")
        return column.type, column.unit.name, values[0]

    def test_a_header_names_its_unit_unless_the_name_says_it_as_a_word(self):
        won = {"type": "amount", "unit": "KRW"}
        lines = table_of({"name": "과정"}, {"name": "1인 원가", **won}, {"name": "수강료 (원)", **won}, {"name": "강사료", **won}, rows=[["물레", 3, 5, 1]])
        table = compiled_table({**workbook_of(lines), "language": "ko"})
        self.assertEqual([table.header(column) for column in table.columns], ["과정", "1인 원가 (원)", "수강료 (원)", "강사료 (원)"])

    def test_the_type_and_unit_of_a_result_follow_from_what_it_reads(self):
        cases = {
            "Weight * Rate": ("amount", "EUR", 10), "Rate / Rate": ("percent", "", 1), "Due - Sent": ("quantity", "", 30), "Sent + 14": ("date", "", datetime.date(2027, 3, 15)),
            "EDATE(Sent, 1)": ("date", "", datetime.date(2027, 4, 1)), "MONTH(Due)": ("quantity", "", 3), 'if(Weight > 3, "heavy", "light")': ("text", "", "heavy"), "Weight / 3": ("quantity", "kg", 4 / 3),
        }
        for formula, expected in cases.items():
            with self.subTest(formula=formula):
                self.assertEqual(self.column(formula)[:2], expected[:2])
                self.assertAlmostEqual(self.column(formula)[2], expected[2]) if isinstance(expected[2], float) else self.assertEqual(self.column(formula)[2], expected[2])

    def test_a_declared_type_corrects_the_one_worked_out(self):
        self.assertEqual(self.column("Weight / Weight", type="quantity", unit="days")[:2], ("quantity", "days"))


class MissingValueTest(unittest.TestCase):
    def test_a_missing_input_leaves_what_needs_it_blank_and_the_rest_plain(self):
        formulas, values, table = computed("Quantity * Unit price", ITEM, QUANTITY, PRICE, rows=[["Pen", 3, None], ["Ink", 4, 5]])
        self.assertEqual((formulas[1], values), ('=IF(COUNT(C4)<1,"",B4*C4)', [None, 20]))
        self.assertEqual(computed("Quantity * Unit price", ITEM, QUANTITY, PRICE, rows=[["Ink", 4, 5], ["Pen", 1, 2]])[0][0], "=B3*C3")
        self.assertEqual(table.partial, set())

    def test_a_name_with_no_row_stays_blank_and_is_reported(self):
        prices = table_of(ITEM, PRICE, rows=[["Pen", 2]], name="Prices")
        lines = table_of(ITEM, QUANTITY, {"name": "Amount", "formula": "Quantity * Prices.Unit price"}, rows=[["pen", 3], ["Ink", 4]])
        compiler = compile_declaration(workbook_of(lines, prices))
        self.assertEqual([row[-1] for row in compiler.tables[0].rows], [6, None])
        self.assertEqual(compiler.blanks, [{"field": "Lines!A4", "label": "Prices has no row for 'Ink'"}])
        lines["columns"][-1]["formula"] = "Quantity * IFERROR(Prices.Unit price, 0)"
        self.assertEqual(compile_declaration(workbook_of(lines, prices)).blanks, [])

    def test_a_sum_over_a_missing_value_is_marked_wherever_it_is_read(self):
        lines = table_of(ITEM, PRICE, {"name": "Cost", "formula": "Unit price * 2"}, rows=[["Pen", 2], ["Pen", None], ["Ink", 5]])
        products = table_of(ITEM, {"name": "Total", "formula": "sum(Lines.Cost)"}, {"name": "With margin", "formula": "Total * 2"}, rows=[["Pen"], ["Ink"]], name="Products")
        compiler = compile_declaration(workbook_of(products, lines, views=[{"title": "Shown", "rows": ["Item"], "measures": ["With margin"]}]))
        self.assertEqual(compiler.tables[0].partial, {(0, "Total"), (0, "With margin")})
        shown = compiler.views[0]
        self.assertEqual({shown.cells[(row, 1)] for row, _ in shown.partial}, {"Pen"})

    def test_a_zero_divisor_leaves_its_row_blank(self):
        self.assertEqual(computed("Unit price / Quantity", ITEM, QUANTITY, PRICE, rows=[["Pen", 0, 4], ["Ink", 2, 5]])[1], [None, 2.5])


class ComputedColumnInAViewTest(CompiledOnce):
    declaration = PAY

    def test_a_ratio_is_worked_out_again_from_the_totals(self):
        self.assertEqual(self.shown("Crew pay")["rows"], [["Worker", "Hours", "Billed", "Pay", "Margin rate"], ["Dana Sample", "10", "£400", "£200", "50.0%"], ["Lee Example", "6", "£100", "£90", "10.0%"], ["Total", "16", "£500", "£290", "42.0%"]])

    def test_a_text_column_stands_beside_the_figures(self):
        self.assertEqual(self.shown("By trade")["rows"], [["Worker", "Trade", "Paid"], ["Dana Sample", "Bricklayer", "£200"], ["Lee Example", "Labourer", "£90"], ["Total", "", "£290"]])

    def test_a_text_that_differs_within_a_row_is_refused(self):
        declaration = copy.deepcopy(PAY)
        declaration["views"][0]["measures"] = ["Hours", "Day"]
        with self.assertRaises(OfficeFailure) as raised:
            compile_declaration(declaration)
        self.assertIn("'Day' has several values for one Worker", raised.exception.issues[0].message)

    def test_a_ratio_leaves_out_the_rows_that_miss_one_of_its_sides(self):
        rate = {"name": "Rate", "formula": "Paid / Billed"}
        lines = table_of(ITEM, {"name": "Billed", "type": "amount", "unit": "USD"}, {"name": "Paid", "type": "amount", "unit": "USD"}, rate, rows=[["Rope", 100, 80], ["Tar", 900, None]])
        view = {"title": "Shown", "rows": ["Item"], "measures": ["Billed", "Paid", "Rate"], "totals": True}
        self.create({**workbook_of(lines), "views": [view]}, "rates")
        shown = run_office(["read", "rates.xlsx", "--sheet", "Shown"], self.directory)["details"]["range"]["values"]
        self.assertEqual(next(row for row in shown if row[0] == "Total")[:4], ["Total", 1000, 80, 0.8])

    def test_a_price_per_unit_is_not_added_up(self):
        shown = compile_declaration({**PAY, "views": [{"title": "Rates", "table": "Crew", "rows": ["Worker"], "measures": ["Hourly rate"], "totals": True}]}).views[0]
        self.assertIsNone(shown.total_row)

    def test_every_computed_number_has_a_format(self):
        for sheet in self.workbook.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    value = self.values[sheet.title][cell.coordinate].value
                    if isinstance(cell.value, str) and cell.value.startswith("=") and isinstance(value, (int, float)):
                        self.assertNotEqual(cell.number_format, "General", f"{sheet.title}!{cell.coordinate}")

    def test_the_checker_asks_for_nothing_more(self):
        self.assertEqual(run_office(["check", "book.xlsx"], self.directory)["issues"], [])


if __name__ == "__main__":
    unittest.main()
