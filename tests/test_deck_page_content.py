from dataclasses import replace
import unittest

import staged_deck_fixture  # noqa: F401

from deck.deck_source import find_all, parse_source  # noqa: E402
from deck.drawings import fitted_drawings  # noqa: E402
from deck.outline import OutlineFigure, OutlinePage  # noqa: E402
from deck.page_checks import Page, repeated_chart_issues  # noqa: E402
from deck.page_content import content_issues, repeated_content_issues  # noqa: E402
from deck.page_figures import with_figures  # noqa: E402
from deck.page_files import filled_section  # noqa: E402
from deck.planned_drawing import OutlineDrawing, Position  # noqa: E402


ENTRY = OutlinePage(
    "The knee keeps a 25° bend at the lowest pedal", "content",
    ("Raise the saddle: until your heel just reaches the pedal, then drop it by a finger.", "Too low strains the knee. Too high rocks the hips."),
    ("/photos/bench.jpg",),
    figures=(OutlineFigure("Riders", "1,150", "riders", qualifier="about"), OutlineFigure("Bend", "25", "°")),
    drawing=OutlineDrawing("A leg on a bicycle at the lowest pedal", ("Knee", "Pedal")),
)
DRAWN = '<svg data-drawing viewBox="0 0 640 480"><path d="M250 110L360 210L330 400"/><circle class="accent" cx="360" cy="210" r="12"/><text x="385" y="215">Knee</text><text x="345" y="420">Pedal</text></svg>'
BODY = '<div class="sides"><div class="tint"><h2>Raise the saddle</h2><p>until your heel just reaches the pedal</p></div><div><h2>Too low</h2><p>strains the knee</p></div></div><div><p class="label">Bend</p><span class="figure" data-figure="2"></span></div>'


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
        for line in ('<path d="M300 208L560 208"/>', '<line x1="300" y1="160" x2="500" y2="260"/>', '<polyline points="300,160 500,260"/>'):
            self.assertEqual(codes(BODY + DRAWN.replace("<circle", f"{line}<circle")), ["DRAWING_LABEL_STRUCK"], line)

    def test_a_line_or_a_drawing_that_stands_on_two_pages_is_refused(self):
        tag, first = '<p class="label">Raise the saddle</p>', page(BODY + DRAWN)
        self.assertEqual(repeated_content_issues([first, page(tag, 3), page("<ul><li>Raise the saddle</li></ul>", 4)]), [])
        for number, body in ((3, tag), (3, DRAWN), (3, '<img src="/photos/bench.jpg">'), (3, f"<p>{ENTRY.title}</p>"), (3, f"<p>{ENTRY.title}: notes</p>")):
            with self.subTest(body=body):
                earlier = page(body, 2)
                self.assertEqual([issue.location for issue in repeated_content_issues([earlier, page(body, number)]) if issue.location == "page 3"], ["page 3"])


class DeclaredDrawingTest(unittest.TestCase):
    WAY = OutlineDrawing("The way aboard", links=(("Arrive", "Ticket"), ("Ticket", "Board")), accent="Ticket")
    CROSSING = OutlineDrawing("The crossing", positions=(Position("Port", "0"), Position("Lighthouse", "12.5")), unit="km")
    PLACE = "<figure data-drawing></figure>"

    def found(self, body: str, drawing: OutlineDrawing) -> list[str]:
        entry = replace(ENTRY, drawing=drawing)
        return [issue.kind.code for issue in content_issues(page(BODY + body, entry=entry))]

    def test_the_build_draws_links_and_positions_in_the_place_the_page_gives(self):
        for drawing in (self.WAY, self.CROSSING):
            self.assertEqual(self.found(self.PLACE, drawing), [])
            for body in ("", DRAWN, self.PLACE + self.PLACE, "<figure data-drawing>Ticket</figure>"):
                self.assertIn("DRAWING_NOT_IN_OUTLINE", self.found(body, drawing), body)
        self.assertIn("DRAWING_NOT_IN_OUTLINE", codes(BODY + self.PLACE))
        filled = filled_section(f"<section>{self.PLACE}</section>", replace(ENTRY, drawing=self.CROSSING))
        self.assertIn('aria-label="The crossing"', filled)
        self.assertIn("12.5 km", filled)

    def test_a_line_that_reads_the_axis_out_again_is_refused(self):
        positions = (Position("Gate", "0"), Position("Shelter", "1.1"), Position("Spring", "3.2"))
        entry = replace(ENTRY, title="The path climbs to the spring", brief=("1.1 km to the shelter, 3.2 km to the spring", "The last stretch is the steep one"), figures=(), photos=(), drawing=OutlineDrawing("The path", positions=positions, unit="km"))
        for line, expected in zip(entry.brief, (["CHART_REPEATED"], [])):
            self.assertEqual([issue.kind.code for issue in repeated_chart_issues(page(f"<figure data-drawing></figure><p>{line}</p>", entry=entry))], expected, line)

    def test_boxes_with_words_and_points_on_a_line_are_not_drawn_by_hand(self):
        boxes = '<svg data-drawing viewBox="0 0 600 200"><rect x="0" y="50" width="200" height="80"/><rect x="400" y="50" width="200" height="80"/><path d="M200 90h200"/><text x="70" y="95">Knee</text><text x="470" y="95">Pedal</text></svg>'
        axis = '<svg data-drawing viewBox="0 0 600 200"><line x1="0" y1="100" x2="600" y2="100"/><circle cx="100" cy="100" r="8"/><circle cx="500" cy="100" r="8"/><text x="80" y="80">Knee</text><text x="480" y="80">Pedal</text></svg>'
        for drawn in (boxes, axis):
            self.assertEqual(codes(BODY + drawn), ["DRAWING_HAS_A_FORM"])


class AsksTest(unittest.TestCase):
    ASKING = replace(ENTRY, type="closing", drawing=None, asks=("Buy a second stand", "Open on Sundays"))

    def test_what_is_asked_for_stands_once_and_nothing_is_set_larger(self):
        line, asks = "<p>Too low strains the knee.</p>", "<ol data-asks></ol>"
        for body, found in ((asks + line, []), (line, ["ASKS_NOT_PLACED"]), (asks + asks + line, ["ASKS_NOT_PLACED"]), (asks + line + '<span class="figure" data-figure="2"></span>', ["FIGURE_NOT_LEAD"])):
            self.assertEqual([issue.kind.code for issue in content_issues(page(body, entry=self.ASKING))], found, body)
        for crowded in (line + asks, asks + line + "<p>Too high rocks the hips.</p><p>Raise the saddle</p>"):
            self.assertEqual([issue.kind.code for issue in content_issues(page(crowded, entry=self.ASKING))], ["ASKS_NOT_PLACED"], crowded)
        self.assertIn("ASKS_NOT_PLACED", codes(BODY + DRAWN + asks))
        echoing = replace(self.ASKING, brief=(*ENTRY.brief, "Buy the second stand", "A second stand serves forty more riders on a Sunday"))
        for echo, found in (("Buy the second stand", ["FIGURE_STATED_TWICE"]), ("A second stand serves forty more riders on a Sunday", [])):
            self.assertEqual([issue.kind.code for issue in content_issues(page(f"{asks}<p>{echo}</p>", entry=echoing))], found, echo)
        self.assertIn("<ol data-asks><li>Buy a second stand</li><li>Open on Sundays</li></ol>", filled_section(f"<section>{asks}</section>", self.ASKING))


class LeadFigureTest(unittest.TestCase):
    def test_the_largest_number_is_the_one_the_title_states(self):
        self.assertIs(ENTRY.lead, ENTRY.figures[1])
        self.assertEqual(codes(BODY.replace('data-figure="2"', 'data-figure="1"') + DRAWN), ["FIGURE_NOT_LEAD"])
        self.assertEqual(codes(BODY.replace(' data-figure="2"></span>', ">25</span>") + DRAWN), ["FIGURE_NOT_LEAD"])
        styled = with_figures('<section><span data-figure="1"></span><span data-figure="2"></span></section>', ENTRY)
        self.assertIn('class="figure-medium" data-figure="1"', styled)
        self.assertIn('class="figure" data-figure="2"', styled)

    def test_a_phrase_does_not_state_its_figure_twice(self):
        self.assertEqual(codes(BODY + DRAWN + '<p>Bend 25 (<span data-figure="2"></span>)</p>'), ["FIGURE_STATED_TWICE"])
        self.assertEqual(codes(BODY + DRAWN + '<p>Bend <span data-figure="2"></span></p>'), [])
        spoken = replace(ENTRY, brief=(*ENTRY.brief, "Bend: 25°", "Riders who bent 25° or more had no pain in the knee after an hour"))
        for line, found in (("Bend: 25°", ["FIGURE_STATED_TWICE"]), ("Riders who bent 25° or more had no pain in the knee after an hour", [])):
            body = f'<div class="parts"><div><span class="figure" data-figure="2"></span><p>{line}</p></div><div><p>Too low strains the knee.</p></div></div>'
            self.assertEqual([issue.kind.code for issue in content_issues(page(body + DRAWN, entry=spoken))], found, line)

    def test_a_line_that_only_lists_the_figures_of_its_page_is_refused(self):
        figures = (OutlineFigure("4분기 매출 목표", "590", "백만원"), OutlineFigure("4분기 고객 목표", "240", "곳"))
        entry = OutlinePage("4분기 목표", "content", ("4분기 목표: 매출 590백만원, 유료 고객 240곳", "590백만원은 3분기보다 11% 많고 240곳은 지금 영업 속도로 닿는다."), (), figures=figures)
        standing = '<div><p class="label">4분기 매출 목표</p><span class="figure-medium" data-figure="1"></span></div><div><p class="label">4분기 고객 목표</p><span class="figure-medium" data-figure="2"></span></div>'
        for line, expected in zip(entry.brief, (["FIGURE_STATED_TWICE"], [])):
            with self.subTest(line=line):
                self.assertEqual([issue.kind.code for issue in content_issues(page(f"{standing}<p>{line}</p>", entry=entry))], expected)

    def test_a_figure_stands_as_the_outline_writes_it(self):
        self.assertIn("1,150", with_figures('<section><span data-figure="1"></span></section>', ENTRY))


class SidesTest(unittest.TestCase):
    def test_both_sides_answer_the_same_points(self):
        entry = OutlinePage("Set the screen at eye level", "content", ("Too low", "Your head tips down", "You lean toward it", "At eye level", "Your head stays upright", "You sit back"), ())
        low, level = ("<h2>Too low</h2><p>Your head tips down</p>", "<h2>At eye level</h2><p>Your head stays upright</p>")
        for right, expected in ((level, []), (level + "<p>You sit back</p>", ["SIDES_UNEVEN"]), (level.replace("h2", "p"), ["SIDES_UNEVEN"])):
            with self.subTest(right=right):
                self.assertEqual([issue.kind.code for issue in content_issues(page(f'<div class="sides"><div>{low}</div><div class="tint">{right}</div></div>', entry=entry))], expected)


class DrawingFitTest(unittest.TestCase):
    def test_a_drawing_takes_the_room_its_lines_need_and_says_what_it_shows(self):
        drawing = '<svg data-drawing viewBox="0 0 1600 900"><path d="M200 100L400 300"/></svg>'
        self.assertIn('aria-label="A slope" viewBox="196 96 208 208"', fitted_drawings(drawing, OutlineDrawing("A slope", ("Top", "Foot"))))
        plain = '<svg viewBox="0 0 24 24"><path d="M4 4h16"/></svg>'
        self.assertEqual(fitted_drawings(plain, None), plain)


if __name__ == "__main__":
    unittest.main()
