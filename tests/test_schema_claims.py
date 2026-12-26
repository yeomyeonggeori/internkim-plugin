import json
from pathlib import Path
import tempfile
import unittest

from doc_fixture import write_json
from schemas.claims import table_of, written_claims, written_tables
from schemas.schema_document import load_schema
from test_schema_documents import QUOTE_VALUES, run_office_with_context, runtime_context, sample_schema

POSTMORTEM = {
    "language": "en",
    "title": "Checkout Outage Postmortem",
    "period": "2026-09-30/2026-09-30",
    "sections": [
        {"heading": "Root Cause", "blocks": [
            {"type": "paragraph", "text": "A change at 13:55 lowered max_connections to 20. The pool ran out at 14:12."},
        ]},
        {"heading": "Timeline", "blocks": [
            {"type": "table", "columns": [{"name": "Time", "type": "date"}, {"name": "Event", "type": "text"}, {"name": "Failed", "type": "quantity"}],
             "rows": [["2026-09-30 14:02", "Alert fired", 120]]},
        ]},
        {"heading": "Impact", "blocks": [
            {"type": "fields", "fields": [
                {"label": "Failed checkouts", "type": "figure", "value": "1,240 orders"},
                {"label": "Affected service", "type": "text", "value": "checkout"},
            ]},
        ]},
        {"heading": "Action Items", "blocks": [
            {"type": "items", "items": [{"text": "Add a connection-pool alert", "owner": "Jordan Example", "due": "2026-10-16"}]},
        ]},
    ],
}


def claim_texts(claims):
    return [claim["text"] for claim in claims]


class WrittenClaimsTest(unittest.TestCase):
    def test_every_value_the_model_wrote_is_a_claim_numbers_included(self):
        claims = written_claims(sample_schema(), {"buyer": "견본상사", "contact": None, "lines": [{"item": "노트북", "quantity": 2, "price": 1000}]})
        self.assertEqual(claims, [
            {"path": "buyer", "at": "Buyer", "text": "견본상사"},
            {"path": "lines[0].item", "at": "Lines", "text": "노트북"},
            {"path": "lines[0].quantity", "at": "Lines > 노트북", "text": "2"},
            {"path": "lines[0].price", "at": "Lines > 노트북", "text": "1000"},
        ])

    def test_a_table_cell_is_placed_by_its_row_and_column(self):
        block = {"type": "table", "columns": [{"name": "Channel", "type": "text"}, {"name": "Wait", "type": "quantity", "unit": "h"}], "rows": [["Chat", 11.3]]}
        claims = written_claims(load_schema("intl/report"), {"sections": [{"heading": "By channel", "blocks": [block]}]})
        cell = next(claim for claim in claims if claim["text"] == "11.3 h")
        self.assertTrue(cell["at"].endswith("By channel > Chat > Wait (h)"), cell["at"])

    def test_a_number_is_claimed_with_its_unit_and_a_key_figure_with_its_label(self):
        values = {"language": "ko", "figures": [{"label": "예상 손실", "figure": "약 $4,500"}], "sections": [{"heading": "비용", "blocks": [
            {"type": "table", "columns": [{"name": "항목", "type": "text"}, {"name": "금액", "type": "amount", "unit": "KRW"}], "rows": [["수리", 1350000]]},
            {"type": "fields", "fields": [{"label": "부품", "type": "figure", "value": "12 상자"}]},
        ]}]}
        texts = claim_texts(written_claims(load_schema("intl/report"), values))
        for shown in ("예상 손실: 약 $4,500", "1,350,000원", "12 상자"):
            self.assertIn(shown, texts)
        self.assertNotIn("KRW", texts)

    def test_a_table_of_a_block_is_described_beside_the_claims_of_its_cells(self):
        table, = written_tables(load_schema("intl/report"), POSTMORTEM)
        self.assertEqual((table["columns"], table["rows"], table["size"]), (["Time", "Event", "Failed"], [["2026-09-30 14:02", "Alert fired", "120"]], "1 rows x 3 columns"))
        self.assertIn("Timeline", table["title"])
        self.assertEqual({table_of(claim["path"]) for claim in written_claims(load_schema("intl/report"), POSTMORTEM) if claim["text"] in ("Event", "Alert fired")}, {table["path"]})

    def test_a_paragraph_is_one_claim_per_sentence(self):
        claims = written_claims(load_schema("intl/report"), POSTMORTEM)
        paragraph = [claim for claim in claims if claim["path"].startswith("sections[0].blocks[0].text")]
        self.assertEqual([claim["path"] for claim in paragraph], ["sections[0].blocks[0].text#0", "sections[0].blocks[0].text#1"])
        self.assertEqual(paragraph[1]["text"], "The pool ran out at 14:12.")
        self.assertIn("Root Cause", paragraph[1]["at"])

    def test_a_typed_cell_or_field_is_a_claim_like_a_text_one(self):
        texts = claim_texts(written_claims(load_schema("intl/report"), POSTMORTEM))
        self.assertIn("Alert fired", texts)
        self.assertIn("checkout", texts)
        self.assertIn("2026-09-30 14:02", texts)
        self.assertIn("120", texts)
        self.assertIn("1,240 orders", texts)
        self.assertIn("Failed checkouts", texts)

    def test_a_choice_such_as_a_block_kind_is_not_a_claim(self):
        texts = claim_texts(written_claims(load_schema("intl/report"), POSTMORTEM))
        self.assertNotIn("paragraph", texts)
        self.assertNotIn("en", texts)

    def test_an_item_carries_its_text_and_owner(self):
        texts = claim_texts(written_claims(load_schema("intl/report"), POSTMORTEM))
        self.assertIn("Add a connection-pool alert", texts)
        self.assertIn("Jordan Example", texts)

    def test_merge_writes_the_claims_beside_the_file_and_no_known_or_derived_value(self):
        with tempfile.TemporaryDirectory() as directory:
            write_json(Path(directory, "values.json"), QUOTE_VALUES)
            write_json(Path(directory, "context.json"), runtime_context())
            result = run_office_with_context(["merge", "kr/quote", "values.json", "quote.pdf"], directory, Path(directory, "context.json"))
            snapshot = json.loads(Path(directory, result["details"]["source"]).read_text(encoding="utf-8"))
        texts = claim_texts(snapshot["claims"])
        self.assertEqual([text for text in texts if not text.replace(",", "").isdigit()], ["견본상사", "한시범 과장", "납품 후 30일 이내 현금", "노트북", "대", "모니터", "대", "교육 용역", "식"])
        self.assertIn("10", texts)
        self.assertNotIn("샘플테크 주식회사", texts)
        self.assertNotIn("SAMPLE-1", texts)


class DeclarationClaimsTest(unittest.TestCase):
    def test_optional_titles_and_text_cells_are_claims_and_a_view_title_charts_name_is_not(self):
        from sheet.declaration_claims import declaration_claims
        declaration = {
            "kind": "workbook",
            "title": "지역별 매출",
            "tables": [{"name": "Data", "columns": [{"name": "Year", "type": "date"}, {"name": "Region"}, {"name": "Revenue", "type": "amount"}],
                        "rows": [["2025", "수도권", 820], ["2026", "호남", None]]}],
            "views": [{"title": "By quarter", "rows": ["Region"]}],
            "charts": [{"view": "By quarter", "type": "line", "title": "호남 실적은 시스템 장애로 지연되었습니다."}],
        }
        claims = declaration_claims(declaration)
        self.assertEqual([claim["text"] for claim in claims], ["지역별 매출", "2025", "수도권", "820", "2026", "호남", "호남 실적은 시스템 장애로 지연되었습니다."])
        self.assertEqual(claims[2]["path"], "tables[0].rows[0][1]")
        self.assertEqual(claims[2]["at"], "Data > 2025 > Region")

    def test_a_percent_is_claimed_as_the_workbook_shows_it(self):
        from sheet.declaration_claims import declaration_claims
        declaration = {
            "kind": "workbook",
            "tables": [{"name": "Bills", "columns": [{"name": "Bill"}, {"name": "Tax rate", "type": "percent"}], "rows": [["A-1", 0.1], ["A-2", 0.0825], ["A-3", "7%"]]}],
            "assumptions": [{"name": "Growth", "type": "percent", "value": 0.04}],
        }
        shown = [claim["text"] for claim in declaration_claims(declaration)]
        self.assertEqual(shown, ["A-1", "10%", "A-2", "8.25%", "A-3", "7%", "4%"])

    def test_an_assumption_and_a_mark_are_claims(self):
        from sheet.declaration_claims import declaration_claims
        declaration = {
            "kind": "workbook",
            "assumptions": [{"name": "Growth", "value": "3%", "note": "As agreed in May"}, {"name": "Rent", "value": None}],
            "views": [{"title": "By room", "rows": ["Room"], "marks": [{"when": "Temperature > 8"}]}],
        }
        claims = declaration_claims(declaration)
        self.assertEqual([(claim["path"], claim["text"]) for claim in claims], [("assumptions[0].value", "3%"), ("assumptions[0].note", "As agreed in May"), ("views[0].marks[0].when", "Temperature > 8")])

    def test_a_zero_for_none_and_a_limit_of_zero_claim_nothing(self):
        from sheet.declaration_claims import declaration_claims
        declaration = {
            "kind": "workbook",
            "tables": [{"name": "Costs", "columns": [{"name": "Trip"}, {"name": "Toll", "type": "amount"}], "rows": [["North", 0], ["South", 12]]}],
            "views": [{"title": "By trip", "rows": ["Trip"], "marks": [{"when": "Balance < 0"}, {"when": "Toll > 10"}]}],
            "notes": ["Tolls are paid by card."],
        }
        self.assertEqual([claim["text"] for claim in declaration_claims(declaration)], ["North", "South", "12", "Toll > 10", "Tolls are paid by card."])


if __name__ == "__main__":
    unittest.main()
