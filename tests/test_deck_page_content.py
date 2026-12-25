import unittest

import staged_deck_fixture  # noqa: F401

from deck.deck_source import find_all, parse_source  # noqa: E402
from deck.drawings import fitted_drawings  # noqa: E402
from deck.outline import OutlineDrawing, OutlineFigure, OutlinePage  # noqa: E402
from deck.page_checks import Page  # noqa: E402
from deck.page_content import content_issues, repeated_content_issues  # noqa: E402
from deck.page_figures import with_figures  # noqa: E402


ENTRY = OutlinePage(
    "The knee keeps a 25° bend at the lowest pedal", "content",
    ("Raise the saddle: until your heel just reaches the pedal, then drop it by a finger.", "Too low strains the knee. Too high rocks the hips."),
    ("/photos/bench.jpg",),
    figures=(OutlineFigure("Riders", "1,150", "riders", qualifier="about"), OutlineFigure("Bend", "25", "°")),
    drawing=OutlineDrawing("A leg on a bicycle at the lowest pedal", ("Knee", "Pedal")),
)
DRAWN = '<svg data-drawing viewBox="0 0 640 480"><path d="M250 110L360 210L330 400"/><circle class="accent" cx="360" cy="210" r="12"/><text x="385" y="215">Knee</text><text x="345" y="420">Pedal</text></svg>'
BODY = '<div class="sides"><div class="tint"><h2>Raise the saddle</h2><p>until your heel just reaches the pedal</p></div><div><span class="figure" data-figure="2"></span><p>Too low strains the knee.</p></div></div>'


def page(body: str, number: int = 2, entry: OutlinePage = ENTRY) -> Page:
    section = with_figures(f"<section><h1 data-title></h1>{body}<aside class='notes'>Say this.</aside></section>", entry)
    return Page(number, find_all(parse_source(section), "section")[0], entry)


def codes(body: str) -> list[str]:
    return [issue.kind.code for issue in content_issues(page(body))]


class OrnamentTest(unittest.TestCase):
    def test_a_page_of_its_entrys_words_figures_and_labelled_drawing_passes(self):
        self.assertEqual(codes(BODY + DRAWN), [])
        self.assertEqual(codes(BODY + DRAWN + "<p>Too high rocks the hips. About <strong>25°</strong></p>"), [])

    def test_every_way_to_put_an_ornament_on_a_page_is_refused(self):
        for ornament, code in {
            '<svg viewBox="0 0 184 88"><rect width="184" height="88"/></svg>': "DRAWING_NOT_IN_OUTLINE",
            '<svg viewBox="0 0 184 88"><rect width="184" height="88"/><text x="9" y="40">Knee</text></svg>': "DRAWING_NOT_IN_OUTLINE",
            DRAWN: "DRAWING_NOT_IN_OUTLINE",
            '<img src="data:image/svg+xml,%3Csvg/%3E">': "PHOTO_NOT_PLANNED",
            '<div class="accent fill"></div>': "PART_WITHOUT_CONTENT",
            '<i data-icon="truck"></i>': "PART_WITHOUT_CONTENT",
            "<hr>": "PART_WITHOUT_CONTENT",
            '<p class="fill">Knee</p>': "GROUND_AROUND_A_LABEL",
            '<div class="tint"><span>Pedal</span></div>': "GROUND_AROUND_A_LABEL",
            '<p class="label">Bike school</p>': "TEXT_NOT_IN_OUTLINE",
            '<p class="label">★ Knee</p>': "TEXT_NOT_IN_OUTLINE",
            "<p>●</p>": "TEXT_NOT_IN_OUTLINE",
        }.items():
            with self.subTest(ornament=ornament):
                self.assertIn(code, codes(BODY + DRAWN + ornament))

    def test_a_drawing_shows_the_labels_its_entry_lists_and_no_others(self):
        for changed in (DRAWN.replace(">Pedal<", ">Wheel<"), DRAWN.replace("<text x=\"345\" y=\"420\">Pedal</text>", ""), ""):
            self.assertEqual(codes(BODY + changed), ["DRAWING_NOT_IN_OUTLINE"], changed)
        self.assertEqual(codes(BODY + DRAWN.replace('x="385" y="215"', 'x="20" y="40"')), ["DRAWING_LABEL_LOOSE"])
        self.assertEqual(codes(BODY + DRAWN.replace('<circle', '<path d="M300 208L560 208"/><circle')), ["DRAWING_LABEL_STRUCK"])

    def test_a_line_or_a_drawing_that_stands_on_two_pages_is_refused(self):
        tag, first = '<p class="label">Raise the saddle</p>', page(BODY + DRAWN)
        self.assertEqual(repeated_content_issues([first, page(tag, 3), page("<ul><li>Raise the saddle</li></ul>", 4)]), [])
        for number, body in ((3, tag), (3, DRAWN), (3, '<img src="/photos/bench.jpg">'), (3, f"<p>{ENTRY.title}</p>")):
            with self.subTest(body=body):
                earlier = page(body, 2)
                self.assertEqual([issue.location for issue in repeated_content_issues([earlier, page(body, number)]) if issue.location == "page 3"], ["page 3"])


class LeadFigureTest(unittest.TestCase):
    def test_the_largest_number_is_the_one_the_title_states(self):
        self.assertIs(ENTRY.lead, ENTRY.figures[1])
        self.assertEqual(codes(BODY.replace('data-figure="2"', 'data-figure="1"') + DRAWN), ["FIGURE_NOT_LEAD"])
        self.assertEqual(codes(BODY.replace(' data-figure="2"></span>', ">25</span>") + DRAWN), ["FIGURE_NOT_LEAD"])
        styled = with_figures('<section><span data-figure="1"></span><span data-figure="2"></span></section>', ENTRY)
        self.assertIn('class="figure-medium" data-figure="1"', styled)
        self.assertIn('class="figure" data-figure="2"', styled)

    def test_a_figure_stands_as_the_outline_writes_it(self):
        self.assertIn("1,150", with_figures('<section><span data-figure="1"></span></section>', ENTRY))


class DrawingFitTest(unittest.TestCase):
    def test_a_drawing_takes_the_room_its_lines_need_and_says_what_it_shows(self):
        drawing = '<svg data-drawing viewBox="0 0 1600 900"><path d="M200 100L400 300"/></svg>'
        self.assertIn('aria-label="A slope" viewBox="196 96 208 208"', fitted_drawings(drawing, "A slope"))
        plain = '<svg viewBox="0 0 24 24"><path d="M4 4h16"/></svg>'
        self.assertEqual(fitted_drawings(plain, ""), plain)


if __name__ == "__main__":
    unittest.main()
