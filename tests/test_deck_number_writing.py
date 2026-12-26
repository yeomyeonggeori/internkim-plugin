import unittest

from composed_deck_fixture import SCRIPTS_PATH  # noqa: F401

from deck.compose.forms import Figure, Outline, Page, Table  # noqa: E402
from deck.compose.number_writing import can_follow_each_number, grouped_value, in_one_writing, numeric_column, tidied  # noqa: E402
from deck.compose.written import beyond, with_numbers_written_once  # noqa: E402


class NumberWritingTest(unittest.TestCase):
    def test_a_measured_number_takes_its_grouped_writing_everywhere(self):
        texts = ["회비 30000원을 받습니다", "월 30,000원이면 됩니다", "£1200 a year, or £1,200", "12000명이 왔고 12,000명을 넘겼습니다"]
        rewritten = in_one_writing(texts)
        self.assertEqual([rewritten(text) for text in texts], ["회비 30,000원을 받습니다", "월 30,000원이면 됩니다", "£1,200 a year, or £1,200", "12,000명이 왔고 12,000명을 넘겼습니다"])

    def test_the_comma_after_a_number_belongs_to_its_sentence(self):
        texts = ["Sign-off over $200", "Anything over $200, so pause", "30,000원, 1200원", "1,200원"]
        rewritten = in_one_writing(texts)
        self.assertEqual([rewritten(text) for text in texts], ["Sign-off over $200", "Anything over $200, so pause", "30,000원, 1,200원", "1,200원"])

    def test_a_number_without_a_unit_or_with_another_one_is_left_as_it_is_written(self):
        for text in ("2026년 3월 14일, 302호", "Call 555-0142 in 2027", "room 1200, seat 1200", "7:30에서 21:00까지", "v2.10", "ISO 45001", "전화 02-1234-5678", "3 to 2 in 1984", "A4 2장", "12가지 이유", "1만 2천 명과 1만2천명"):
            with self.subTest(text):
                rewritten = in_one_writing([text, "1,200 seats", "£2,026", "45,001원"])
                self.assertEqual(rewritten(text), text)

    def test_korean_particles_and_counters_after_a_number_keep_their_place(self):
        texts = ["1500명이 왔고, 1,500명의 기록과 1500명까지", "5000원씩 5,000원으로", "1200개월은 100년"]
        rewritten = in_one_writing(texts)
        self.assertEqual([rewritten(text) for text in texts], ["1,500명이 왔고, 1,500명의 기록과 1,500명까지", "5,000원씩 5,000원으로", "1200개월은 100년"])

    def test_a_minus_is_a_minus_and_an_area_is_raised(self):
        for given, wanted in (("-34%", "−34%"), ("-£350", "−£350"), ("120m2", "120 m²"), ("3 m3", "3 m³"), ("co-op", "co-op"), ("7-9월", "7-9월"), ("m2 board", "m2 board"), ("CO2 40kg", "CO2 40kg")):
            with self.subTest(given):
                self.assertEqual(tidied(given), wanted)

    def test_a_figure_is_grouped_and_keeps_its_words(self):
        for given, wanted in (("14320명", "14,320명"), ("about 61000 kWh", "about 61,000 kWh"), ("2026", "2026"), ("1억 7,200만 원", "1억 7,200만 원"), ("no figure", "no figure")):
            with self.subTest(given):
                self.assertEqual(grouped_value(given), wanted)

    def test_a_shared_unit_moves_to_the_head_and_a_mixed_column_stays_as_words(self):
        shared = numeric_column(("960만 원", "1,520만 원", "-140만 원", ""))
        self.assertEqual((shared.unit, shared.cells), ("만 원", ("960", "1,520", "−140", "")))
        self.assertEqual(numeric_column(("£4960", "£5,310")).cells, ("4,960", "5,310"))
        self.assertEqual(numeric_column(("46%", "8%")).cells, ("46%", "8%"))
        self.assertEqual(numeric_column(("4,200만원", "0원")).cells, ("4,200만원", "0원"))
        self.assertIsNone(numeric_column(("85대, 도보 4분", "210대")))
        self.assertIsNone(numeric_column(("9 kg", "£4")))

    def test_a_compound_amount_is_a_number_and_stays_as_it_is_written(self):
        for cells in (("4억 2천만원", "2억 6,100만원", "1억 3천만원", "8억원"), ("1조 2,000억원", "8,400억원"), ("-1억 2천만 원", "3억 원")):
            with self.subTest(cells):
                self.assertEqual((numeric_column(cells).unit, numeric_column(cells).cells), ("", cells))

    def test_a_word_after_a_number_never_moves_to_the_head(self):
        for cells in (("1호기", "2호기"), ("9시", "10시")):
            with self.subTest(cells):
                self.assertEqual((numeric_column(cells).unit, numeric_column(cells).cells), ("", cells))

    def test_a_unit_of_several_words_stands_once_and_a_known_one_follows_each_number(self):
        self.assertEqual([can_follow_each_number(unit) for unit in ("건", "breaks", "만 원", "%", "해수면 높이", "tonnes of flour")], [True, True, True, True, False, False])

    def test_an_outline_is_rewritten_in_its_texts_and_never_in_its_names(self):
        page = Page("관객 14320명이 왔습니다", form="figures", body=(Figure("14320명", "관객 수", "예상한 12,000명을 넘었습니다"), Figure("12000명", "예상")))
        table = Page("표", form="table", body=Table(("구분", "2026"), (("관객", "14320명"),), mark="관객"))
        settled = with_numbers_written_once(Outline((page, table)))
        self.assertEqual(settled.pages[0].title, "관객 14,320명이 왔습니다")
        self.assertEqual([figure.value for figure in settled.pages[0].body], ["14,320명", "12,000명"])
        self.assertEqual(settled.pages[1].body.columns, ("구분", "2026"))


class SaidOnceTest(unittest.TestCase):
    def test_a_text_that_adds_no_word_to_its_head_goes(self):
        for text, said in (("해지율은 월 1.8%입니다.", ("해지율", "월 1.8%")), ("월 매출 2026년 3월 1,287만원입니다.", ("월 매출 (2026년 3월)", "1,287만원")), ("국내 공유주방 약 2,900곳입니다.", ("국내 공유주방 수", "약 2,900곳")), ("Bottom gate still sticks.", ("Bottom gate still sticks",))):
            with self.subTest(text):
                self.assertEqual(beyond(text, *said), "")

    def test_a_text_that_adds_anything_stays_as_it_is_written(self):
        for text, said in (("고객 143곳에 월 9만원을 곱한 금액과 같습니다.", ("월 매출", "1,287만원")), ("The bottom gate no longer sticks.", ("Bottom gate still sticks",)), ("필름 2롤이 들어 있습니다.", ("한 학기 회비", "3만원")), ("월급은 25일에 나갑니다.", ("월",))):
            with self.subTest(text):
                self.assertEqual(beyond(text, *said), text)

    def test_only_the_sentence_that_repeats_goes(self):
        self.assertEqual(beyond("회비는 3만원입니다. 필름 2롤이 들어 있습니다.", "회비", "3만원"), "필름 2롤이 들어 있습니다.")


if __name__ == "__main__":
    unittest.main()
