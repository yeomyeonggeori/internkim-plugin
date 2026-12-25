from __future__ import annotations

from dataclasses import dataclass
from math import floor

from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor
from openpyxl.utils import get_column_letter
from openpyxl.utils.units import cm_to_EMU

from core.number_format import displayed
from core.units import CSS_PIXELS_PER_INCH, PIXELS_PER_CENTIMETRE, POINTS_PER_INCH
from sheet.column_fit import column_width
from sheet.declared.plots import PlacedChart, Plot, Series, category_formula, point_formula
from sheet.declared.styles import HEADER_POINTS
from sheet.declared.units import number_format
from sheet.declared.vocabulary import CHART_OPERATIONS
from sheet.preview.pages import column_pixels
from sheet.workbook.display_width import display_width


COLUMNS_BEFORE_BLOCKS = 20
CENTIMETRES_BETWEEN_CHARTS = 0.6
FEWEST_WHOLE_AXIS_UNITS = 10
MOST_LABELLED_BARS = 12
LABEL_CHARACTER_PIXELS = HEADER_POINTS * CSS_PIXELS_PER_INCH / POINTS_PER_INCH * 0.62


@dataclass(frozen=True)
class ChartSpan:
    first_column: int
    last_column: int
    centimetres: float
    gap_centimetres: float


def written_chart(sheet, chart: PlacedChart, first_column: int) -> tuple[str, dict]:
    span = chart_span(sheet, chart)
    block = written_block(sheet, chart, first_column, shows_values(chart, span.centimetres))
    operation = {"op": "add_chart", "sheet": chart.sheet, "range": block, "anchor": f"{get_column_letter(span.first_column)}{chart.spot.row}", "title": chart.title, "width": span.centimetres, "height": chart.height, **CHART_OPERATIONS[chart.kind]}
    return block, operation | ({"legend": "none"} if len(chart.plot.series) == 1 else {})


def shows_values(chart: PlacedChart, centimetres: float) -> bool:
    if chart.kind not in ("column", "bar") or len(chart.plot.series) > 1 or len(chart.plot.categories) > MOST_LABELLED_BARS:
        return False
    if chart.kind == "bar":
        return True
    room = centimetres * PIXELS_PER_CENTIMETRE / len(chart.plot.categories)
    return all(label_width(point) <= room for point in chart.plot.series[0].points)


def label_format(chart: PlacedChart, centimetres: float) -> str | None:
    return own_format(chart.plot.series[0]) if shows_values(chart, centimetres) else None


def label_width(point) -> float:
    if point.value is None or point.number_format is None:
        return 0
    return display_width(displayed(float(point.value), point.number_format.bare.code).text) * LABEL_CHARACTER_PIXELS


def chart_span(sheet, chart: PlacedChart) -> ChartSpan:
    spot = chart.spot
    edges = [0.0]
    for column in range(spot.first_column, spot.last_column + 1):
        edges.append(edges[-1] + column_centimetres(sheet, column))
    starts = [next(index for index, edge in enumerate(edges) if edge >= slot * edges[-1] / spot.slots) for slot in range(spot.slots)]
    start, end = [*starts, len(edges) - 1][spot.slot:spot.slot + 2]
    gap = CENTIMETRES_BETWEEN_CHARTS if spot.slot + 1 < spot.slots else 0.0
    return ChartSpan(spot.first_column + start, spot.first_column + end - 1, rounded_down(edges[end] - edges[start] - gap), gap)


def rounded_down(centimetres: float) -> float:
    return floor(centimetres * 10) / 10


def under_its_columns(sheet, chart: PlacedChart) -> TwoCellAnchor:
    span = chart_span(sheet, chart)
    first = AnchorMarker(col=span.first_column - 1, row=chart.spot.row - 1)
    last = AnchorMarker(col=span.last_column - 1, colOff=cm_to_EMU(column_centimetres(sheet, span.last_column) - span.gap_centimetres), row=chart.last_row - 1)
    return TwoCellAnchor(editAs="oneCell", _from=first, to=last)


def block_width(plot: Plot) -> int:
    return len(plot.series) + 1


def written_block(sheet, chart: PlacedChart, first_column: int, has_labels: bool) -> str:
    plot, first_row = chart.plot, chart.spot.row
    for index in range(len(plot.categories)):
        sheet.cell(first_row + index + 1, first_column, category_formula(plot, index))
    for column, series in enumerate(plot.series, start=first_column + 1):
        sheet.cell(first_row, column, f"={series.header}")
        for offset, point in enumerate(series.points, start=1):
            sheet.cell(first_row + offset, column, point_formula(point)).number_format = own_format(series) if has_labels else axis_format(series)
    for column in range(first_column, first_column + block_width(plot)):
        sheet.column_dimensions[get_column_letter(column)].hidden = True
    return f"{get_column_letter(first_column)}{first_row}:{get_column_letter(first_column + block_width(plot) - 1)}{first_row + len(plot.categories)}"


def own_format(series: Series) -> str:
    return next((point.number_format.bare.code for point in series.points if point.number_format), "General")


def axis_format(series: Series) -> str:
    largest = max((abs(point.value) for point in series.points if point.value is not None), default=0)
    if series.unit is None or series.unit.type != "percent" and largest < FEWEST_WHOLE_AXIS_UNITS:
        return own_format(series)
    return number_format(series.unit, 0).bare.code


def column_centimetres(sheet, column: int) -> float:
    return column_pixels(column_width(sheet, column)) / PIXELS_PER_CENTIMETRE
