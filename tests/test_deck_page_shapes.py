from pathlib import Path
import re
import tempfile
import unittest
from zipfile import ZipFile

from render_fixture import can_render
from staged_deck_fixture import run_office, write_staged_deck

from deck.deck_source import find_all, parse_source  # noqa: E402
from deck.drawings import fitted_drawings, loose_label_issues  # noqa: E402
from deck.outline import OutlinePage  # noqa: E402
from deck.page_checks import Page  # noqa: E402
from deck.page_shapes import cover_issues, repeated_rows_issues  # noqa: E402
from deck.signature import read_signature  # noqa: E402


ROWS = "<h1 data-title></h1><ul class='rows'><li><h3>Air</h3><p>Press each tyre.</p></li><li><h3>Chain</h3><p>Listen for a squeak.</p></li></ul>"
STEPS = ROWS.replace("<ul class='rows'>", "<ol class='steps'>").replace("</ul>", "</ol>")


def page(number: int, markup: str, page_type: str = "content") -> Page:
    return Page(number, find_all(parse_source(f"<section>{markup}</section>"), "section")[0], OutlinePage("Title", page_type, ("a fact",), ()))


class RowsPageTest(unittest.TestCase):
    def refused(self, *bodies: str) -> list[str]:
        pages = [page(number, body) for number, body in enumerate(bodies, start=2)]
        return [issue.location for issue in repeated_rows_issues(pages, ["cover", *("content" for _ in bodies), "closing"])]

    def test_one_page_in_three_may_be_rows_of_text(self):
        self.assertEqual(self.refused(ROWS, STEPS, STEPS), [])
        self.assertEqual(self.refused(ROWS, STEPS, ROWS), ["page 4"])
        self.assertEqual(self.refused(ROWS, STEPS, ROWS, STEPS, STEPS, STEPS), [])

    def test_a_page_led_by_a_figure_a_table_a_chart_or_a_drawing_is_not_rows(self):
        for shape in ('<span data-figure="1"></span>', "<table></table>", '<figure data-chart="bar"></figure>', '<svg class="drawing"></svg>', '<div class="sides"></div>'):
            self.assertEqual(self.refused(ROWS, ROWS + shape), [], shape)


class CoverTest(unittest.TestCase):
    def test_a_cover_is_its_title_and_a_few_lines(self):
        title = "<h1 data-title></h1>"
        self.assertEqual(cover_issues(page(1, f"<p>Who</p>{title}<p>When</p><aside class='notes'>Say it.</aside>", "cover")), [])
        for crowded in ('<span data-figure="1"></span>', "<ul><li>One</li></ul>", "<p>One</p><p>Two</p><p>Three</p><p>Four</p>"):
            self.assertEqual([issue.kind.code for issue in cover_issues(page(1, title + crowded, "cover"))], ["COVER_CROWDED"], crowded)


class DrawingTest(unittest.TestCase):
    LINES = '<path d="M200 100L400 300"/><circle cx="300" cy="200" r="20"/>'

    def drawing(self, label: str) -> str:
        return f'<svg class="drawing" viewBox="0 0 1600 900">{self.LINES}{label}</svg>'

    def test_a_drawing_takes_the_room_its_lines_need(self):
        self.assertIn('viewBox="196 96 208 208"', fitted_drawings(self.drawing("")))
        plain = '<svg viewBox="0 0 24 24"><path d="M4 4h16"/></svg>'
        self.assertEqual(fitted_drawings(plain), plain)

    def test_a_label_stands_beside_the_part_it_names(self):
        for label, codes in (('<text x="330" y="200">Knee</text>', []), ('<text x="20" y="40">Backrest</text>', ["DRAWING_LABEL_LOOSE"])):
            found = loose_label_issues(parse_source(self.drawing(label)), "page 2")
            self.assertEqual([issue.kind.code for issue in found], codes, label)


class SignatureTest(unittest.TestCase):
    def read(self, markup: str):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "signature.svg").write_text(markup, encoding="utf-8")
            return read_signature(Path(directory))

    def test_only_the_shapes_and_their_classes_reach_the_page(self):
        drawn, issues = self.read('<svg viewBox="0 0 184 88" onload="run()"><rect class="solid accent" width="184" height="88" fill="#123456" onclick="run()"/><path class="paper" d="M8 80h168"/></svg>')
        self.assertEqual(issues, [])
        self.assertIn('<rect class="solid accent" width="184" height="88"/>', drawn.markup)
        self.assertNotIn("run()", drawn.markup)

    def test_the_mark_stands_on_the_largest_solid_shape_clear_of_what_is_drawn_on_it(self):
        drawn, issues = self.read('<svg viewBox="0 0 184 88"><path class="solid accent" d="M3 3h157v60H3z"/><circle class="solid paper" cx="23" cy="33" r="10"/><path d="M80 63v22m-20 0h40"/></svg>')
        self.assertEqual((issues, drawn.ground), ([], "accent"))
        self.assertAlmostEqual(drawn.ratio, 163 / 88, places=2)
        self.assertAlmostEqual(drawn.room["left"], 33 / 163, places=2)
        self.assertAlmostEqual(drawn.room["height"], 60 / 88, places=2)

    def test_a_signature_that_is_missing_or_more_than_shapes_is_refused(self):
        self.assertEqual([issue.kind.code for issue in read_signature(Path(tempfile.gettempdir(), "no-such-deck"))[1]], ["SIGNATURE_MISSING"])
        for markup in ("<svg", '<svg viewBox="0 0 9 9"></svg>', "<svg><rect/></svg>", '<svg viewBox="0 0 9 9"><text>Hi</text></svg>', f'<svg viewBox="0 0 9 9">{"<rect/>" * 13}</svg>', '<svg viewBox="0 0 184 88"><rect class="solid accent" width="184" height="88"/></svg>', '<svg viewBox="0 0 90 90"><circle class="solid accent" cx="45" cy="45" r="40"/></svg>', '<svg viewBox="0 0 184 88"><rect class="solid accent" width="184" height="88"/><path d="M20 70C60 70 60 30 120 30"/></svg>'):
            self.assertEqual([issue.kind.code for issue in self.read(markup)[1]], ["SIGNATURE_INVALID"], markup)


SIDES = '<h1 data-title>A dry chain and an oiled one sound different</h1><div class="sides"><div><h2>Dry</h2><p class="lead">Squeaks when you pedal backwards and leaves rust on your finger</p></div><div class="inverse"><h2>Oiled</h2><p class="lead">Runs without a sound and shifts on the first click</p></div></div>'
DRAWING = '<style>.parts { display: flex; gap: var(--s5); } .text { width: 440px; } .picture { flex: 1; display: flex; }</style><h1 data-title>The knee stays bent at the lowest pedal</h1><div class="parts"><div class="text"><p class="lead">Raise the saddle until your heel just reaches the pedal, then drop it by a finger.</p></div><div class="picture"><svg class="drawing" viewBox="0 0 640 480"><circle cx="160" cy="350" r="110"/><polyline class="accent" points="250,110 360,210 330,400"/><text x="385" y="215">Knee</text></svg></div></div>'
STEP_PAGE = '<h1 data-title>Check the bike in the same order</h1><ol class="steps"><li><h3>Air</h3><p>Press each tyre with your thumb; it should barely give.</p></li><li><h3>Brakes</h3><p>Squeeze both levers; they stop before they touch the bar.</p></li><li><h3>Chain</h3><p>Turn the pedals back and listen for a dry squeak.</p></li></ol>'


@unittest.skipUnless(can_render(), "needs the renderer")
class BuiltShapesTest(unittest.TestCase):
    def test_a_deck_of_classes_alone_builds_and_its_numbers_marks_and_labels_stay_text(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = write_staged_deck(Path(directory), ["<h1>A bike that starts every morning</h1><p>Workshop evening</p>", STEP_PAGE, SIDES, DRAWING, "<h1>Bring your bike on Thursday</h1><p>Tools are on the bench.</p>"])
            for path in (deck / "pages").iterdir():
                path.write_text(re.sub(r"<style>\s*section \{.*?</style>", "", path.read_text(encoding="utf-8"), count=1, flags=re.S), encoding="utf-8")
            envelope = run_office(["create", "build/deck.pptx", "."], deck)
            self.assertNotEqual(envelope["status"], "error", envelope["summary"])
            with ZipFile(deck / "build" / "deck.pptx") as package:
                slides = {number: package.read(f"ppt/slides/slide{number}.xml").decode("utf-8") for number in (2, 4)}
                drawings = [package.read(name).decode("utf-8") for name in package.namelist() if name.endswith(".svg")]
        texts = {number: re.findall(r"<a:t>([^<]*)</a:t>", slide) for number, slide in slides.items()}
        self.assertLessEqual({"1", "2", "3"}, set(texts[2]))
        self.assertIn("Knee", texts[4])
        self.assertTrue(drawings)
        self.assertTrue(all('xmlns="http://www.w3.org/2000/svg"' in drawing for drawing in drawings))
        signature = slides[4].index('name="Icon signature"')
        self.assertLess(signature, slides[4].index("<a:t>4</a:t>"))


if __name__ == "__main__":
    unittest.main()
