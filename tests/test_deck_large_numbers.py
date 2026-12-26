import html
import json
from pathlib import Path
import tempfile
import unittest

from pptx import Presentation

from composed_deck_fixture import draw_pages
from render_fixture import can_render

NUMBER_STYLE = ".reading { font-size: var(--size-figure); line-height: 1; } .reading .unit { font-size: 0.3em; } figure[data-chart] { height: 620px; } figure.small { width: 520px; height: 240px; }"
NUMBERS = '<section class="page size-regular"><h2>처리 현황</h2><p class="reading">74<span class="unit">일</span></p><p class="reading">3.5<span class="unit"> 시간</span></p><p class="value figure-medium">1,440%</p></section>'
RING_PLAN = html.escape(json.dumps({"unit": "%", "labels": ["동부 물류 거점", "그 밖의 거점"], "series": [{"name": "", "values": [62, 38]}], "highlight": ""}, ensure_ascii=False))


def ring_page(size: str) -> str:
    return f'<section class="page size-regular"><h2>비중</h2><figure class="{size}" data-chart="donut" data-plan="{RING_PLAN}"></figure></section>'


def ring_center_size(paragraphs: list) -> int:
    return max(paragraph.runs[0].font.size for paragraph in paragraphs if "".join(run.text for run in paragraph.runs) == "62%")


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class LargeNumberTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            drawn = draw_pages(Path(directory), [NUMBERS, ring_page("large"), ring_page("small")], {"display": "Paperlogy"}, NUMBER_STYLE)
            slides = [[paragraph for shape in slide.shapes if shape.has_text_frame for paragraph in shape.text_frame.paragraphs] for slide in Presentation(str(drawn.pptx_path)).slides]
        cls.paragraphs = slides[0]
        cls.large_ring, cls.small_ring = (ring_center_size(paragraphs) for paragraphs in slides[1:])

    def paragraph(self, text: str):
        return next(paragraph for paragraph in self.paragraphs if "".join(run.text for run in paragraph.runs) == text)

    def test_a_unit_set_smaller_than_its_number_stands_clear_of_the_last_digit(self):
        runs = self.paragraph("74일").runs
        self.assertEqual([(run.text, run.font.size) for run in runs], [("7", runs[0].font.size), ("4", runs[0].font.size), ("일", runs[2].font.size)])
        self.assertGreater(int(runs[1]._r.rPr.get("spc", "0")), 0)
        self.assertGreater(runs[0].font.size, runs[2].font.size)

    def test_digits_of_a_figure_never_touch_and_are_never_pulled_together(self):
        runs = self.paragraph("1,440%").runs
        spacing = [(run.text, int(run._r.rPr.get("spc", "0"))) for run in runs]
        self.assertTrue(all(space > 0 for text, space in spacing if "4" in text), spacing)
        self.assertTrue(all(space >= 0 for _, space in spacing), spacing)
        self.assertEqual({run._r.rPr.get("kern") for run in runs}, {"0"})

    def test_a_unit_the_writer_already_set_apart_is_left_alone(self):
        self.assertEqual([run.text for run in self.paragraph("3.5 시간").runs], ["3.5", " 시간"])

    def test_the_text_in_a_ring_is_set_small_enough_for_its_hole(self):
        self.assertLess(self.small_ring, self.large_ring)


if __name__ == "__main__":
    unittest.main()
