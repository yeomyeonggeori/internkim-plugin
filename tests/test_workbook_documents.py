import copy
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from doc_fixture import run_office
from core.number_format import displayed
from sheet.declaration_claims import declaration_claims
from test_workbook_reading import CompiledOnce


ITEMS = {
    "name": "Works",
    "columns": [{"name": "Trade"}, {"name": "Work"}, {"name": "Unit"}, {"name": "Quantity", "type": "quantity"}, {"name": "Unit price", "type": "amount", "unit": "EUR"}, {"name": "Amount", "formula": "Quantity * Unit price"}],
    "rows": [["Roof", "Slates replaced", "each", 40, 6.5], ["Gutters", "Cast iron gutter", "m", 12, 48], ["Roof", "Lead flashing", "m", 9, 85]],
}
QUOTE = {
    "kind": "workbook", "language": "en",
    "assumptions": [{"name": "Overheads rate", "value": "8%", "type": "percent"}, {"name": "VAT rate", "value": "20%", "type": "percent"}, {"name": "Deposit rate", "value": "25%", "type": "percent"}],
    "documents": [{
        "title": "Roof repair quotation", "groupBy": "Trade", "items": ITEMS, "notes": ["Scaffolding is hired by the client."],
        "facts": [{"name": "Prepared for", "value": "Alex Sample"}, {"name": "Date", "value": "2027-05-04"}, {"name": "Site contact", "value": None}, {"name": "Total including VAT", "value": "{Grand total}"}],
        "totals": [
            {"name": "Works total", "formula": "sum(Works.Amount)"}, {"name": "Overheads", "formula": "Works total * Overheads rate"},
            {"name": "VAT", "formula": "(Works total + Overheads) * VAT rate"}, {"name": "Grand total", "formula": "Works total + Overheads + VAT"},
        ],
        "tables": [{"name": "Payments", "columns": [{"name": "Due"}, {"name": "Amount due", "type": "amount", "unit": "EUR", "formula": "Grand total * Deposit rate"}], "rows": [["On signing"]]}],
    }],
}
WORKS_TOTAL = 40 * 6.5 + 12 * 48 + 9 * 85
WITH_OVERHEADS = WORKS_TOTAL + round(WORKS_TOTAL * 0.08, 2)
GRAND_TOTAL = WITH_OVERHEADS + round(WITH_OVERHEADS * 0.2, 2)


class DocumentTest(CompiledOnce):
    declaration = QUOTE

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sheet = cls.workbook["Roof repair quotation"]
        cls.shown_values = cls.values["Roof repair quotation"]

    def row(self, text):
        return next(cell.row for row in self.sheet.iter_rows() for cell in row if cell.value == text)

    def cells(self, row):
        return [cell for cell in self.sheet[row] if cell.value is not None]

    def refusal(self, **changed):
        declaration = copy.deepcopy(QUOTE)
        declaration["documents"][0] |= changed
        return self.create(declaration, "refused")["issues"][0]["message"]

    def test_the_sender_stands_beside_the_title_and_a_date_counts_on_from_another(self):
        document = QUOTE["documents"][0] | {"from": "Sample Roofing", "facts": [{"name": "Quoted", "value": "2027-05-04"}, {"name": "Valid until", "value": "{Quoted + 30}"}]}
        result = self.create(QUOTE | {"documents": [document]}, "dated")
        sheet = load_workbook(self.directory / "dated.xlsx").worksheets[0]
        self.assertEqual([cell.value for cell in sheet[1] if cell.value], ["Roof repair quotation", "Sample Roofing"])
        self.assertEqual(result["details"]["views"][0]["facts"], [["Quoted", "2027-05-04"], ["Valid until", "2027-06-03"]])
        self.assertTrue(any(cell.value == "=$A$4+30" for cell in sheet[4]))
        self.assertIn("Sample Roofing", {claim["text"] for claim in declaration_claims(QUOTE | {"documents": [document]})})

    def test_the_title_takes_the_room_its_sender_leaves_and_a_long_one_a_second_line(self):
        def opened(title):
            self.create(QUOTE | {"documents": [QUOTE["documents"][0] | {"title": title, "from": "Sample Roofing"}]}, "titled")
            sheet = load_workbook(self.directory / "titled.xlsx").worksheets[0]
            return sheet, next(merged for merged in sheet.merged_cells.ranges if merged.min_row == 1 and merged.min_col == 1)

        sheet, span = opened("Quotation QT-2027-118")
        widths = [sheet.column_dimensions[get_column_letter(column)].width for column in range(1, sheet.max_column + 1)]
        self.assertGreater(sum(widths[:span.max_col]), 2 * sum(widths[span.max_col:]))
        longer, _ = opened("Quotation for the repair of the slate roof, the lead flashing and the cast iron gutters")
        self.assertGreater(longer.row_dimensions[1].height, 1.5 * sheet.row_dimensions[1].height)

    def test_the_document_opens_the_workbook_and_its_items_stand_only_there(self):
        self.assertEqual(self.workbook.sheetnames, ["Roof repair quotation"])
        self.assertEqual(self.result["details"].get("tables"), None)
        shown = self.shown("Roof repair quotation")
        self.assertEqual(shown["facts"], [["Prepared for", "Alex Sample"], ["Date", "2027-05-04"], ["Site contact", ""], ["Total including VAT", "€2,074.90"]])
        self.assertEqual(shown["totals"][-1], ["Grand total", "€2,074.90"])
        self.assertEqual(shown["tables"], [{"title": "Payments", "rows": [["Due", "Amount due"], ["On signing", "518.73"]]}])

    def test_the_rows_of_a_group_stand_together_under_its_name_with_a_subtotal_for_several(self):
        order = [self.row(text) for text in ("Roof", "Slates replaced", "Lead flashing", "Roof subtotal", "Gutters", "Cast iron gutter", "Works total")]
        self.assertEqual(order, sorted(order))
        self.assertNotIn("Gutters subtotal", [cell.value for row in self.sheet.iter_rows() for cell in row])
        subtotal = self.cells(self.row("Roof subtotal"))[-1]
        self.assertEqual(self.shown_values[subtotal.coordinate].value, 40 * 6.5 + 9 * 85)

    def test_the_grand_total_counts_no_subtotal(self):
        amounts = [self.shown_values[self.cells(self.row(name))[-1].coordinate].value for name in ("Works total", "Grand total")]
        self.assertAlmostEqual(amounts[0], WORKS_TOTAL)
        self.assertAlmostEqual(amounts[1], GRAND_TOTAL)

    def test_a_rate_stands_beside_the_step_it_makes(self):
        label, rate, amount = self.cells(self.row("Overheads"))
        self.assertEqual((rate.value, rate.column), (0.08, amount.column - 1))
        self.assertIn(rate.coordinate, amount.value.replace("$", ""))

    def test_a_rate_no_step_shows_is_printed_once_in_a_line_of_its_own(self):
        due = self.cells(self.row("On signing"))[-1]
        rate = next(cell for row in self.sheet.iter_rows() for cell in row if cell.value == 0.25)
        self.assertIn(rate.coordinate, due.value.replace("$", ""))
        self.assertLessEqual(rate.row, int(self.sheet.print_area.split("$")[-1]))
        self.assertEqual((displayed(rate.value, rate.number_format).text, rate.style), ("Deposit rate 25%", "Explanatory Text"))

    def test_a_rate_the_page_gives_already_is_not_printed_again_and_leaves_no_sheet_behind(self):
        assumptions = [*QUOTE["assumptions"], {"name": "Retention", "value": "5%", "type": "percent"}, {"name": "Call-out", "value": 60, "type": "amount", "unit": "EUR"}]
        notes = ["25% is due on signing.", "5% is kept back for a year."]
        result = self.create(QUOTE | {"assumptions": assumptions, "documents": [QUOTE["documents"][0] | {"notes": notes}]}, "given")
        workbook = load_workbook(self.directory / "given.xlsx")
        sheet, = workbook.worksheets
        printed = int(sheet.print_area.split("$")[-1])
        shown = {displayed(cell.value, cell.number_format).text: cell.row <= printed for row in sheet.iter_rows() for cell in row if cell.style == "Explanatory Text" and isinstance(cell.value, (int, float))}
        self.assertEqual(shown, {"Call-out €60": True, "Deposit rate 25%": False})
        self.assertEqual(result["details"]["views"][0]["tables"][0]["rows"][1], ["On signing", "518.73"])

    def test_the_page_marks_no_input_and_the_result_names_the_typed_cells(self):
        self.assertNotIn("Input", {cell.style for row in self.sheet.iter_rows() for cell in row})
        typed = {entry["name"]: entry["cells"] for entry in self.shown("Roof repair quotation")["typed"]}
        self.assertEqual(set(typed), {"Quantity", "Unit price", "Overheads rate", "VAT rate", "Deposit rate"})
        self.assertEqual([self.sheet[typed[name][0]].value for name in ("Overheads rate", "Deposit rate")], [0.08, 0.25])
        self.assertEqual([self.sheet[area.split(":")[0]].value for area in typed["Quantity"]], [40, 12])
        self.assertIn(f"Quantity {' '.join(typed['Quantity'])}", self.result["summary"])

    def test_the_amounts_add_up_as_they_are_printed(self):
        items = ITEMS | {"rows": [["Roof", "Lead flashing", "m", 3, 34.15], ["Roof", "Slate hooks", "each", 7, 0.355]]}
        totals = [
            {"name": "Works total", "formula": "sum(Works.Amount)"}, {"name": "Discount", "formula": "0 - Works total * Overheads rate"}, {"name": "Net", "formula": "Works total + Discount"},
            {"name": "VAT", "formula": "Net * VAT rate"}, {"name": "Grand total", "formula": "Net + VAT"},
        ]
        tables = [{"name": "Payments", "columns": [{"name": "Due"}, {"name": "Share", "type": "percent"}, {"name": "Amount due", "type": "amount", "unit": "EUR", "formula": "Grand total * Share"}], "rows": [["On signing", "25%"], ["On completion", "75%"]]}]
        assumptions = [entry for entry in QUOTE["assumptions"] if entry["name"] != "Deposit rate"]
        self.create(QUOTE | {"assumptions": assumptions, "documents": [QUOTE["documents"][0] | {"items": items, "totals": totals, "tables": tables, "facts": []}]}, "cents")
        sheet = load_workbook(self.directory / "cents.xlsx", data_only=True).worksheets[0]
        amounts = [cell.value for row in sheet.iter_rows() for cell in row if isinstance(cell.value, (int, float)) and "0.00" in cell.number_format]
        works, discount, net, tax, total = amounts[-7:-2]
        self.assertTrue(all(amount == round(amount, 2) or abs(amount - round(amount, 2)) < 1e-9 for amount in amounts if amount != 0.355))
        self.assertEqual([round(works + discount, 2), round(net + tax, 2)], [round(net, 2), round(total, 2)])

    def test_a_count_shows_its_own_decimals_and_money_one_form(self):
        declaration = copy.deepcopy(QUOTE)
        declaration["documents"][0]["items"]["rows"][1][3] = 2.5
        shown = self.create(declaration, "uneven")["details"]["views"][0]["rows"]
        self.assertEqual([(row[3], row[4]) for row in shown[1:]], [("40", "6.50"), ("9", "85.00"), ("2.5", "48.00")])

    def test_the_page_is_filled_and_every_row_reaches_its_edge(self):
        self.assertEqual((self.sheet.page_setup.orientation, self.sheet.page_setup.fitToWidth, self.sheet.page_setup.fitToHeight), ("portrait", 1, 1))
        rendered = run_office(["render", "book.xlsx", "--sheet", "Roof repair quotation"], self.directory)
        self.assertEqual([page["sheet"] for page in rendered["details"]["pageContents"]], ["Roof repair quotation"])
        widths = [self.sheet.column_dimensions[letter].width for letter in "ABCDE"]
        self.assertGreater(sum(widths), 85)
        self.assertEqual(widths[0], max(widths))

    def test_what_the_request_leaves_out_is_a_blank_the_result_names(self):
        blank = next(blank for blank in self.result["details"]["blanks"] if blank["label"] == "Site contact")
        self.assertIsNone(self.sheet[blank["field"].split("!")[1]].value)

    def test_a_total_typed_into_the_head_is_refused_with_the_name_to_write(self):
        self.assertIn("types the figure 'Works total'", self.refusal(facts=[{"name": "Works", "value": "1,601"}]))

    def test_the_sender_is_named_once(self):
        message = self.refusal(**{"from": "Sample Roofing", "facts": [{"name": "Company", "value": "Sample Roofing"}]})
        self.assertIn("already stands beside the title", message)

    def test_what_a_document_says_is_checked_against_the_request(self):
        claims = {claim["text"] for claim in declaration_claims(QUOTE)}
        self.assertLessEqual({"Roof repair quotation", "Alex Sample", "2027-05-04", "Scaffolding is hired by the client.", "Slates replaced", "On signing"}, claims)
        self.assertNotIn("{Grand total}", claims)

    def test_many_items_are_numbered_and_run_over_pages_under_their_heads(self):
        declaration = copy.deepcopy(QUOTE)
        document = declaration["documents"][0]
        del document["groupBy"]
        document["items"]["columns"] = document["items"]["columns"][1:]
        document["items"]["rows"] = [[f"Repair {number}", "each", 1, number] for number in range(1, 71)]
        self.assertEqual(self.create(declaration, "long")["status"], "ok")
        sheet = load_workbook(Path(self.directory, "long.xlsx")).worksheets[0]
        header = next(row for row in range(1, 20) if sheet.cell(row, 2).value == "Work")
        self.assertEqual(sheet.print_title_rows, f"${header}:${header}")
        self.assertEqual([sheet.cell(header + 70, column).value for column in (1, 2)], [70, "Repair 70"])


if __name__ == "__main__":
    import unittest
    unittest.main()
