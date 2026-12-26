import unittest

from composed_deck_fixture import SCRIPTS_PATH  # noqa: F401

from deck.compose.forms import Chart, Outline, Page, Series, Table  # noqa: E402
from deck.compose.named_things import recurring_tones, tone_places, with_one_name_each  # noqa: E402


def chart_page(*names: str) -> Page:
    return Page("A chart", form="chart", body=Chart("change", ("1", "2", "3"), tuple(Series(name, ("1", "2", "3")) for name in names), reading="It rises."))


def table_page(*columns: str, choice: str = "") -> Page:
    return Page("A table", form="table", body=Table(("Item", *columns), (("Rent", *("1" for _ in columns)),), choice=choice))


class NamedThingsTest(unittest.TestCase):
    def test_a_name_keeps_its_tone_on_every_page_whatever_stands_beside_it(self):
        outline = Outline((Page("Cover"), chart_page("North", "South"), chart_page("East", "South", "West"), table_page("South", "West")))
        tones = tone_places(outline)
        south = {tones[1][1], tones[2][1]}
        self.assertEqual(len(south), 1)
        self.assertEqual(recurring_tones(outline)["South"], south.pop())
        for places in tones.values():
            self.assertEqual(len(set(places)), len(places))

    def test_a_deck_of_many_charts_of_other_things_is_no_problem(self):
        outline = Outline((Page("Cover"), *(chart_page(*(f"{page}{letter}" for letter in "abcd")) for page in range(6))))
        self.assertEqual(set(tone_places(outline).values()), {(0, 1, 2, 3)})

    def test_one_name_written_two_ways_takes_its_first_writing(self):
        outline = with_one_name_each(Outline((chart_page("City Hall", "River Arts"), table_page("city-hall", "River arts", choice="River arts"))))
        self.assertEqual(outline.pages[1].body.columns, ("Item", "City Hall", "River Arts"))
        self.assertEqual(outline.pages[1].body.choice, "River Arts")

    def test_names_a_digit_tells_apart_stay_apart(self):
        names = ("Hall 1", "Hall 2", "2025", "2026", "A-1", "A-11", "1.5 kW", "15 kW")
        self.assertEqual(with_one_name_each(Outline((table_page(*names),))).pages[0].body.columns[1:], names)


if __name__ == "__main__":
    unittest.main()
