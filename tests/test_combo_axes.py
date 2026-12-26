from __future__ import annotations

from pathlib import Path
import random
import sys
import unittest
from xml.etree import ElementTree


SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from charts.combo import combo_chart_space, lines_need_own_axis, zero_aligned_ranges  # noqa: E402


C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
TOLERANCE = 1e-9


def random_group(generator: random.Random) -> list[float]:
    magnitude = 10 ** generator.uniform(-2, 5)
    sign = generator.choice(("positive", "negative", "mixed"))
    low, high = {"positive": (0, 1), "negative": (-1, 0), "mixed": (-1, 1)}[sign]
    return [round(generator.uniform(low, high) * magnitude, 2) for _ in range(generator.randint(1, 8))]


def zero_share(minimum: float, maximum: float) -> float:
    return -minimum / (maximum - minimum)


class ZeroAlignedRangesTest(unittest.TestCase):
    def assert_aligned(self, groups: list[list[float]], ranges: list[tuple[float, float, float]]) -> None:
        for values, (minimum, maximum, step) in zip(groups, ranges):
            self.assertLessEqual(minimum, min(0.0, *values) + TOLERANCE, (groups, ranges))
            self.assertGreaterEqual(maximum, max(0.0, *values) - TOLERANCE, (groups, ranges))
            self.assertAlmostEqual((maximum - minimum) / step, round((maximum - minimum) / step), places=6)
        shares = [zero_share(minimum, maximum) for minimum, maximum, _ in ranges]
        self.assertTrue(all(abs(share - shares[0]) < 1e-6 for share in shares), (groups, ranges))
        intervals = {round((maximum - minimum) / step) for minimum, maximum, step in ranges}
        self.assertEqual(len(intervals), 1, (groups, ranges))

    def test_every_axis_holds_its_values_and_every_zero_sits_at_one_height(self):
        generator = random.Random(20261003)
        for _ in range(2000):
            groups = [random_group(generator) for _ in range(generator.choice((1, 2, 2, 3)))]
            ranges = [(axis.minimum, axis.maximum, axis.step) for axis in zero_aligned_ranges(groups)]
            self.assert_aligned(groups, ranges)

    def test_edge_shapes_keep_the_rule(self):
        for groups in ([[0, 0]], [[-5], [5]], [[-1e-3, -2e-3], [4000, 9000]], [[100, 200], [-3, -1]], [[7], [7]], [[-40, -15, 10, 35], [1.2, 2.8, 4.5, 7.1]]):
            self.assert_aligned(groups, [(axis.minimum, axis.maximum, axis.step) for axis in zero_aligned_ranges(groups)])


class OfficeComboAxesTest(unittest.TestCase):
    def test_a_line_on_its_own_axis_shares_the_columns_zero_in_word_and_powerpoint_charts(self):
        series = [("Revenue", (850.0, 920.0, 1010.0, 1100.0), False), ("Operating margin", (-4.2, -1.1, 2.5, 6.8), True)]
        self.assertTrue(lines_need_own_axis(series))
        axes = combo_chart_space(("FY24", "FY25", "FY26", "FY27"), series, True).findall(f".//{C}valAx")
        limits = [(float(axis.find(f"{C}scaling/{C}min").get("val")), float(axis.find(f"{C}scaling/{C}max").get("val"))) for axis in axes]
        self.assertEqual(len(limits), 2)
        self.assertLessEqual(limits[1][0], -4.2)
        self.assertGreaterEqual(limits[0][1], 1100)
        self.assertAlmostEqual(zero_share(*limits[0]), zero_share(*limits[1]))
        self.assertEqual(axes[1].find(f"{C}delete").get("val"), "0")


class DocumentPreviewAxesTest(unittest.TestCase):
    def preview_look(self, series):
        from doc.model.charts import ChartSpecification, chart_space, read_specification

        class ChartPart:
            blob = ElementTree.tostring(chart_space(ChartSpecification("combo", ("A", "B", "C"), tuple(series))))

        return read_specification(ChartPart()).look(("#4472C4", "#C0504D"))

    def test_the_word_preview_draws_the_axes_the_chart_part_holds(self):
        series = [("Bookings", (1200.0, 1500.0, 1900.0), False), ("Refunds", (-14.0, -9.0, -6.0), True)]
        look = self.preview_look(series)
        self.assertLessEqual(look.secondary_limits[0], -14)
        self.assertAlmostEqual(zero_share(*look.value_limits), zero_share(*look.secondary_limits))

    def test_a_chart_part_without_limits_stays_automatic(self):
        from doc.model.charts import read_specification

        class ChartPart:
            blob = ElementTree.tostring(combo_chart_space(("A", "B"), [("Sales", (5.0, 7.0), False), ("Share", (-0.2, 0.4), True)], False))

        look = read_specification(ChartPart()).look(("#4472C4", "#C0504D"))
        self.assertEqual((look.value_limits, look.secondary_limits), ((None, None), (None, None)))


if __name__ == "__main__":
    unittest.main()
