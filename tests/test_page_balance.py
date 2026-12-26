import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from doc_fixture import OFFICE_ENTRY, run_office, write_form_values
from render_fixture import can_render

from balance.fit import fit_rhythm
from balance.issues import BALANCE_ISSUE_KINDS, LAST_PAGE_SPARSE, LARGE_EMPTY_BAND, PAGE_ENDS_EARLY, balance_issues
from balance.measure import PageMeasure
from balance.rhythm import Rhythm


PROFILE = {"name": "주식회사 견본상회", "address": "서울특별시 예시구 견본로 1", "phone": "02-0000-0000", "email": "hello@example.com", "representative": "최견본", "representativeTitle": "대표이사", "bankAccount": "예시은행 000-000-000000"}
KOREAN_SENTENCE = "이번 분기에는 예시 고객사 세 곳과 협의를 마쳤고, 남은 일정은 담당자 박예시가 정리해 공유합니다."
ENGLISH_SENTENCE = "This quarter the team agreed the plan with three sample customers, and the remaining schedule is shared by Park Yesi."
BALANCE_CODES = {kind.code for kind in BALANCE_ISSUE_KINDS}
FORCED_ORPHAN = """
import sys
from pathlib import Path
from doc.blocks.markdown import Heading, Paragraph
from doc.blocks.composition import composed
from doc.blocks.design import Page
from doc.blocks.pdf import render_document_pdf
from doc.document_look import plain_design
blocks = composed([Heading(1, "Title")] + [Paragraph("filler paragraph " * 12) for _ in range(int(sys.argv[2]))])
render_document_pdf(blocks, Path(sys.argv[1]), Path("."), "Title", plain_design(blocks, page=Page(is_balanced=False)))
"""


def page(number: int, fill: float, lines: int | None = 10, gap: float = 0.03) -> PageMeasure:
    return PageMeasure(number, 1000.0, fill * 1000.0, lines, gap * 1000.0)


def report_values(language: str, paragraph_count: int, item_count: int = 0) -> dict:
    sentence = KOREAN_SENTENCE if language == "ko" else ENGLISH_SENTENCE
    blocks = [{"type": "paragraph", "text": sentence} for _ in range(paragraph_count)]
    if item_count:
        blocks.append({"type": "items", "items": [{"text": f"Sample item {index + 1}"} for index in range(item_count)]})
    return {"language": language, "title": "주간 보고" if language == "ko" else "Weekly report", "period": None, "recipient": None, "sections": [{"heading": "현황" if language == "ko" else "Status", "blocks": blocks}]}


def letter_values(language: str, paragraph_count: int) -> dict:
    sentence = "당사는 11월 2일부터 새 사무실에서 업무를 시작합니다." if language == "ko" else "We open our new office on November 2."
    return {"language": language, "recipient": "예시유통 주식회사" if language == "ko" else "Example Imports LLC", "title": "안내" if language == "ko" else "Notice", "sections": [{"heading": None, "blocks": [{"type": "paragraph", "text": sentence} for _ in range(paragraph_count)]}]}


def quote_values(row_count: int) -> dict:
    return {"recipient": "예시유통 주식회사", "recipientRegistrationNumber": "111-11-11111", "contact": "박예시", "validDays": 30, "delivery": "발주 후 2주", "deliveryPlace": "예시유통 물류센터", "paymentTerms": "납품 후 30일 이내",
            "items": [{"name": f"견본 부품 {index + 1}", "spec": "A형", "quantity": 10, "unit": "개", "unitPrice": 15000} for index in range(row_count)]}


def minutes_values(action_count: int) -> dict:
    return {"meetingName": "예시 주간 회의", "startsAt": "2026-10-02 14:00", "endsAt": "15:00", "place": "본사 회의실", "attendees": ["이샘플", "박예시"], "agenda": ["지난주 진행 확인"],
            "discussion": [KOREAN_SENTENCE] * 3, "decisions": ["다음 회의는 10월 9일에 연다"], "actions": [{"task": f"예시 과제 {index + 1}", "owner": "박예시", "due": "2026-10-09"} for index in range(action_count)]}


class FitRhythmTest(unittest.TestCase):
    def test_a_single_page_keeps_the_neutral_rhythm_however_short(self):
        for fill in (0.2, 0.9):
            with self.subTest(fill=fill):
                self.assertEqual(fit_rhythm(lambda candidate: [page(1, fill)]), Rhythm())

    def test_a_small_overflow_is_pulled_back_with_the_mildest_tightening(self):
        def draw(candidate: Rhythm):
            overflow = 0.12 - 0.2 * candidate.tightness
            return [page(1, 1.0), page(2, overflow)] if overflow > 0.02 else [page(1, 0.99)]

        rhythm = fit_rhythm(draw)
        self.assertEqual(len(draw(rhythm)), 1)
        self.assertLess(rhythm.tightness, 1.0)

    def test_a_last_page_tightening_cannot_remove_is_filled_with_the_mildest_loosening(self):
        def draw(candidate: Rhythm):
            return [page(1, 1.0), page(2, 0.25 - 0.2 * candidate.tightness)]

        rhythm = fit_rhythm(draw)
        self.assertGreaterEqual(draw(rhythm)[-1].fill, 0.3)
        self.assertGreater(rhythm.tightness, -0.3)

    def test_a_full_single_page_is_tightened_until_the_share_asked_for_is_free(self):
        def draw(candidate: Rhythm):
            return [page(1, 0.99 - slack * candidate.tightness)]

        for slack, expected in ((0.1, 0.96), (0.01, 0.98)):
            with self.subTest(slack=slack):
                self.assertAlmostEqual(draw(fit_rhythm(draw, kept_free=0.04))[0].fill, expected, delta=0.004)

    def test_an_overflow_no_rhythm_can_settle_stays_neutral(self):
        self.assertEqual(fit_rhythm(lambda candidate: [page(1, 1.0), page(2, 0.1)]), Rhythm())

    def test_a_substantial_last_page_is_left_alone(self):
        self.assertEqual(fit_rhythm(lambda candidate: [page(1, 1.0), page(2, 0.55)]), Rhythm())


class BalanceIssueTest(unittest.TestCase):
    def codes(self, pages):
        return [issue.kind for issue in balance_issues(pages)]

    def test_each_measurement_has_its_threshold(self):
        cases = {
            "nearly empty last page": ([page(1, 1.0), page(2, 0.08)], LAST_PAGE_SPARSE),
            "orphan lines on the last page": ([page(1, 1.0), page(2, 0.25, lines=2)], LAST_PAGE_SPARSE),
            "page ending early": ([page(1, 0.6), page(2, 0.5)], PAGE_ENDS_EARLY),
            "wide empty band": ([page(1, 0.8, gap=0.3)], LARGE_EMPTY_BAND),
        }
        for label, (pages, expected) in cases.items():
            with self.subTest(label):
                self.assertIn(expected, self.codes(pages))

    def test_balanced_documents_raise_nothing(self):
        balanced = [[page(1, 0.2)], [page(1, 0.62)], [page(1, 0.97)], [page(1, 1.0), page(2, 0.4)], [page(1, 0.95), page(2, 0.25, lines=9)], [page(1, 0.85, gap=0.14)]]
        for pages in balanced:
            with self.subTest(fills=[entry.fill for entry in pages]):
                self.assertEqual(self.codes(pages), [])


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class RenderedBalanceTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        write_form_values(self.directory / "unused.json", {"profile": PROFILE})

    def checked(self, schema: str, values: dict, output: str = "out.pdf") -> dict:
        (self.directory / "values.json").write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
        merged = run_office(["merge", schema, "values.json", output], self.directory)
        self.assertEqual(merged["status"], "ok", merged["issues"])
        return run_office(["check", output], self.directory)

    def test_a_short_document_stays_at_the_top_of_its_page_without_a_warning(self):
        cases = {
            "korean report, one paragraph": ("intl/report", report_values("ko", 1)),
            "english letter, two paragraphs": ("intl/letter", letter_values("en", 2)),
            "quote, one row": ("kr/quote", quote_values(1)),
        }
        for label, (schema, values) in cases.items():
            with self.subTest(label):
                checked = self.checked(schema, values)
                self.assertEqual(len(checked["details"]["pageFill"]), 1)
                self.assertEqual([issue["code"] for issue in checked["issues"] if issue["code"] in BALANCE_CODES], [])

    def test_a_small_overflow_never_leaves_a_near_empty_last_page(self):
        for language, counts in (("ko", range(12, 21)), ("en", range(12, 21))):
            for paragraph_count in counts:
                with self.subTest(language=language, paragraphs=paragraph_count):
                    details = self.checked("intl/report", report_values(language, paragraph_count, 3))["details"]
                    self.assertGreaterEqual(details["lastPageFill"], 0.3 if len(details["pageFill"]) > 1 else 0.0)
                    self.assertGreater(details["lastPageFill"], 0.15)

    def test_a_long_closing_section_does_not_move_whole_to_the_next_page(self):
        for action_count in (11, 16, 22, 30):
            with self.subTest(actions=action_count):
                details = self.checked("kr/meeting-minutes", minutes_values(action_count))["details"]
                self.assertTrue(all(fill >= 0.7 for fill in details["pageFill"][:-1]), details["pageFill"])

    def test_a_form_that_just_overflows_never_ends_on_a_nearly_empty_page(self):
        for row_count in range(8, 15):
            with self.subTest(rows=row_count):
                pages = self.checked("kr/quote", quote_values(row_count))["details"]["pageFill"]
                self.assertTrue(len(pages) == 1 or pages[-1] >= 0.3, pages)

    def test_the_check_reports_a_last_page_the_layout_did_not_balance(self):
        subprocess.run([sys.executable, str(OFFICE_ENTRY), "python", "-c", FORCED_ORPHAN, "orphan.pdf", "34"], cwd=self.directory, check=True)
        (self.directory / "orphan.pdf.source.json").write_text(json.dumps({"schema": "intl/report"}), encoding="utf-8")
        checked = run_office(["check", "orphan.pdf"], self.directory)
        pages = checked["details"]["pageFill"]
        if len(pages) > 1 and pages[-1] < 0.15:
            self.assertIn("LAST_PAGE_SPARSE", [issue["code"] for issue in checked["issues"]])
        self.assertEqual(checked["details"]["lastPageFill"], pages[-1])

    def test_a_file_that_is_not_a_schema_document_gets_measurements_but_no_balance_warning(self):
        subprocess.run([sys.executable, str(OFFICE_ENTRY), "python", "-c", FORCED_ORPHAN, "plain.pdf", "34"], cwd=self.directory, check=True)
        checked = run_office(["check", "plain.pdf"], self.directory)
        self.assertIn("pageFill", checked["details"])
        self.assertNotIn("LAST_PAGE_SPARSE", [issue["code"] for issue in checked["issues"]])

    def test_word_documents_are_balanced_by_the_same_rules(self):
        for paragraph_count in (14, 15, 16, 17):
            with self.subTest(paragraphs=paragraph_count):
                details = self.checked("intl/report", report_values("en", paragraph_count, 3), "long.docx")["details"]
                self.assertGreater(details["lastPageFill"], 0.15)


class StylingTest(unittest.TestCase):
    def test_document_styles_carry_no_one_sided_accent(self):
        office = Path(__file__).resolve().parents[1] / "skills" / "office"
        sources = [office / "assets" / "document-pdf" / "document-pdf.css", office / "scripts" / "doc" / "blocks" / "design.py", office / "scripts" / "doc" / "blocks" / "html.py"]
        for source in sources:
            with self.subTest(source.name):
                text = source.read_text(encoding="utf-8")
                self.assertNotIn("border-left", text)
                self.assertNotIn("gradient", text)


if __name__ == "__main__":
    unittest.main()
