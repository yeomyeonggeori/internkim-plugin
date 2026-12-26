from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import zipfile
from xml.etree import ElementTree


CHART = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
PRESENTATION = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
RELATIONSHIP = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
EMU_PER_POINT = 12700
LINE_HEIGHT = 1.2
SHARE_LIMITS = (0.0, 1.0)
INK_SHARE = 0.72
NARROW_CHARACTERS = " ,.il"
NARROW_WIDTH, DIGIT_WIDTH, LETTER_WIDTH, WIDE_WIDTH = 0.27, 0.62, 0.55, 0.95


@dataclass(frozen=True)
class Box:
    left: float
    top: float
    right: float
    bottom: float

    def overlaps(self, other: "Box") -> bool:
        return min(self.right, other.right) - max(self.left, other.left) > 0.5 and min(self.bottom, other.bottom) - max(self.top, other.top) > 0.5


@dataclass(frozen=True)
class NativeChart:
    kind: str
    width: float
    height: float
    plot: Box
    limits: tuple[float, float] | None
    marks: tuple[Box, ...]
    labels: tuple[Box, ...]


def native_charts(pptx_path: Path) -> list[NativeChart]:
    with zipfile.ZipFile(pptx_path) as package:
        slides = sorted((name for name in package.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)), key=lambda name: int(re.search(r"\d+", name).group()))
        return [chart for slide in slides for chart in slide_charts(package, slide)]


def slide_charts(package: zipfile.ZipFile, slide_name: str) -> list[NativeChart]:
    relationships = ElementTree.fromstring(package.read(slide_name.replace("slides/", "slides/_rels/") + ".rels"))
    targets = {entry.get("Id"): entry.get("Target").replace("../", "ppt/") for entry in relationships}
    slide = ElementTree.fromstring(package.read(slide_name))
    charts = []
    for frame in slide.iter(f"{PRESENTATION}graphicFrame"):
        reference = frame.find(f".//{CHART}chart")
        if reference is None:
            continue
        extent = frame.find(f"{PRESENTATION}xfrm/{DRAWING}ext")
        size = (int(extent.get("cx")) / EMU_PER_POINT, int(extent.get("cy")) / EMU_PER_POINT)
        charts.append(native_chart(ElementTree.fromstring(package.read(targets[reference.get(f"{RELATIONSHIP}id")])), *size))
    return charts


def native_chart(space: ElementTree.Element, width: float, height: float) -> NativeChart:
    area = space.find(f"{CHART}chart/{CHART}plotArea")
    share = {name: float(area.find(f"{CHART}layout/{CHART}manualLayout/{CHART}{name}").get("val")) for name in "xywh"}
    plot = Box(share["x"] * width, share["y"] * height, (share["x"] + share["w"]) * width, (share["y"] + share["h"]) * height)
    drawn = next(child for child in area if child.tag.endswith("Chart"))
    kind = drawn.tag.removeprefix(CHART)
    is_share = drawn.find(f"{CHART}grouping") is not None and drawn.find(f"{CHART}grouping").get("val") == "percentStacked"
    limits = SHARE_LIMITS if is_share else value_limits(area)
    if limits is None or kind not in ("barChart", "lineChart"):
        return NativeChart(kind, width, height, plot, limits, (), ())
    place = bar_boxes if kind == "barChart" else line_boxes
    return NativeChart(kind, width, height, plot, limits, *place(drawn, plot, limits))


def value_limits(area: ElementTree.Element) -> tuple[float, float] | None:
    scaling = area.find(f"{CHART}valAx/{CHART}scaling")
    ends = [scaling.find(f"{CHART}{name}") if scaling is not None else None for name in ("min", "max")]
    return tuple(float(end.get("val")) for end in ends) if all(end is not None for end in ends) else None


def series_values(series: ElementTree.Element) -> list[float]:
    return [float(point.find(f"{CHART}v").text) for point in series.findall(f"{CHART}val/{CHART}numRef/{CHART}numCache/{CHART}pt")]


def label_points(label: ElementTree.Element) -> int:
    return int(label.find(f"{CHART}txPr//{DRAWING}defRPr").get("sz"))


def shown_labels(series: ElementTree.Element) -> dict[int, tuple[ElementTree.Element, float, float]]:
    values = series_values(series)
    sizes = {label_points(label) for label in (*series.findall(f"{CHART}dLbls"), *series.findall(f"{CHART}dLbls/{CHART}dLbl"))}
    assert len(sizes) <= 1, f"the series says its labels are {sizes} and an app may place them by any of those"
    labels = {int(label.find(f"{CHART}idx").get("val")): label for label in series.findall(f"{CHART}dLbls/{CHART}dLbl")}
    shared = series.find(f"{CHART}dLbls")
    says_every_value = shared is not None and shared.find(f"{CHART}showVal").get("val") == "1"
    assert says_every_value == (len(labels) == len(values)), "a series whose every point is labelled says so itself, since an app may place all labels by the series"
    return {point: (label, *label_size(label, values[point])) for point, label in labels.items()}


def label_size(label: ElementTree.Element, value: float) -> tuple[float, float]:
    points = label_points(label) / 100
    code = label.find(f"{CHART}numFmt").get("formatCode")
    decimals = len(re.search(r"#,##0\.?(0*)", code).group(1))
    text = "".join(re.findall(r'"([^"]*)"', code)) + f"{value:,.{decimals}f}"
    return sum(map(character_width, text)) * points, points * LINE_HEIGHT * INK_SHARE


def character_width(character: str) -> float:
    if ord(character) > 0x1100:
        return WIDE_WIDTH
    if character in NARROW_CHARACTERS:
        return NARROW_WIDTH
    return DIGIT_WIDTH if character.isdigit() else LETTER_WIDTH


def bar_boxes(drawn: ElementTree.Element, plot: Box, limits: tuple[float, float]) -> tuple[tuple[Box, ...], tuple[Box, ...]]:
    is_horizontal = drawn.find(f"{CHART}barDir").get("val") == "bar"
    is_stacked = drawn.find(f"{CHART}grouping").get("val") != "clustered"
    every = drawn.findall(f"{CHART}ser")
    count = len(series_values(every[0]))
    long, across = (plot.right - plot.left, plot.bottom - plot.top) if is_horizontal else (plot.bottom - plot.top, plot.right - plot.left)
    slot, overlap = across / count, float(drawn.find(f"{CHART}overlap").get("val")) / 100
    beside = 1 if is_stacked else len(every) - (len(every) - 1) * overlap
    bar = slot / (beside + float(drawn.find(f"{CHART}gapWidth").get("val")) / 100)

    def along(value: float) -> float:
        share = (value - limits[0]) / (limits[1] - limits[0]) * long
        return plot.left + share if is_horizontal else plot.bottom - share

    def boxed(start: float, value_edge: float, other_edge: float) -> Box:
        near, far = sorted((value_edge, other_edge))
        return Box(near, start, far, start + bar) if is_horizontal else Box(start, near, start + bar, far)

    marks, labels, floors = [], [], [0.0] * count
    for index, series in enumerate(every):
        shown = shown_labels(series)
        for category, value in enumerate(series_values(series)):
            origin = plot.top if is_horizontal else plot.left
            start = origin + slot * category + (slot - bar * beside) / 2 + (0 if is_stacked else index * bar * (1 - overlap))
            share = value / sum(series_values(other)[category] for other in every) if is_stacked else value
            mark = boxed(start, along(floors[category] + share), along(floors[category]))
            floors[category] += share if is_stacked else 0.0
            marks.append(mark)
            if category in shown:
                labels.append(label_beside(mark, shown[category][1:], is_horizontal, is_stacked, value < 0))
    return tuple(marks), tuple(labels)


def label_beside(mark: Box, size: tuple[float, float], is_horizontal: bool, is_stacked: bool, is_negative: bool) -> Box:
    (width, height), across, down = size, (mark.left + mark.right) / 2, (mark.top + mark.bottom) / 2
    if is_stacked:
        return Box(across - width / 2, down - height / 2, across + width / 2, down + height / 2)
    if is_horizontal:
        return Box(mark.left - width, down - height / 2, mark.left, down + height / 2) if is_negative else Box(mark.right, down - height / 2, mark.right + width, down + height / 2)
    top = mark.bottom if is_negative else mark.top - height
    return Box(across - width / 2, top, across + width / 2, top + height)


def line_boxes(drawn: ElementTree.Element, plot: Box, limits: tuple[float, float]) -> tuple[tuple[Box, ...], tuple[Box, ...]]:
    marks, labels = [], []
    for series in drawn.findall(f"{CHART}ser"):
        values, shown = series_values(series), shown_labels(series)
        marker = int(series.find(f"{CHART}marker/{CHART}size").get("val")) / 2
        for index, value in enumerate(values):
            across = plot.left + (plot.right - plot.left) * (index + 0.5) / len(values)
            down = plot.bottom - (value - limits[0]) / (limits[1] - limits[0]) * (plot.bottom - plot.top)
            marks.append(Box(across - marker, down - marker, across + marker, down + marker))
            if index in shown:
                label, width, tall = shown[index]
                is_above = label.find(f"{CHART}dLblPos").get("val") == "t"
                labels.append(Box(across - width / 2, down - marker - tall, across + width / 2, down - marker) if is_above else Box(across + marker, down - tall / 2, across + marker + width, down + tall / 2))
    return tuple(marks), tuple(labels)
