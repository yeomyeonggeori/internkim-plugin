import copy
import unittest

from composed_deck_fixture import SCRIPTS_PATH  # noqa: F401
from deck.compose.blanks import blanked_outline, moved_blanks, removed_pages  # noqa: E402
from deck.compose.claims import outline_claims  # noqa: E402


DECK = {"pages": [
    {"title": "견본테크, 3년 만에 매출 4.5배", "lead": "검증된 수요 위에서 성장합니다. 2025년 흑자를 달성했습니다.", "notes": "매출 10억에서 45억."},
    {"title": "매출이 3년 연속 늘었습니다", "chart": {"shows": "change", "unit": "억", "labels": ["2023", "2024", "2025"], "series": [{"values": [10, 21, 45]}], "highlight": "2025", "reading": "두 해 만에 네 배가 넘었습니다."}},
    {"title": "고객이 남습니다", "figures": [{"value": "92%", "label": "재계약률"}, {"value": "2.1%", "label": "월 해지율", "text": "업계 평균은 모릅니다."}]},
    {"title": "50억으로 다음 성장을 엽니다", "points": [{"head": "제품", "text": "연구개발에 30억을 씁니다."}, {"head": "영업", "text": "국내 시장 점유율 1위를 지킵니다."}]},
    {"title": "용도", "table": {"columns": ["용도", "금액"], "rows": [["제품", "30억"], ["영업", "20억"]], "reading": "제품에 더 씁니다."}},
]}


def claim_at(text: str) -> dict:
    return next(claim for claim in outline_claims(DECK) if claim["text"] == text)


def blanked(paths: list[str], replacements: dict[str, str] | None = None) -> list[dict]:
    return blanked_outline(copy.deepcopy(DECK), paths, replacements or {}).document["pages"]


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


class BlankedOutlineTest(unittest.TestCase):
    def test_a_blanked_sentence_leaves_the_rest_of_its_text(self):
        self.assertEqual(blanked([claim_at("2025년 흑자를 달성했습니다.")["path"]])[0]["lead"], "검증된 수요 위에서 성장합니다.")

    def test_a_point_that_loses_its_text_keeps_its_head_and_one_that_loses_its_head_goes(self):
        self.assertEqual(blanked([claim_at("국내 시장 점유율 1위를 지킵니다.")["path"]])[3]["points"][1]["head"], "영업")
        self.assertEqual([point["head"] for point in blanked(["pages[3].points[1].head"])[3]["points"]], ["제품"])

    def test_a_figure_without_its_value_goes_and_the_other_stays(self):
        self.assertEqual([figure["value"] for figure in blanked([claim_at("92%")["path"]])[2]["figures"]], ["2.1%"])

    def test_a_chart_loses_the_label_whose_value_is_blanked(self):
        chart = blanked([claim_at("45억")["path"]])[1]["chart"]
        self.assertEqual((chart["labels"], chart["series"][0]["values"], "highlight" in chart), (["2023", "2024"], [10, 21], False))

    def test_a_page_left_with_its_title_alone_goes_and_the_cover_stays(self):
        blanking = blanked_outline(copy.deepcopy(DECK), ["pages[2].figures[0].value", "pages[2].figures[1].value", "pages[0].lead#0", "pages[0].lead#1"], {})
        self.assertEqual([page["title"] for page in blanking.document["pages"]], ["견본테크, 3년 만에 매출 4.5배", "매출이 3년 연속 늘었습니다", "50억으로 다음 성장을 엽니다", "용도"])
        self.assertEqual(removed_pages(DECK, blanking), [{"field": "pages[2]", "label": '슬라이드 "고객이 남습니다"', "withdrawn": "slide"}])

    def test_blanks_after_a_page_taken_out_name_the_slide_as_the_deck_now_numbers_it(self):
        blanking = blanked_outline(copy.deepcopy(DECK), ["pages[2].figures[0].value", "pages[2].figures[1].value"], {})
        moved = moved_blanks([{"field": "pages[4].table.rows[1][1]", "label": "슬라이드 5 표 > 영업 > 금액"}, {"field": "pages[2].figures[0].value", "label": "슬라이드 3 수치 > 재계약률"}], blanking)
        self.assertEqual(moved, [{"field": "pages[3].table.rows[1][1]", "label": "슬라이드 4 표 > 영업 > 금액"}])

    def test_a_replacement_takes_the_place_of_the_statement_alone(self):
        pages = blanked([], {"pages[0].lead#0": "계약으로 확인한 수요입니다.", "pages[1].chart.series[0].values[1]": "22억", "pages[3].title": "다음 성장 계획"})
        self.assertEqual(pages[0]["lead"], "계약으로 확인한 수요입니다. 2025년 흑자를 달성했습니다.")
        self.assertEqual(pages[1]["chart"]["series"][0]["values"], [10, 22, 45])
        self.assertEqual(pages[3]["title"], "다음 성장 계획")

    def test_nothing_changes_when_nothing_is_blanked(self):
        self.assertEqual(blanked([]), DECK["pages"])


if __name__ == "__main__":
    unittest.main()
