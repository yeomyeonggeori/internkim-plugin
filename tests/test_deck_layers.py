import itertools
from pathlib import Path
import tempfile
import unittest

from composed_deck_fixture import COVER, build_deck, drawn_layout, write_deck
from render_fixture import can_render

from core.css_color import contrast_ratio, parse_css_color  # noqa: E402
from deck.compose.blanks import kept_drawing  # noqa: E402
from deck.compose.outline import checked_outline  # noqa: E402


SAID = "다진 흙이라 여기가 무르면 위를 새로 깔아도 다시 꺼집니다."
LONG = "Hot rock that creeps slowly, carries the plates and brings the heat of the middle up to where we feel it as a volcano or a spring."
SIZES = ((4, 10, 30, 100), (100, 30, 10, 4), (35, 2900, 2200, 1200), (1, 1, 1, 1, 1, 400))
DARK = {"paper": "#101820", "ink": "#F4F1EA", "accent": "#F2A541", "support": "#7FB7BE"}
LEAST_CONTRAST = 1.12


def layered(sizes: tuple[int, ...], cut: str, text: str) -> dict:
    layers = [{"head": f"{place} 층", "text": f"{place}. {text}", "size": size} for place, size in enumerate(sizes, start=1)]
    return {"title": f"{len(sizes)}개 층을 자른 모습입니다", "drawing": {"layers": layers, "cut": cut, "unit": "km", "accent": "2 층"}}


def refused_codes(drawing: dict) -> list[str]:
    return [issue.kind.code for issue in checked_outline({"pages": [COVER, {"title": "길의 속", "drawing": drawing}]}, set(), None)[1]]


def touch(first: dict, second: dict, apart: float = 8) -> bool:
    spans = [[(min(line["start"][axis], line["end"][axis]), max(line["start"][axis], line["end"][axis])) for axis in ("x", "y")] for line in (first, second)]
    return all(one[0] < other[1] + apart and other[0] < one[1] + apart for one, other in zip(*spans))


def leaders(slide: dict) -> list[list[dict]]:
    found: list[list[dict]] = []
    for line in slide["connectors"]:
        if found and found[-1][-1]["end"] == line["start"]:
            found[-1].append(line)
        else:
            found.append([line])
    return found


class LayerCheckTest(unittest.TestCase):
    def test_sizes_and_texts_stand_on_every_layer_or_on_none(self):
        layers = [{"head": "표층", "text": SAID, "size": 4}, {"head": "기층", "text": "자갈이 물을 뺍니다.", "size": 10}]
        self.assertEqual(refused_codes({"layers": layers, "unit": "cm"}), [])
        self.assertEqual(refused_codes({"layers": [layers[0], {"head": "기층", "text": "자갈이 물을 뺍니다."}]}), ["DRAWING_INVALID"])
        self.assertEqual(refused_codes({"layers": [layers[0], {"head": "기층", "size": 10}]}), ["TEXTS_UNEVEN"])
        self.assertEqual(refused_codes({"layers": layers, "links": [["표층", "기층"]]}), ["DRAWING_INVALID"])

    def test_a_blanked_size_leaves_every_layer_without_one(self):
        kept = kept_drawing({"layers": [{"head": "표층", "size": 4}, {"head": "기층", "size": None}]})
        self.assertEqual(kept["layers"], [{"head": "표층"}, {"head": "기층"}])


@unittest.skipUnless(can_render(), "the renderer is not available")
class DrawnLayersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.drawn = {}
        pages = [layered(sizes, cut, SAID) for sizes, cut in itertools.product(SIZES, ("side", "round"))]
        pages += [layered(SIZES[2], cut, LONG) for cut in ("side", "round")]
        for name, look, held in (("light", None, pages), ("dark", DARK, pages[:2])):
            with tempfile.TemporaryDirectory() as directory:
                envelope = build_deck(write_deck(Path(directory), [COVER, *held], look))
                if envelope["status"] == "error":
                    raise AssertionError(envelope["summary"])
                cls.drawn[name] = drawn_layout(Path(directory))["slides"][1:]

    def each_page(self):
        for name, slides in self.drawn.items():
            for number, slide in enumerate(slides, start=1):
                with self.subTest(look=name, page=number):
                    yield slide

    def test_no_leader_touches_another(self):
        for slide in self.each_page():
            for first, second in itertools.combinations(leaders(slide), 2):
                self.assertFalse(any(touch(one, other) for one in first for other in second))

    def test_a_layer_is_told_from_its_neighbor(self):
        for slide in self.each_page():
            fills = [parse_css_color(shape["fill"]["color"]).hex_value for shape in slide["shapes"] if shape.get("fill") and shape["box"]["right"] - shape["box"]["left"] > 60]
            self.assertGreaterEqual(min(contrast_ratio(one, other) for one, other in zip(fills, fills[1:])), LEAST_CONTRAST)


if __name__ == "__main__":
    unittest.main()
