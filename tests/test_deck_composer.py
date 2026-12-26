from pathlib import Path
import unittest

from compose_generated_decks import composed_faults
from generated_outlines import OutlineWriter

from deck.compose.arrangements import ARRANGEMENTS, arrangements_for  # noqa: E402
from deck.compose.choice import Candidate, chosen_candidates  # noqa: E402
from deck.compose.composer import composed_deck, placed_outline  # noqa: E402
from deck.compose.forms import Page, outline_of, page_of  # noqa: E402
from deck.compose.measure import Box, InkedText, MeasuredPage, measured_pages  # noqa: E402
from deck.compose.outline import count_issues  # noqa: E402
from deck.compose.sections import Setting, leading_place  # noqa: E402
from deck.compose.written import with_each_thing_said_once  # noqa: E402
from look.seeds import IN_A_ROOM  # noqa: E402


GENERATED_DECKS = (7, 21)


def candidate(name: str, place: int, bottom: float = 790, text: str = "") -> Candidate:
    box = Box("item", 96, 200, 1500, bottom, text, spills=bool(text))
    return Candidate(Setting(name), place, MeasuredPage((box,)))


class ChoiceTest(unittest.TestCase):
    def test_an_arrangement_returns_only_when_no_other_fits(self):
        either = [candidate("rows", 0), candidate("columns", 1)]
        for count in (6, 9, 14):
            families = [chosen.family for chosen in chosen_candidates([list(either) for _ in range(count)])]
            self.assertTrue(all(first != second for first, second in zip(families, families[1:])), families)
        forced = chosen_candidates([[candidate("rows", 0)], list(either), [candidate("rows", 0)]])
        self.assertEqual([chosen.family for chosen in forced], ["rows", "columns", "rows"])

    def test_a_recurring_arrangement_gives_way_across_the_whole_deck(self):
        rows, either = [candidate("rows", 0)], [candidate("rows", 0), candidate("columns", 2)]
        chosen = chosen_candidates([rows, [candidate("chart-over", 0)], rows, [candidate("table-full", 0)], either])
        self.assertEqual(chosen[-1].family, "columns")

    def test_an_arrangement_that_ends_at_mid_page_gives_way_to_one_that_reaches_the_lower_third(self):
        chosen, = chosen_candidates([[candidate("columns", 0, bottom=520), candidate("rows", 1, bottom=640)]])
        self.assertEqual(chosen.family, "rows")

    def test_a_table_whose_cells_stay_whole_wins_over_one_that_wraps_them(self):
        wrapped = MeasuredPage((Box("drawn", 96, 200, 1000, 790), *(Box("cell", 96, 200, 300, 300, "Harbour Electrical", lines=2) for _ in range(2))))
        chosen, = chosen_candidates([[Candidate(Setting("table-beside"), 0, wrapped), candidate("table-full", 1)]])
        self.assertEqual(chosen.setting.arrangement, "table-full")

    def test_letters_that_reach_the_line_under_them_are_a_fault(self):
        rule = Box("rule", 96, 540, 866, 542)
        for written, collisions in (("5월 8일", 1), ("5 8", 0)):
            figure = Box("text", 96, 290, 860, 503, written, inked=(InkedText(written, "MaruBuri", 700, 224, 510, 510),))
            with self.subTest(written):
                self.assertEqual(len(MeasuredPage((figure, rule)).collisions), collisions)

    def test_a_text_wider_than_its_own_column_is_a_fault(self):
        self.assertTrue(candidate("columns", 0).fits)
        self.assertFalse(candidate("columns", 0, text="1,240,000원").fits)

    def test_points_of_which_some_have_no_text_stand_with_each_text_under_its_head(self):
        points = [{"head": "Bring a coat"}, {"head": "The door", "text": "It opens at nine."}, {"head": "The key", "text": "One person keeps it."}]
        self.assertEqual(arrangements_for(page_of({"title": "The visit", "points": points}), is_cover=False), ("stacked",))

    def test_a_point_left_alone_is_set_as_large_as_a_single_ask(self):
        outline = with_each_thing_said_once(outline_of({"pages": [{"title": "안내"}, {"title": "주차는 건물 지하 2층, 한 시간 무료입니다", "points": [{"head": "건물 지하 2층"}, {"head": "차 번호를 말씀해 주세요", "text": "접수할 때 알려 주시면 됩니다."}]}]}))
        self.assertEqual(arrangements_for(outline.pages[1], False), ("asks",))

    def test_the_figure_the_title_names_leads_and_the_others_keep_their_order(self):
        figures = outline_of({"pages": [{"title": "Rent", "figures": [{"value": value, "label": "a plot"} for value in ("£70", "£78", "58")]}]}).pages[0].body
        for title, place in (("The rent rises to £78 a plot", 1), ("All 58 plots pay it", 2), ("£780 a year in all", 0), ("The rent rises", 0)):
            with self.subTest(title):
                self.assertEqual(leading_place(figures, title), place)

    def test_the_figure_the_title_names_first_leads_however_its_decimals_are_written(self):
        for values, title, place in ((("214", "61", "28.5%"), "61 of 214 customers still call version 2", 1), (("£2.30", "10.0 pts", "£23.00"), "Extra survivors cost £23 each", 2)):
            figures = outline_of({"pages": [{"title": title, "figures": [{"value": value, "label": "a count"} for value in values]}]}).pages[0].body
            with self.subTest(title):
                self.assertEqual(leading_place(figures, title), place)

    def test_pages_that_are_one_sentence_share_a_size(self):
        short, long = [[Candidate(Setting("statement", size), 0, MeasuredPage((Box("title", 96, 100, 1500, 700),))) for size in sizes] for sizes in (("open", "roomy", "regular"), ("regular", "compact"))]
        self.assertEqual({chosen.setting.size for chosen in chosen_candidates([short, long, short])}, {"regular"})

    def test_a_unit_written_shorter_still_names_the_leading_figure_and_one_digit_does_not(self):
        figures = outline_of({"pages": [{"title": "Rent", "figures": [{"value": value, "label": "a plot"} for value in ("£70", "5 yrs", "2.4 yrs")]}]}).pages[0].body
        self.assertEqual([leading_place(figures, title) for title in ("It pays back in 2.4 years", "It opens on 5 May")], [2, 0])

    def test_what_the_title_says_is_not_said_again_under_it(self):
        def settled(page: dict) -> Page:
            return with_each_thing_said_once(outline_of({"pages": [page]})).pages[0]

        points = settled({"title": "Call 555-0142 with questions", "points": [{"head": "Call 555-0142"}, {"head": "Come on Thursday"}]})
        self.assertEqual([point.head for point in points.body], ["Come on Thursday"])
        ask = settled({"title": "Buy the second boat", "lead": "The vote is open.", "asks": [{"head": "Buy the second boat", "text": "It costs £900."}]})
        self.assertEqual((ask.form, ask.lead), ("", "The vote is open. It costs £900."))

    def test_every_form_names_arrangements_that_exist(self):
        for seed in range(30):
            for page in outline_of(OutlineWriter(seed).outline()).pages:
                self.assertLessEqual(set(arrangements_for(page, is_cover=False)), set(ARRANGEMENTS))


class PlacedPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ends = ((40, 22300), (30, 15799), (20, 11792), (10, 10060))
        series = [{"name": f"Hall {place}", "values": [start * 1000, 21000, 24000, end]} for place, (start, end) in enumerate(ends, start=1)]
        chart = {"shows": "change", "unit": "£", "labels": ["2023", "2024", "2025", "2026"], "series": series, "reading": "One hall pulls away."}
        figures = [{"value": "102,000 kWh", "label": "saved a year", "text": "The lamps burn from nine in the morning until the last visitor has left, on every day but Christmas, in all six of the galleries on both floors of the museum."}]
        outline = outline_of({"pages": [{"title": "The halls"}, {"title": "One hall pulls away", "chart": chart}, {"title": "The lamps cost less", "figures": figures}]})
        cls.deck, cls.issues = composed_deck(placed_outline(outline, OutlineWriter(1).look(IN_A_ROOM), Path.cwd()))

    def test_a_title_taller_than_its_page_is_measured_to_its_last_line(self):
        title = '<h1 data-title class="display" style="font-size: 202px; width: 1408px">Q1. How many hearts does an octopus have?</h1>'
        measured = measured_pages([f'<section class="page measured">{title}</section>'], OutlineWriter(1).look(IN_A_ROOM), Path.cwd())[0]
        self.assertGreater(measured.overflow, 0)

    def test_the_values_at_the_ends_of_close_lines_keep_clear_of_each_other(self):
        self.assertEqual(self.issues, [])
        self.assertIn("£22,300", [box.text for box in self.deck.measured[1].boxes])

    def test_a_number_and_its_smaller_unit_are_one_line(self):
        lines = {start: box.lines for box in self.deck.measured[2].boxes for start in ("102,000", "The lamps burn") if box.text.startswith(start)}
        self.assertEqual(lines["102,000"], 1)
        self.assertGreater(lines["The lamps burn"], 1)


class LongTableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = [[f"Branch {place}", f"{place * 731:,}", f"£{place * 5120:,}"] for place in range(1, 25)]
        table = {"columns": ["Branch", "Visitors", "Income"], "rows": rows, "total": ["Every branch of the library", "219,300", "£1,536,000"], "mark": "Branch 9", "reading": "The later branches earn more."}
        cls.outline = outline_of({"pages": [{"title": "The branches"}, {"title": "Income grew", "table": table, "caveat": "Loans are not counted.", "notes": "Start with the ninth."}, {"title": "What is next"}]})
        cls.placed = placed_outline(cls.outline, OutlineWriter(1).look(), Path.cwd())
        cls.deck, cls.issues = composed_deck(cls.placed)
        cls.parts = [page for page, number in zip(cls.deck.outline.pages, cls.deck.page_numbers) if number == 2]
        cls.measured = [held for held, number in zip(cls.deck.measured, cls.deck.page_numbers) if number == 2]

    def test_every_row_stands_once_and_the_last_slide_closes_the_table(self):
        self.assertEqual(self.issues, [])
        self.assertGreater(len(self.parts), 1)
        self.assertEqual([place for page in self.parts for place in page.body.shown_places], list(range(25)))
        self.assertGreater(len(self.parts[-1].body.shown_places), 1)
        self.assertEqual([bool(page.caveat and page.body.reading) for page in self.parts], [False] * (len(self.parts) - 1) + [True])
        self.assertEqual([bool(page.notes) for page in self.parts], [True] + [False] * (len(self.parts) - 1))

    def test_the_slides_repeat_the_title_and_the_head_in_the_same_places(self):
        heads = {tuple((box.text, box.left, box.top, box.right) for box in held.boxes if box.kind == "cell")[:3] for held in self.measured}
        self.assertEqual(len(heads), 1)
        self.assertEqual([page.written_title for page in self.parts], [f"Income grew ({number}/{len(self.parts)})" for number in range(1, len(self.parts) + 1)])

    def test_the_slides_count_and_the_check_says_what_to_do(self):
        count = 2 + len(self.parts)
        self.assertEqual(count_issues(self.outline, self.placed.slides_of_each_page, count), [])
        issue, = count_issues(self.outline, self.placed.slides_of_each_page, 3)
        self.assertIn(f"3 pages make {count} slides, but 3 were requested", issue.message)
        self.assertIn("keep the rows the title needs", issue.suggestion)


class GeneratedDeckTest(unittest.TestCase):
    def test_a_generated_deck_composes_without_a_collision_or_is_refused(self):
        for seed in GENERATED_DECKS:
            with self.subTest(seed):
                self.assertEqual(composed_faults(seed)[0], [])


if __name__ == "__main__":
    unittest.main()
