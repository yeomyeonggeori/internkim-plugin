import json
from pathlib import Path
import re
import tempfile
import unittest
from zipfile import ZipFile

from render_fixture import can_render
from staged_deck_fixture import run_office, write_staged_deck

from deck.deck_source import find_all, parse_source  # noqa: E402
from deck.outline import OutlinePage  # noqa: E402
from deck.page_checks import Page  # noqa: E402
from deck.page_shapes import cover_issues, repeated_rows_issues  # noqa: E402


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
        for shape in ('<span data-figure="1"></span>', "<table></table>", '<figure data-chart="bar"></figure>', '<svg data-drawing></svg>', '<div class="sides"></div>'):
            self.assertEqual(self.refused(ROWS, ROWS + shape), [], shape)


class CoverTest(unittest.TestCase):
    def test_a_cover_is_its_title_and_a_few_lines(self):
        title = "<h1 data-title></h1>"
        self.assertEqual(cover_issues(page(1, f"<p>Who</p>{title}<p>When</p><aside class='notes'>Say it.</aside>", "cover")), [])
        for crowded in ('<span data-figure="1"></span>', "<ul><li>One</li></ul>", "<p>One</p><p>Two</p><p>Three</p><p>Four</p>"):
            self.assertEqual([issue.kind.code for issue in cover_issues(page(1, title + crowded, "cover"))], ["COVER_CROWDED"], crowded)


SIDES = '<h1 data-title>A dry chain and an oiled one sound different</h1><div class="sides"><div><h2>Dry</h2><p class="lead">Squeaks when you pedal backwards and leaves rust on your finger</p></div><div class="inverse"><h2>Oiled</h2><p class="lead">Runs without a sound and shifts on the first click</p></div></div>'
DRAWING = '<style>.parts { display: flex; gap: var(--s5); } .text { width: 440px; } .parts svg { flex: 1; }</style><h1 data-title>The knee stays bent at the lowest pedal</h1><div class="parts"><svg data-drawing viewBox="0 0 640 480"><circle cx="160" cy="350" r="110"/><polyline class="accent" points="250,110 360,210 330,400"/><text x="385" y="215">Knee</text><text x="120" y="230">Wheel</text></svg><div class="text"><p class="lead">Raise the saddle until your heel just reaches the pedal, then drop it by a finger.</p></div></div>'
LISTED = '<h1 data-title>What the last hour showed</h1><ul class="rows">' + "".join(f"<li>{line}</li>" for line in ("Every bike that came in had soft tyres, and most owners had never pressed them", "Half the chains were dry enough to leave rust on a finger after one turn", "Two brake levers touched the bar before the pads had reached the rim", "Nobody had raised a saddle since the day the bike left the shop")) + "</ul>"
LINKED = '<h1 data-title>One desk checks every ticket</h1><p class="lead">Two queues meet at the same desk.</p><figure data-drawing></figure>'
STEP_PAGE = '<h1 data-title>Check the bike in the same order</h1><ol class="steps"><li><h3>Air</h3><p>Press each tyre with your thumb; it should barely give.</p></li><li><h3>Brakes</h3><p>Squeeze both levers; they stop before they touch the bar.</p></li><li><h3>Chain</h3><p>Turn the pedals back and listen for a dry squeak.</p></li></ol>'


EMU_PER_PIXEL = 7620
SLIDE_WIDTH = 1600
ROWS_TOP = 206
ROW_PADDING = 24


def position_of(slide: str, opening: str) -> tuple[float, float]:
    shape = next(shape for shape in slide.split("<p:sp>") if f"<a:t>{opening}" in shape)
    left, top = re.search(r'<a:off x="(\d+)" y="(\d+)"/>', shape).groups()
    return int(left) / EMU_PER_PIXEL, int(top) / EMU_PER_PIXEL


@unittest.skipUnless(can_render(), "needs the renderer")
class BuiltShapesTest(unittest.TestCase):
    def test_a_deck_of_classes_alone_builds_and_its_numbers_and_labels_stay_text(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = write_staged_deck(Path(directory), ["<h1>A bike that starts every morning</h1><p>Workshop evening</p>", STEP_PAGE, SIDES, DRAWING, LINKED, LISTED, '<h1>Bring your bike on Thursday</h1><ol data-asks></ol><p>Tools are on the bench.</p>'])
            outline = json.loads((deck / "outline.json").read_text(encoding="utf-8"))
            outline["pages"][3]["drawing"] = {"shows": "A leg on a bicycle at the lowest pedal", "labels": ["Knee", "Wheel"]}
            outline["pages"][4]["drawing"] = {"shows": "The way to the desk", "links": [["Walk in", "Desk"], ["Ride in", "Desk"], ["Desk", "Bench"], ["Bench", "Walk in"]], "accent": "Desk"}
            outline["pages"][6]["asks"] = ["Bring one spare tube"]
            (deck / "outline.json").write_text(json.dumps(outline), encoding="utf-8")
            for path in (deck / "pages").iterdir():
                path.write_text(re.sub(r"<style>\s*section \{.*?</style>", "", path.read_text(encoding="utf-8"), count=1, flags=re.S), encoding="utf-8")
            envelope = run_office(["create", "build/deck.pptx", "."], deck)
            self.assertNotEqual(envelope["status"], "error", envelope["summary"])
            with ZipFile(deck / "build" / "deck.pptx") as package:
                slides = {number: package.read(f"ppt/slides/slide{number}.xml").decode("utf-8") for number in (2, 4, 5, 6, 7)}
                drawings = [package.read(name).decode("utf-8") for name in package.namelist() if name.endswith(".svg")]
        texts = {number: re.findall(r"<a:t>([^<]*)</a:t>", slide) for number, slide in slides.items()}
        self.assertLessEqual({"1", "2", "3"}, set(texts[2]))
        self.assertIn("Knee", texts[4])
        self.assertTrue(drawings)
        self.assertTrue(all('xmlns="http://www.w3.org/2000/svg"' in drawing for drawing in drawings))
        self.assertIn('descr="A leg on a bicycle at the lowest pedal"', slides[4])
        self.assertLessEqual({"Walk in", "Ride in", "Desk", "Bench"}, set(texts[5]))
        self.assertIn('descr="The way to the desk"', slides[5])
        self.assertGreater(position_of(slides[4], "Raise the saddle")[0], SLIDE_WIDTH / 2)
        self.assertGreater(position_of(slides[6], "Every bike")[1] - ROWS_TOP, ROW_PADDING)
        sizes = {text: int(size) for size, text in re.findall(r'<a:rPr[^>]*\bsz="(\d+)"[^>]*>(?:(?!</a:r>).)*<a:t>([^<]*)</a:t>', slides[7])}
        self.assertEqual(max(sizes, key=sizes.get), "Bring one spare tube", sizes)


if __name__ == "__main__":
    unittest.main()
