from __future__ import annotations

from lxml import etree
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.layout import Layout, ManualLayout
from openpyxl.chart.legend import LegendEntry
from openpyxl.chart.marker import DataPoint, Marker
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.text import RichText
from openpyxl.drawing.colors import ColorChoice, SchemeColor
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.text import CharacterProperties, Font, Paragraph, ParagraphProperties

from charts.kinds import ROUND_CHART_KINDS, plot_kind
from core.units import EMU_PER_POINT
from look.charts import series_tone
from look.theme_part import slot_of
from sheet.declared.plots import Plot, Series
from sheet.declared.styles import HEADER_POINTS, HEADING_POINTS
from sheet.declared.vocabulary import NOTICE, PROBLEM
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
LIMIT_LINE_POINTS = 1.25
MARKER_SIZE = 5
MARKED_SIZE = 9
MARKED_COLORS = {PROBLEM: "negative", NOTICE: "ink"}
WIDEST_BAR_CENTIMETRES = 1.8
NARROWEST_GAP = 60
WIDEST_GAP = 500
SHARE_FORMAT = "0.0%"


def drawn(name: str, tint: float = 0.0) -> ColorChoice:
    slot = slot_of(name)
    shade = {"lumMod": round(WHOLE * (1 - abs(tint))), "lumOff": round(WHOLE * tint) if tint > 0 else None} if tint else {}
    return ColorChoice(schemeClr=SchemeColor(val=DRAWN_SLOTS.get(slot, slot), **shade))


def drawn_series(index: int) -> ColorChoice:
    tone = series_tone(index)
    return drawn(tone.name, tone.tint)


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


def dress_chart(chart, label_format: str | None, drawn_as: Plot) -> None:
    shows_values, point_count = label_format is not None, len(drawn_as.categories)
    chart.graphical_properties = GraphicalProperties(noFill=True, ln=no_line())
    chart.roundedCorners = False
    dress_title(chart)
    dress_legend(chart, drawn_as)
    color_index = 0
    for plot in chart._charts:
        kind = plot_kind(plot.tagname)
        dress_axes(plot, shows_values)
        for series in plot.series:
            dress_series(kind, series, color_index, point_count, drawn_as.series[color_index])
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


def dress_legend(chart, drawn_as: Plot) -> None:
    if chart.legend is None:
        return
    chart.legend.position = "t"
    chart.legend.layout = at_left(LEGEND_TOP_UNDER_TITLE if chart.title is not None else TITLE_TOP)
    chart.legend.overlay = False
    chart.legend.txPr = text_look("muted", HEADER_POINTS)
    chart.legend.legendEntry = [LegendEntry(idx=index, delete=True) for index, series in enumerate(drawn_as.series) if series.means]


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


def dress_series(kind: str, series, index: int, point_count: int, drawn_as: Series) -> None:
    color = drawn_series(index)
    if kind in ROUND_CHART_KINDS:
        series.dPt = [slice_of(point) for point in range(point_count)]
    elif kind == "line":
        dress_line(series, color, LEADING_LINE_POINTS if index == 0 else OTHER_LINE_POINTS, drawn_as)
    else:
        series.graphicalProperties = filled(color)


def dress_line(series, color: ColorChoice, points: float, drawn_as: Series) -> None:
    series.smooth = False
    if drawn_as.means:
        series.graphicalProperties = GraphicalProperties(ln=no_line())
        series.marker = Marker(symbol="circle", size=MARKED_SIZE, spPr=filled(drawn(MARKED_COLORS[drawn_as.means])))
        return
    series.graphicalProperties = GraphicalProperties(ln=limit_line(color) if drawn_as.is_limit else line(color, points))
    series.marker = Marker(symbol="none") if drawn_as.is_limit else Marker(symbol="circle", size=MARKER_SIZE, spPr=filled(color))


def limit_line(color: ColorChoice) -> LineProperties:
    limit = line(color, LIMIT_LINE_POINTS)
    limit.prstDash = "dash"
    return limit


def slice_of(index: int) -> DataPoint:
    return DataPoint(idx=index, spPr=GraphicalProperties(solidFill=drawn_series(index), ln=line(drawn("paper"), RULE_POINTS)))


def leave_charts_untitled(package) -> None:
    for part in [name for name in package.entries if name.startswith(CHART_PARTS)]:
        space = package.xml(part)
        chart = space.find(f"{CHART_NAMESPACE}chart")
        if chart.find(f"{CHART_NAMESPACE}title") is None and chart.find(f"{CHART_NAMESPACE}autoTitleDeleted") is None:
            chart.insert(0, etree.Element(f"{CHART_NAMESPACE}autoTitleDeleted", val="1"))
            package.set_xml(part, space)
