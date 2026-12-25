import json
from pathlib import Path
import tempfile
import unittest

from doc_fixture import write_json
from schemas.claims import written_claims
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
            {"path": "buyer", "at": "Buyer", "text": "견본상사", "named": True},
            {"path": "lines[0].item", "at": "Lines", "text": "노트북"},
            {"path": "lines[0].quantity", "at": "Lines > 노트북", "text": "2", "whole": True},
            {"path": "lines[0].price", "at": "Lines > 노트북", "text": "1000", "whole": True},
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
        claims = [(claim["path"], claim["text"]) for claim in written_claims(load_schema("intl/report"), values) if claim.get("whole")]
        self.assertEqual(claims, [
            ("figures[0].figure", "예상 손실: 약 $4,500"),
            ("sections[0].blocks[0].rows[0][1]", "1,350,000원"),
            ("sections[0].blocks[1].fields[0].value", "12 상자"),
        ])
        self.assertNotIn("KRW", claim_texts(written_claims(load_schema("intl/report"), values)))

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


if __name__ == "__main__":
    unittest.main()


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

    def test_an_assumption_and_a_mark_are_claims_and_a_withdrawn_mark_leaves_the_view(self):
        from sheet.declaration_claims import declaration_claims, without_withdrawn_marks
        declaration = {
            "kind": "workbook",
            "assumptions": [{"name": "Growth", "value": "3%", "note": "As agreed in May"}, {"name": "Rent", "value": None}],
            "views": [{"title": "By room", "rows": ["Room"], "marks": [{"when": "Temperature > 8"}]}],
        }
        claims = declaration_claims(declaration)
        self.assertEqual([(claim["path"], claim["text"]) for claim in claims], [("assumptions[0].value", "3%"), ("assumptions[0].note", "As agreed in May"), ("views[0].marks[0].when", "Temperature > 8")])
        withdrawn = {**declaration, "views": [{**declaration["views"][0], "marks": [{"when": None}]}]}
        self.assertEqual(without_withdrawn_marks(withdrawn)["views"][0]["marks"], [])

    def test_a_zero_for_none_and_a_limit_of_zero_claim_nothing(self):
        from sheet.declaration_claims import declaration_claims
        declaration = {
            "kind": "workbook",
            "tables": [{"name": "Costs", "columns": [{"name": "Trip"}, {"name": "Toll", "type": "amount"}], "rows": [["North", 0], ["South", 12]]}],
            "views": [{"title": "By trip", "rows": ["Trip"], "marks": [{"when": "Balance < 0"}, {"when": "Toll > 10"}]}],
            "notes": ["Tolls are paid by card."],
        }
        self.assertEqual([claim["text"] for claim in declaration_claims(declaration)], ["North", "South", "12", "Toll > 10", "Tolls are paid by card."])


class BlankedRemergeTest(unittest.TestCase):
    def merge_twice(self, blanks):
        directory = tempfile.mkdtemp()
        write_json(Path(directory, "values.json"), QUOTE_VALUES)
        write_json(Path(directory, "context.json"), runtime_context())
        run_office_with_context(["merge", "kr/quote", "values.json", "quote.pdf"], directory, Path(directory, "context.json"))
        arguments = ["merge", "kr/quote", "quote.pdf.source.json", "quote.pdf"] + [word for path in blanks for word in ("--blank", path)]
        result = run_office_with_context(arguments, directory, Path(directory, "context.json"))
        return result, json.loads(Path(directory, "quote.pdf.source.json").read_text(encoding="utf-8"))

    def test_a_file_is_made_again_from_its_snapshot_with_the_named_values_blank(self):
        result, snapshot = self.merge_twice(["paymentTerms", "items[1].name"])
        self.assertEqual(result["status"], "ok", result)
        self.assertIsNone(snapshot["given"]["paymentTerms"])
        self.assertIsNone(snapshot["given"]["items"][1]["name"])
        self.assertEqual(snapshot["given"]["recipient"], "견본상사")
        fields = [blank["field"] for blank in result["details"]["blanks"]]
        self.assertIn("paymentTerms", fields)
        self.assertIn("items[1].name", fields)
        self.assertNotIn("납품 후 30일 이내 현금", [claim["text"] for claim in snapshot["claims"]])

    def test_the_number_and_date_of_the_first_merge_are_kept(self):
        _, snapshot = self.merge_twice(["paymentTerms"])
        self.assertEqual(snapshot["known"]["number"], "SAMPLE-1")


class BlankPathsTest(unittest.TestCase):
    def test_a_sentence_path_drops_only_that_sentence_and_several_keep_their_places(self):
        from schemas.blank_paths import blanked
        values = {"sections": [{"blocks": [{"type": "paragraph", "text": "One. Two. Three."}]}]}
        result = blanked(values, ["sections[0].blocks[0].text#0", "sections[0].blocks[0].text#2"])
        self.assertEqual(result["sections"][0]["blocks"][0]["text"], "Two.")
        self.assertEqual(values["sections"][0]["blocks"][0]["text"], "One. Two. Three.")

    def test_a_corrected_claim_goes_back_as_the_value_it_was_made_from(self):
        from schemas.blank_paths import replaced_values
        values = {"figures": [{"label": "평균", "figure": "6.1시간"}], "rows": [["수리", 1350000]], "sections": [{"text": "One. Two."}]}
        cases = {
            ("figures[0].figure", "평균: 6.2시간"): "6.2시간",
            ("figures[0].figure", "6.2시간이 평균"): None,
            ("figures[0].figure", "평균: 6.2시간, 다만 하루치 기록이 빠져 있음"): None,
            ("rows[0][1]", "1,360,000원"): "1,360,000",
            ("sections[0].text#1", "Three."): "Three.",
        }
        for (path, text), value in cases.items():
            with self.subTest(text):
                self.assertEqual(replaced_values(values, {path: text}), {path: value})

    def test_a_cell_or_item_path_becomes_null_and_an_unknown_path_changes_nothing(self):
        from schemas.blank_paths import blanked
        values = {"rows": [["14:02", "Alert fired"]], "items": [{"text": "Add an alert"}]}
        result = blanked(values, ["rows[0][1]", "items[0].text", "items[5].text", "missing.path"])
        self.assertEqual(result, {"rows": [["14:02", None]], "items": [{"text": None}]})


class BlankedRecreateTest(unittest.TestCase):
    def test_a_workbook_is_compiled_again_from_its_snapshot_with_a_text_cell_blank(self):
        directory = tempfile.mkdtemp()
        declaration = {
            "kind": "workbook",
            "tables": [{"name": "Data", "columns": [{"name": "Region"}, {"name": "Note"}, {"name": "Revenue", "type": "amount", "unit": "KRW"}],
                        "rows": [["수도권", "목표 초과", 820], ["호남", "집계 지연은 시스템 장애 때문", 230]]}],
            "views": [{"title": "By region", "rows": ["Region"], "measures": ["Revenue"], "totals": True}],
        }
        write_json(Path(directory, "book.workbook.json"), declaration)
        write_json(Path(directory, "context.json"), runtime_context())
        run_office_with_context(["create", "book.xlsx", "book.workbook.json"], directory, Path(directory, "context.json"))
        result = run_office_with_context(["create", "book.xlsx", "book.xlsx.source.json", "--blank", "tables[0].rows[1][1]"], directory, Path(directory, "context.json"))
        snapshot = json.loads(Path(directory, "book.xlsx.source.json").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "ok", result)
        self.assertIn("tables[0].rows[1][1]", [blank["field"] for blank in result["details"]["blanks"]])
        self.assertNotIn("집계 지연은 시스템 장애 때문", [claim["text"] for claim in snapshot["claims"]])
        self.assertTrue(snapshot["declaration"].endswith("book.workbook.json"))
