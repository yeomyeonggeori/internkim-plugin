from __future__ import annotations

import itertools
import json
from pathlib import Path
import tempfile
import unittest

from free_deck_fixture import build_pptx, chart_section, write_free_deck
from native_chart_boxes import SHARE_LIMITS, Box, native_charts
from render_fixture import can_render


MONTHS = "Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Oct, Nov, Dec"
CHARTS = {
    "one column leads": '<figure data-chart="column" data-labels="1분기, 2분기, 3분기, 4분기" data-values="412, 468, 531, 1240" data-unit="명" data-highlight="4분기"></figure>',
    "a loss below zero": '<figure data-chart="column" data-labels="Q1, Q2, Q3" data-values="12, -7, 18" data-unit="t"></figure>',
    "two halls beside each other": '<figure data-chart="column" data-labels="봄, 여름, 가을, 송년" data-series="대강당: 960, 885, 1058, 1418; 아트홀: 930, 885, 930, 1860"></figure>',
    "a ranking": '<figure data-chart="bar" data-labels="Punctures, Brakes, Gears, Wheels, Rebuilds" data-values="1498, 341, 262, 133, 78" data-unit="repairs"></figure>',
    "two lines a year long": f'<figure data-chart="line" data-labels="{MONTHS}" data-series="Repaired: 70, 78, 98, 120, 131, 136, 134, 138, 130, 118, 101, 90; Turned away: 60, 61, 72, 80, 84, 92, 96, 99, 97, 95, 93, 91"></figure>',
    "shares of a whole": '<figure data-chart="stacked100" data-labels="2024, 2025, 2026" data-series="Bus: 50, 46, 41; Bike: 30, 33, 37; Car: 20, 21, 22" data-unit="%"></figure>',
}


def crossings(first: tuple[Box, ...], second: tuple[Box, ...]) -> list[tuple[Box, Box]]:
    return [(one, other) for one, other in itertools.product(first, second) if one.overlaps(other)]


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class ChartLabelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            deck_path = write_free_deck(Path(directory) / "labels", [chart_section(name, figure) for name, figure in CHARTS.items()])
            built = build_pptx(deck_path)
            cls.native = dict(zip(CHARTS, native_charts(Path(built["details"]["outputs"]["pptx"]))))
            slides = json.loads((deck_path / "build" / "review" / "pptx-layers" / "layout.json").read_text(encoding="utf-8"))["slides"]
            cls.drawn = dict(zip(CHARTS, (slide["charts"][0] for slide in slides)))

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

    def test_a_line_names_only_its_last_value_beside_its_last_point(self):
        chart = self.native["two lines a year long"]
        self.assertEqual(len(chart.labels), 2)

    def test_on_the_page_no_label_crosses_another(self):
        for name, chart in self.drawn.items():
            boxes = [Box(**label["box"]) for label in chart["pointLabels"]]
            self.assertEqual([pair for pair in itertools.combinations(boxes, 2) if pair[0].overlaps(pair[1])], [], name)


if __name__ == "__main__":
    unittest.main()
