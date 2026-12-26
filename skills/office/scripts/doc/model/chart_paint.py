from __future__ import annotations

from pptx.chart.chart import Chart
from pptx.dml.fill import FillFormat
from pptx.enum.chart import XL_TICK_MARK
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.oxml import parse_xml
from pptx.util import Pt

from charts.combo import CHART_NAMESPACE
from charts.kinds import ROUND_CHART_KINDS
from look.charts import CHART_TEXT_POINTS, CHART_TITLE_POINTS, GRIDLINE_NAME, TEXT_NAME, TITLE_NAME, SeriesTone, name_on_series, series_tone
from look.derive import THEME_COLORS


DRAWING_NAMESPACE = "http://schemas.openxmlformats.org/drawingml/2006/main"
LINE_POINTS, HAIRLINE_POINTS = 1.75, 0.5
TITLE_LAYOUT = (
    f'<c:layout xmlns:c="{CHART_NAMESPACE}"><c:manualLayout><c:xMode val="edge"/><c:yMode val="edge"/><c:x val="0"/><c:y val="0.01"/></c:manualLayout></c:layout>'
)
FRAMELESS = f'<c:spPr xmlns:c="{CHART_NAMESPACE}" xmlns:a="{DRAWING_NAMESPACE}"><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>'
PPTX_THEME_COLORS = {
    "lt1": MSO_THEME_COLOR.BACKGROUND_1, "dk1": MSO_THEME_COLOR.TEXT_1, "lt2": MSO_THEME_COLOR.BACKGROUND_2, "dk2": MSO_THEME_COLOR.TEXT_2,
    "accent1": MSO_THEME_COLOR.ACCENT_1, "accent2": MSO_THEME_COLOR.ACCENT_2, "accent3": MSO_THEME_COLOR.ACCENT_3,
    "accent4": MSO_THEME_COLOR.ACCENT_4, "accent5": MSO_THEME_COLOR.ACCENT_5, "accent6": MSO_THEME_COLOR.ACCENT_6,
}
NAMED_THEME_COLORS = {name: PPTX_THEME_COLORS[slot] for slot, name in reversed(THEME_COLORS.items()) if slot in PPTX_THEME_COLORS}


def is_painted(root) -> bool:
    return any(True for series in root.iter(f"{{{CHART_NAMESPACE}}}ser") for _ in series.iter(f"{{{DRAWING_NAMESPACE}}}schemeClr"))


def text_scale_of(root) -> float:
    size = root.find(f"{{{CHART_NAMESPACE}}}txPr//{{{DRAWING_NAMESPACE}}}defRPr[@sz]")
    return int(size.get("sz")) / 100 / CHART_TEXT_POINTS if is_painted(root) and size is not None else 1.0


def paint_chart(chart: Chart, kind: str, palette: dict[str, str], text_scale: float) -> None:
    root = chart._chartSpace
    paint_text(chart.font, CHART_TEXT_POINTS * text_scale, TEXT_NAME)
    if chart.has_title:
        paint_title(chart, text_scale)
    for index, series in enumerate(series for plot in chart.plots for series in plot.series):
        paint_series(series, index, kind)
    if kind in ROUND_CHART_KINDS:
        paint_slice_labels(chart.plots[0].series[0], palette, text_scale)
    else:
        paint_axes(chart)
    text = root.find(f"{{{CHART_NAMESPACE}}}txPr")
    text.addprevious(parse_xml(FRAMELESS))


def paint_slice_labels(series, palette: dict[str, str], text_scale: float) -> None:
    labels = series.data_labels
    labels.show_percentage, labels.show_value = True, False
    paint_text(labels.font, CHART_TEXT_POINTS * text_scale, name_on_series(palette, 0), is_bold=True)
    for point in range(len(series.values)):
        label = series.points[point].data_label
        paint_text(label.font, CHART_TEXT_POINTS * text_scale, name_on_series(palette, point), is_bold=True)
        for flag, shown in (("showVal", "0"), ("showPercent", "1")):
            label._dLbl.find(f"{{{CHART_NAMESPACE}}}{flag}").set("val", shown)


def paint_text(font, points: float, color: str, is_bold: bool = False) -> None:
    font.size, font.bold = Pt(points), is_bold
    font.color.theme_color = NAMED_THEME_COLORS[color]


def paint_title(chart: Chart, text_scale: float) -> None:
    title = chart.chart_title
    for paragraph in title.text_frame.paragraphs:
        for run in paragraph.runs:
            paint_text(run.font, CHART_TITLE_POINTS * text_scale, TITLE_NAME, is_bold=True)
    element = title._element
    for layout in element.findall(f"{{{CHART_NAMESPACE}}}layout"):
        element.remove(layout)
    element.find(f"{{{CHART_NAMESPACE}}}tx").addnext(parse_xml(TITLE_LAYOUT))


def paint_series(series, index: int, kind: str) -> None:
    if kind in ROUND_CHART_KINDS:
        for point in range(len(series.values)):
            paint_fill(series.points[point].format.fill, series_tone(point))
        return
    tone = series_tone(index)
    if not hasattr(series, "smooth"):
        paint_fill(series.format.fill, tone)
        return
    series.smooth = False
    paint_line(series.format.line, tone, LINE_POINTS)
    paint_fill(series.marker.format.fill, tone)
    paint_line(series.marker.format.line, tone, HAIRLINE_POINTS)


def paint_axes(chart: Chart) -> None:
    category, value = chart.category_axis, chart.value_axis
    paint_line(category.format.line, SeriesTone(TITLE_NAME), HAIRLINE_POINTS)
    category.major_tick_mark = value.major_tick_mark = XL_TICK_MARK.NONE
    value.format.line.fill.background()
    if value.has_major_gridlines:
        paint_line(value.major_gridlines.format.line, SeriesTone(GRIDLINE_NAME), HAIRLINE_POINTS)


def paint_fill(fill: FillFormat, tone: SeriesTone) -> None:
    fill.solid()
    fill.fore_color.theme_color = NAMED_THEME_COLORS[tone.name]
    fill.fore_color.brightness = tone.tint


def paint_line(line, tone: SeriesTone, points: float) -> None:
    line.width = Pt(points)
    paint_fill(line.fill, tone)
