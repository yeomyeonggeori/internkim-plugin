from __future__ import annotations

from dataclasses import dataclass

from lxml import etree
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.layout import Layout, ManualLayout
from openpyxl.chart.marker import DataPoint, Marker
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.text import RichText
from openpyxl.drawing.colors import ColorChoice, SchemeColor
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.text import CharacterProperties, Font, Paragraph, ParagraphProperties

from charts.kinds import ROUND_CHART_KINDS, plot_kind
from core.units import EMU_PER_POINT
from sheet.declared.styles import HEADER_POINTS, HEADING_POINTS, SLOT_OF
from sheet.workbook.theme_colors import DRAWN_SLOTS


CHART_NAMESPACE = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
CHART_PARTS = "xl/charts/chart"
WHOLE = 100000
TITLE_TOP = 0.0
LEGEND_TOP_UNDER_TITLE = 0.11
LEADING_LINE_POINTS = 2.25
OTHER_LINE_POINTS = 1.5
RULE_POINTS = 0.75
GRID_POINTS = 0.5
MARKER_SIZE = 5
WIDEST_BAR_CENTIMETRES = 1.8
NARROWEST_GAP = 60
WIDEST_GAP = 500
SHARE_FORMAT = "0.0%"


@dataclass(frozen=True)
class SeriesColor:
    name: str
    kept: int = WHOLE
    lightened: int = 0

    @property
    def choice(self) -> ColorChoice:
        slot = SLOT_OF[self.name]
        shade = {"lumMod": self.kept, "lumOff": self.lightened or None} if self.kept < WHOLE else {}
        return ColorChoice(schemeClr=SchemeColor(val=DRAWN_SLOTS.get(slot, slot), **shade))


SERIES_COLORS = (
    SeriesColor("accent"), SeriesColor("support"), SeriesColor("accent-soft"), SeriesColor("ink"),
    SeriesColor("accent", 60000), SeriesColor("support", 60000, 40000), SeriesColor("muted"), SeriesColor("support", 50000),
)


def drawn(name: str) -> ColorChoice:
    return SeriesColor(name).choice


def line(color: ColorChoice, points: float) -> LineProperties:
    return LineProperties(solidFill=color, w=round(points * EMU_PER_POINT))


def no_line() -> LineProperties:
    return LineProperties(noFill=True)


def filled(color: ColorChoice) -> GraphicalProperties:
    return GraphicalProperties(solidFill=color, ln=no_line())


def lettering(name: str, points: float, bold: bool = False) -> CharacterProperties:
    return CharacterProperties(sz=round(points * 100), b=bold, solidFill=drawn(name))


def title_lettering() -> CharacterProperties:
    properties = lettering("ink", HEADING_POINTS, bold=True)
    properties.latin, properties.ea = Font(typeface="+mj-lt"), Font(typeface="+mj-ea")
    return properties


def text_look(name: str, points: float, bold: bool = False) -> RichText:
    return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=lettering(name, points, bold)), endParaRPr=CharacterProperties())])


def at_left(top: float) -> Layout:
    return Layout(manualLayout=ManualLayout(xMode="edge", yMode="edge", x=0.0, y=top))


def dress_chart(chart, label_format: str | None, point_count: int) -> None:
    shows_values = label_format is not None
    chart.graphical_properties = GraphicalProperties(noFill=True, ln=no_line())
    chart.roundedCorners = False
    dress_title(chart)
    dress_legend(chart)
    color_index = 0
    for plot in chart._charts:
        kind = plot_kind(plot.tagname)
        dress_axes(plot, shows_values)
        for series in plot.series:
            dress_series(kind, series, color_index, point_count)
            color_index += 1
        if kind == "column":
            plot.gapWidth = gap_width(chart.width / point_count, 1 if plot.grouping == "stacked" else len(plot.series))
        if kind in ROUND_CHART_KINDS or shows_values:
            plot.dLbls = point_labels(label_format)


def gap_width(centimetres_per_point: float, bars_per_point: int) -> int:
    return round(min(max(100 * (centimetres_per_point / WIDEST_BAR_CENTIMETRES - bars_per_point), NARROWEST_GAP), WIDEST_GAP))


def point_labels(label_format: str | None) -> DataLabelList:
    is_share = label_format is None
    return DataLabelList(numFmt=SHARE_FORMAT if is_share else label_format, showVal=not is_share, showPercent=is_share, showCatName=is_share, showSerName=False, showLegendKey=False, dLblPos="outEnd", txPr=text_look("ink", HEADER_POINTS))


def dress_title(chart) -> None:
    if chart.title is None:
        return
    chart.title.layout = at_left(TITLE_TOP)
    chart.title.overlay = False
    for paragraph in chart.title.tx.rich.p:
        paragraph.pPr = ParagraphProperties(defRPr=title_lettering())
        for run in paragraph.r:
            run.rPr = title_lettering()


def dress_legend(chart) -> None:
    if chart.legend is None:
        return
    chart.legend.position = "t"
    chart.legend.layout = at_left(LEGEND_TOP_UNDER_TITLE if chart.title is not None else TITLE_TOP)
    chart.legend.overlay = False
    chart.legend.txPr = text_look("muted", HEADER_POINTS)


def dress_axes(plot, shows_values: bool) -> None:
    category_axis, value_axis = getattr(plot, "x_axis", None), getattr(plot, "y_axis", None)
    if category_axis is not None:
        category_axis.graphicalProperties = GraphicalProperties(ln=line(drawn("ink"), RULE_POINTS))
        category_axis.txPr = text_look("muted", HEADER_POINTS)
        category_axis.majorTickMark = category_axis.minorTickMark = "none"
        category_axis.tickLblPos = "low"
    if value_axis is not None:
        value_axis.graphicalProperties = GraphicalProperties(ln=no_line())
        value_axis.txPr = text_look("muted", HEADER_POINTS)
        value_axis.majorTickMark = value_axis.minorTickMark = "none"
        value_axis.delete = shows_values
        if shows_values:
            value_axis.majorGridlines = None
        else:
            value_axis.majorGridlines.spPr = GraphicalProperties(ln=line(drawn("line"), GRID_POINTS))


def dress_series(kind: str, series, index: int, point_count: int) -> None:
    color = SERIES_COLORS[index % len(SERIES_COLORS)].choice
    if kind in ROUND_CHART_KINDS:
        series.dPt = [slice_of(point) for point in range(point_count)]
    elif kind == "line":
        series.graphicalProperties = GraphicalProperties(ln=line(color, OTHER_LINE_POINTS if index else LEADING_LINE_POINTS))
        series.marker = Marker(symbol="circle", size=MARKER_SIZE, spPr=filled(color))
        series.smooth = False
    else:
        series.graphicalProperties = filled(color)


def slice_of(index: int) -> DataPoint:
    return DataPoint(idx=index, spPr=GraphicalProperties(solidFill=SERIES_COLORS[index % len(SERIES_COLORS)].choice, ln=line(drawn("paper"), RULE_POINTS)))


def leave_charts_untitled(package) -> None:
    for part in [name for name in package.entries if name.startswith(CHART_PARTS)]:
        space = package.xml(part)
        chart = space.find(f"{CHART_NAMESPACE}chart")
        if chart.find(f"{CHART_NAMESPACE}title") is None and chart.find(f"{CHART_NAMESPACE}autoTitleDeleted") is None:
            chart.insert(0, etree.Element(f"{CHART_NAMESPACE}autoTitleDeleted", val="1"))
            package.set_xml(part, space)
