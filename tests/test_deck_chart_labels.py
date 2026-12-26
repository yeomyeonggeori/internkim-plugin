from __future__ import annotations

import itertools
from pathlib import Path
import tempfile
import unittest

from composed_deck_fixture import draw_pages, read_look, write_deck
from native_chart_boxes import SHARE_LIMITS, Box, native_charts
from render_fixture import can_render

from deck.compose.forms import outline_of  # noqa: E402
from deck.compose.measure import measured_pages  # noqa: E402
from deck.compose.sections import DeckFrame, Setting, section_markup  # noqa: E402


DECK_TITLE = "차트 라벨 점검"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def series(values: list[int], name: str = "") -> dict:
    return {"name": name, "values": values}


def chart_fields(shows: str, labels: list[str], lines: list[dict], unit: str = "", highlight: str = "") -> dict:
    return {"shows": shows, "labels": labels, "series": lines, "unit": unit, "highlight": highlight, "reading": "모양이 뜻하는 바입니다."}


CHARTS = {
    "one column leads": ("column", chart_fields("change", ["1분기", "2분기", "3분기", "4분기"], [series([412, 468, 531, 1240])], "명", "4분기")),
    "a loss below zero": ("column", chart_fields("change", ["Q1", "Q2", "Q3"], [series([12, -7, 18])], "t")),
    "two halls beside each other": ("column", chart_fields("change", ["봄", "여름", "가을", "송년"], [series([960, 885, 1058, 1418], "대강당"), series([930, 885, 930, 1860], "아트홀")])),
    "amounts wider than their bars": ("column", chart_fields("change", ["2021", "2022", "2023", "2024", "2025", "2026"], [series([12400, 12950, 13800, 14200, 15100, 16850], "Rent"), series([12100, 12100, 12800, 9100, 14900, 16700], "Grant")], "£")),
    "a ranking": ("bar", chart_fields("ranking", ["Punctures", "Brakes", "Gears", "Wheels", "Rebuilds"], [series([1498, 341, 262, 133, 78])], "repairs")),
    "a ranking of long names": ("bar", chart_fields("ranking", ["Biochar with green compost and bark mulch", "Compost", "Control"], [series([160, 154, 136])], "cm")),
    "two lines a year long": ("line", chart_fields("change", MONTHS, [series([70, 78, 98, 120, 131, 136, 134, 138, 130, 118, 101, 90], "Repaired"), series([60, 61, 72, 80, 84, 92, 96, 99, 97, 95, 93, 91], "Turned away")])),
    "shares of a whole": ("stacked100", chart_fields("share", ["2024", "2025", "2026"], [series([50, 46, 41], "Bus"), series([30, 33, 37], "Bike"), series([20, 21, 22], "Car")], "%")),
}


def chart_sections() -> list[str]:
    pages = outline_of({"pages": [{"title": name, "chart": fields} for name, (_, fields) in CHARTS.items()]}).pages
    frame = DeckFrame(DECK_TITLE, "tint")
    return [section_markup(page, number, Setting("chart-over", "regular", kind), frame) for number, (page, (kind, _)) in enumerate(zip(pages, CHARTS.values()), start=1)]


def crossings(first: tuple[Box, ...], second: tuple[Box, ...]) -> list[tuple[Box, Box]]:
    return [(one, other) for one, other in itertools.product(first, second) if one.overlaps(other)]


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class ChartLabelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            drawn = draw_pages(Path(directory), chart_sections())
            cls.native = dict(zip(CHARTS, native_charts(drawn.pptx_path)))
            cls.drawn = dict(zip(CHARTS, (slide["charts"][0] for slide in drawn.layout["slides"])))

    def test_every_value_axis_carries_the_limits_the_page_was_drawn_with(self):
        for name, chart in self.native.items():
            drawn = self.drawn[name]["valueRange"]
            self.assertEqual(chart.limits, (drawn["minimum"], drawn["maximum"]) if drawn else SHARE_LIMITS, name)
        self.assertEqual([name for name, chart in self.drawn.items() if not chart["valueRange"]], ["shares of a whole"])

    def test_in_the_powerpoint_no_label_crosses_a_mark_or_another_label_or_leaves_its_frame(self):
        for name, chart in self.native.items():
            is_inside = name == "shares of a whole"
            self.assertTrue(chart.labels, name)
            self.assertEqual([] if is_inside else crossings(chart.labels, chart.marks), [], name)
            self.assertEqual([pair for pair in itertools.combinations(chart.labels, 2) if pair[0].overlaps(pair[1])], [], name)
            for label in chart.labels:
                self.assertTrue(label.left >= -0.5 and label.top >= -0.5 and label.right <= chart.width + 0.5 and label.bottom <= chart.height + 0.5, (name, label, chart.width, chart.height))

    def test_the_longest_name_of_a_ranking_stands_whole_on_one_line_beside_its_bar(self):
        with tempfile.TemporaryDirectory() as directory:
            look = read_look(write_deck(Path(directory), []))
            measured = dict(zip(CHARTS, measured_pages(chart_sections(), look, Path(directory))))["a ranking of long names"]
        name = next(box for box in measured.boxes if box.text.startswith("Biochar"))
        first_bar = min(box.left for box in measured.boxes if box.kind == "mark")
        chart = self.native["a ranking of long names"]
        self.assertEqual((name.lines, name.spills), (1, False))
        self.assertTrue(measured.frame.left <= name.left and name.right < first_bar, name)
        self.assertAlmostEqual(chart.plot.left / chart.width, (first_bar - measured.frame.left) / (measured.frame.right - measured.frame.left), places=2)

    def test_a_name_on_an_axis_wraps_only_at_a_space(self):
        with tempfile.TemporaryDirectory() as directory:
            look = read_look(write_deck(Path(directory), []))
            for names, broken in (([f"2025-{month:02}" for month in range(1, 13)], 12), ([f"2025 {month:02}" for month in range(1, 13)], 0)):
                page = outline_of({"pages": [{"title": "Months", "chart": chart_fields("change", names, [series(list(range(12)))])}]}).pages[0]
                measured = measured_pages([section_markup(page, 1, Setting("chart-beside", "regular", "line"), DeckFrame(DECK_TITLE, "tint"))], look, Path(directory))[0]
                self.assertEqual(len(measured.broken_words), broken)

    def test_a_line_names_only_its_last_value_beside_its_last_point(self):
        chart = self.native["two lines a year long"]
        self.assertEqual(len(chart.labels), 2)

    def test_on_the_page_no_label_crosses_another(self):
        for name, chart in self.drawn.items():
            boxes = [Box(**label["box"]) for label in chart["pointLabels"]]
            self.assertEqual([pair for pair in itertools.combinations(boxes, 2) if pair[0].overlaps(pair[1])], [], name)


if __name__ == "__main__":
    unittest.main()
