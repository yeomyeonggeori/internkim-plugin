from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import openpyxl
from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml.ns import qn

from png_fixture import read_png, write_png
from render_fixture import can_render
from composed_deck_fixture import COVER, build_deck, drawn_layout, run_office, write_deck


SCRIPTS_PATH = Path(__file__).resolve().parents[1] / "skills" / "office" / "scripts"
sys.path.insert(0, str(SCRIPTS_PATH))

from deck.deck_look import as_deck_look  # noqa: E402
from deck.compose.arrangements import chart_kinds  # noqa: E402
from deck.compose.forms import CHART_LABELS, CHART_SERIES, SHOWS, Chart, Series  # noqa: E402
from deck.pptx_export.editable import read_text_layers, write_editable_pptx  # noqa: E402
from deck.pptx_export.theme import deck_theme  # noqa: E402
from look.plain import plain_look  # noqa: E402
from deck.pptx_export.charts import BAR_DIRECTIONS, DONUT, LINE  # noqa: E402
from powerpoint.preview.chart_look import chart_look, chart_model  # noqa: E402
from powerpoint.description import chart_details  # noqa: E402
from powerpoint.model.inheritance import slide_context  # noqa: E402
from charts.svg import chart_svg  # noqa: E402


ACCENT = "rgb(26, 86, 219)"
MUTED = "rgb(200, 210, 224)"
SECOND = "rgb(141, 176, 238)"
TEXT = {"fontFamily": "Paperlogy", "fontWeight": 600, "sizePx": 19, "color": "rgb(47, 61, 82)"}
STRONG = {"fontFamily": "Paperlogy", "fontWeight": 700, "sizePx": 21, "color": "rgb(12, 26, 48)"}
EXPECTED_TYPES = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "stacked100": XL_CHART_TYPE.COLUMN_STACKED_100,
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "donut": XL_CHART_TYPE.DOUGHNUT,
}


def chart_layout(kind: str, series: list[dict], **overrides) -> dict:
    labels = ["1분기", "2분기", "3분기"]
    is_round = kind == "donut"
    series_colors = [ACCENT, SECOND][: len(series)]
    points = [[ACCENT, SECOND, MUTED]] if is_round else [[color] * len(labels) for color in series_colors]
    layout = {
        "type": kind, "labels": labels, "series": series, "units": ["억"] * len(series), "decimals": [0] * len(series), "startsAtZero": kind != "line",
        "valueRange": {"minimum": 50, "maximum": 150} if kind == "line" else None, "secondaryRange": None, "gapWidth": 100,
        "box": {"left": 100, "top": 200, "right": 1100, "bottom": 800},
        "plot": None if is_round else {"left": 0, "top": 0.1, "width": 1, "height": 0.8},
        "legend": None if is_round else {"left": 0, "top": 0, "width": 0.3, "height": 0.1},
        "colors": {"series": series_colors, "points": points, "grid": "rgb(213, 221, 232)", "axis": "rgb(12, 26, 48)", "background": "rgb(255, 255, 255)"},
        "text": {"base": TEXT, "category": TEXT, "legend": TEXT, "axisTitle": TEXT},
        "pointLabels": [] if is_round else [{"series": 0, "point": point, "position": "", "text": STRONG} for point in range(len(labels))],
    }
    return layout | overrides


def write_layers(review_path: Path, charts: list[dict]) -> None:
    layers_path = review_path / "pptx-layers"
    layers_path.mkdir(parents=True)
    slides = [{"width": 1600, "height": 900, "visibleText": "", "pictureTexts": [], "blocks": [], "shapes": [], "boxesKeptAsPicture": 0, "charts": [chart]} for chart in charts]
    (layers_path / "layout.json").write_text(json.dumps({"language": "ko", "slides": slides}), encoding="utf-8")
    for number in range(1, len(charts) + 1):
        write_png(layers_path / f"background.{number:03}.png", 32, 18, [[(255, 255, 255, 255)] * 32 for _ in range(18)])


def chart_frame(slide):
    return next(shape for shape in slide.shapes if shape.has_chart)


def composed_chart_kinds() -> set[str]:
    return {
        kind
        for shows in SHOWS
        for label_count in range(CHART_LABELS.least, CHART_LABELS.most + 1)
        for series_count in range(CHART_SERIES.least, CHART_SERIES.most + 1)
        for kind in chart_kinds(Chart(shows, ("",) * label_count, (Series("", ()),) * series_count))
    }


class NativeChartPackageTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def write(self, charts: list[dict]):
        write_layers(self.directory / "review", charts)
        written = write_editable_pptx(read_text_layers(self.directory / "review", len(charts)), [""] * len(charts), self.directory / "deck.pptx", deck_theme(as_deck_look(plain_look()), "Deck"))
        return written, Presentation(str(self.directory / "deck.pptx"))

    def test_every_chart_kind_a_deck_can_compose_has_a_native_chart_type(self):
        self.assertEqual(composed_chart_kinds(), {*BAR_DIRECTIONS, LINE, DONUT})
        self.assertEqual(composed_chart_kinds(), set(EXPECTED_TYPES))

    def test_each_kit_chart_becomes_a_native_chart_with_its_categories_and_series(self):
        one = [{"name": "", "values": [96, 104.5, 128]}]
        two = [{"name": "프리미엄", "values": [38, 47, 61]}, {"name": "일반", "values": [52, 50, 49]}]
        charts = [chart_layout(kind, one if kind in ("donut", "column", "bar") else two) for kind in EXPECTED_TYPES]
        written, presentation = self.write(charts)
        self.assertEqual(written.chart_count, len(EXPECTED_TYPES))
        for slide, layout in zip(presentation.slides, charts):
            chart = chart_frame(slide).chart
            with self.subTest(layout["type"]):
                self.assertEqual(chart.chart_type, EXPECTED_TYPES[layout["type"]])
                self.assertEqual(list(chart.plots[0].categories), layout["labels"])
                self.assertEqual([list(series.values) for series in chart.plots[0].series], [[float(value) for value in series["values"]] for series in layout["series"]])

    def test_the_chart_sits_in_the_box_the_layout_measured(self):
        _, presentation = self.write([chart_layout("column", [{"name": "", "values": [1, 2, 3]}])])
        frame = chart_frame(presentation.slides[0])
        emu_per_pixel = 12192000 / 1600
        self.assertEqual((frame.left, frame.top, frame.width, frame.height), tuple(round(value * emu_per_pixel) for value in (100, 200, 1000, 600)))

    def test_the_embedded_workbook_holds_the_same_data(self):
        _, presentation = self.write([chart_layout("stacked100", [{"name": "프리미엄", "values": [38, 47, 61]}, {"name": "일반", "values": [52, 50, 49.5]}])])
        workbook = openpyxl.load_workbook(io.BytesIO(chart_frame(presentation.slides[0]).chart.part.chart_workbook.xlsx_part.blob))
        rows = [list(row) for row in workbook.active.iter_rows(values_only=True)]
        self.assertEqual(rows, [[None, "프리미엄", "일반"], ["1분기", 38, 52], ["2분기", 47, 50], ["3분기", 61, 49.5]])

    def test_series_and_highlight_colors_and_the_kits_labels_are_kept(self):
        highlighted = chart_layout("column", [{"name": "", "values": [96, 104, 128]}], colors={"series": [ACCENT], "points": [[MUTED, MUTED, ACCENT]], "grid": "rgb(213, 221, 232)", "axis": "rgb(12, 26, 48)", "background": "rgb(255, 255, 255)"})
        _, presentation = self.write([highlighted])
        chart = chart_frame(presentation.slides[0]).chart
        series = chart.plots[0].series[0]._element
        self.assertEqual(series.find(f"{qn('c:spPr')}/{qn('a:solidFill')}/{qn('a:srgbClr')}").get("val"), "1A56DB")
        recolored = {int(point.find(qn("c:idx")).get("val")): point.find(f".//{qn('a:srgbClr')}").get("val") for point in series.findall(qn("c:dPt"))}
        self.assertEqual(recolored, {0: "C8D2E0", 1: "C8D2E0"})
        labels = series.findall(f"{qn('c:dLbls')}/{qn('c:dLbl')}")
        self.assertEqual([label.find(qn("c:numFmt")).get("formatCode") for label in labels], ['#,##0"억"'] * 3)
        self.assertEqual({label.find(qn("c:dLblPos")).get("val") for label in labels}, {"outEnd"})
        self.assertFalse(chart.value_axis.visible)

    def test_a_donut_is_only_its_ring_so_the_kit_legend_and_center_stay_text(self):
        _, presentation = self.write([chart_layout("donut", [{"name": "", "values": [42, 30, 28]}])])
        chart = chart_frame(presentation.slides[0]).chart
        self.assertEqual(chart._chartSpace.find(f".//{qn('c:holeSize')}").get("val"), "60")
        colors = [point.find(f".//{qn('a:solidFill')}/{qn('a:srgbClr')}").get("val") for point in chart.plots[0].series[0]._element.findall(qn("c:dPt"))]
        self.assertEqual(colors, ["1A56DB", "8DB0EE", "C8D2E0"])
        self.assertFalse(chart.has_legend)
        self.assertIsNone(chart._chartSpace.find(f".//{qn('c:dLbls')}"))
        self.assertFalse(any(shape.has_text_frame for shape in presentation.slides[0].shapes))

    def test_the_preview_draws_the_charts_own_colors_and_only_its_labels(self):
        highlighted = chart_layout("column", [{"name": "", "values": [96, 104, 128]}], colors={"series": [ACCENT], "points": [[MUTED, MUTED, ACCENT]], "grid": "rgb(213, 221, 232)", "axis": "rgb(12, 26, 48)", "background": "rgb(255, 255, 255)"})
        highlighted["pointLabels"] = [{"series": 0, "point": 2, "position": "", "text": STRONG}]
        _, presentation = self.write([highlighted])
        slide = presentation.slides[0]
        chart = chart_frame(slide).chart
        svg = chart_svg(chart_model(chart, chart_details(chart)), 600, 400, chart_look(chart, slide_context(presentation, slide)), "Paperlogy")
        self.assertEqual((svg.count('fill="#1A56DB"'), svg.count('fill="#C8D2E0"')), (1, 2))
        self.assertIn(">128억<", svg)
        self.assertNotIn(">96억<", svg)
        self.assertEqual(svg.count("<line"), 1, "the category axis is drawn and the hidden value axis leaves no gridlines")

    def test_the_chart_fonts_are_embedded(self):
        written, _ = self.write([chart_layout("bar", [{"name": "", "values": [1, 2, 3]}])])
        self.assertEqual(written.embedded_typefaces, ("Paperlogy 6 SemiBold", "Paperlogy 7 Bold"))


def chart_page(title: str, shows: str, unit: str, labels: list[str], series: list[dict]) -> dict:
    return {"title": title, "chart": {"shows": shows, "unit": unit, "labels": labels, "series": series, "reading": "모양이 뜻하는 바입니다."}}


def series(values: list[float], name: str = "") -> dict:
    return {"name": name, "values": values}


QUARTERS = ["Q1", "Q2", "Q3"]
MONTHS = [f"{month}월" for month in range(1, 10)]
PERCENT_PAGES = (
    COVER,
    chart_page("프리미엄 비중이 분기마다 늘었습니다", "share", "%", ["1분기", "2분기", "3분기"], [series([38, 45, 52], "프리미엄"), series([52, 48, 44], "일반"), series([10, 7, 4], "기타")]),
)
PROPOSAL_PAGES = (
    COVER,
    chart_page("직원이 가장 많이 쓰는 시간은 재고 확인입니다", "ranking", "시간", ["재고 확인", "발주 작성", "매출 정산", "직원 일정", "세금 서류"], [series([9.5, 6.2, 4.8, 3.1, 2.4])]),
    chart_page("도입 매장의 지표가 비교 매장보다 앞섭니다", "change", "점", MONTHS, [series([80, 86, 93, 101, 102, 104, 107, 109, 112], "도입 매장"), series([79, 81, 82, 84, 85, 85, 86, 87, 88], "비교 매장")]),
    chart_page("도입 의향은 절반을 넘었습니다", "share", "%", ["있음", "검토 중", "없음"], [series([52, 30, 18])]),
)
UNIT_PAGES = (
    COVER,
    chart_page("Paying cafes grew every quarter", "change", "cafés", QUARTERS, [series([3100, 3500, 4200])]),
    chart_page("Churn fell every quarter", "change", "%", QUARTERS, [series([4.1, 3.6, 3.1])]),
    chart_page("Revenue rose every quarter", "change", "$M", QUARTERS, [series([11.6, 12.9, 14.2])]),
)


def built_deck(directory: Path, pages: tuple[dict, ...]) -> tuple[Path, dict]:
    deck_path = write_deck(directory, pages)
    return deck_path, build_deck(deck_path)


def read_charts(deck_path: Path, built: dict) -> list[dict]:
    read = run_office(["read", built["details"]["outputs"]["pptx"]], deck_path)
    return [shape["chart"] for slide in read["details"]["slides"] for shape in slide["shapes"] if shape["kind"] == "chart"]


def label_formats(slide) -> set[str]:
    return {label.find(qn("c:numFmt")).get("formatCode") for label in chart_frame(slide).chart.plots[0].series[0]._element.iter(qn("c:dLbl"))}


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class BuiltPercentChartTest(unittest.TestCase):
    def test_a_percent_chart_builds_clean_into_a_native_chart(self):
        with tempfile.TemporaryDirectory() as directory:
            deck_path, built = built_deck(Path(directory), PERCENT_PAGES)
            charts = read_charts(deck_path, built)
            checked = run_office(["check", built["details"]["outputs"]["pptx"]], deck_path)
        self.assertTrue(built["details"]["acceptance"]["acceptable"], built["summary"])
        self.assertEqual([chart["type"] for chart in charts], ["column_stacked_100"])
        self.assertEqual([issue["message"] for issue in checked["issues"]], [])
        self.assertTrue(checked["details"]["seen"])


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class BuiltProposalChartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            deck_path, cls.built = built_deck(Path(directory), PROPOSAL_PAGES)
            cls.charts = read_charts(deck_path, cls.built)
            cls.checked = run_office(["check", cls.built["details"]["outputs"]["pptx"]], deck_path)
            cls.layout = drawn_layout(deck_path)
            layers_path = deck_path / "build" / "review" / "pptx-layers"
            cls.backgrounds = {number: read_png(layers_path / f"background.{number:03}.png") for number, slide in enumerate(cls.layout["slides"], start=1) if slide.get("charts")}
            cls.preview = (deck_path / cls.checked["details"]["preview"]).read_text(encoding="utf-8")

    def test_a_built_deck_carries_native_charts_read_back_and_previewed(self):
        self.assertEqual(self.built["details"]["pptx"]["charts"], 3)
        self.assertEqual([chart["type"] for chart in self.charts], ["bar_clustered", "line_markers", "doughnut"])
        self.assertEqual(self.charts[0]["categories"], ["재고 확인", "발주 작성", "매출 정산", "직원 일정", "세금 서류"])
        self.assertEqual(self.charts[1]["series"][1]["name"], "비교 매장")
        self.assertNotIn("PPTX_NOT_RENDERED", {issue["code"] for issue in self.checked["issues"]})
        self.assertIn("svg", self.preview)

    def test_the_background_picture_no_longer_draws_the_native_charts(self):
        self.assertEqual(len(self.backgrounds), 3)
        for number, background in self.backgrounds.items():
            slide = self.layout["slides"][number - 1]
            box = slide["charts"][0]["box"]
            scale = background["width"] / slide["width"]
            columns = range(round(box["left"] * scale), round(box["right"] * scale), 7)
            rows = range(round(box["top"] * scale), round(box["bottom"] * scale), 7)
            colors = {background["rows"][row][column][:3] for row in rows for column in columns}
            self.assertEqual(len(colors), 1, f"slide {number} still draws its chart in the background")


@unittest.skipUnless(can_render(), "needs bun, or node 18 or newer")
class BuiltChartUnitTest(unittest.TestCase):
    def test_a_word_unit_stands_apart_a_symbol_follows_and_a_currency_symbol_leads(self):
        with tempfile.TemporaryDirectory() as directory:
            _, built = built_deck(Path(directory), UNIT_PAGES)
            presentation = Presentation(built["details"]["outputs"]["pptx"])
        formats = [label_formats(slide) for slide in list(presentation.slides)[1:]]
        self.assertEqual(formats, [{'#,##0" cafés"'}, {'#,##0.0"%"'}, {'"$"#,##0.0"M"'}])


if __name__ == "__main__":
    unittest.main()
