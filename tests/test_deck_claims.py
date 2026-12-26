import unittest

from composed_deck_fixture import SCRIPTS_PATH  # noqa: F401
from deck.compose.claims import outline_claims, outline_tables  # noqa: E402


DECK = {"pages": [
    {"title": "견본테크, 3년 만에 매출 4.5배", "lead": "검증된 수요 위에서 성장합니다. 2025년 흑자를 달성했습니다.", "notes": "매출 10억에서 45억."},
    {"title": "매출이 3년 연속 늘었습니다", "chart": {"shows": "change", "unit": "억", "labels": ["2023", "2024", "2025"], "series": [{"values": [10, 21, 45]}], "highlight": "2025", "reading": "두 해 만에 네 배가 넘었습니다."}},
    {"title": "고객이 남습니다", "figures": [{"value": "92%", "label": "재계약률"}, {"value": "2.1%", "label": "월 해지율", "text": "업계 평균은 모릅니다."}]},
    {"title": "50억으로 다음 성장을 엽니다", "points": [{"head": "제품", "text": "연구개발에 30억을 씁니다."}, {"head": "영업", "text": "국내 시장 점유율 1위를 지킵니다."}]},
    {"title": "용도", "table": {"columns": ["용도", "금액"], "rows": [["제품", "30억"], ["영업", "20억"]], "reading": "제품에 더 씁니다."}},
]}


def claim_at(text: str) -> dict:
    return next(claim for claim in outline_claims(DECK) if claim["text"] == text)


class OutlineClaimTest(unittest.TestCase):
    def test_every_statement_a_page_shows_is_a_claim_and_speaker_notes_are_not(self):
        texts = [claim["text"] for claim in outline_claims(DECK)]
        for shown in ("견본테크, 3년 만에 매출 4.5배", "2025년 흑자를 달성했습니다.", "45억", "92%", "20억", "두 해 만에 네 배가 넘었습니다."):
            self.assertIn(shown, texts)
        self.assertNotIn("매출 10억에서 45억.", texts)

    def test_a_claim_names_its_slide_its_part_and_what_the_value_belongs_to(self):
        self.assertEqual(claim_at("92%")["at"], "슬라이드 3 수치 > 재계약률")
        self.assertEqual(claim_at("21억")["at"], "슬라이드 2 차트 > 2024")
        self.assertEqual(claim_at("20억")["at"], "슬라이드 5 표 > 영업 > 금액")
        english = outline_claims({"pages": [{"title": "Plan"}, {"title": "Two halls", "points": [{"head": "North hall", "text": "It holds 620."}]}]})
        self.assertEqual(english[-1]["at"], "slide 2 point > North hall")


class OutlineTableTest(unittest.TestCase):
    def test_a_table_is_described_by_its_page_its_header_and_its_first_rows(self):
        table, = outline_tables(DECK)
        self.assertEqual((table["path"], table["title"], table["columns"], table["firstColumn"], table["size"]), ("pages[4].table", "용도", ["용도", "금액"], ["제품", "영업"], "2 rows x 2 columns"))


if __name__ == "__main__":
    unittest.main()
