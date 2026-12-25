from __future__ import annotations

from math import floor

from openpyxl.utils import get_column_letter

from core.units import PIXELS_PER_CENTIMETRE
from sheet.column_fit import MINIMUM_WIDTH
from sheet.declared.plots import NARROWEST_CHART_CENTIMETRES, PlacedChart, Plot, Series, category_formula, point_formula
from sheet.declared.units import number_format
from sheet.declared.vocabulary import CHART_OPERATIONS
from sheet.preview.pages import column_pixels


COLUMNS_BEFORE_BLOCKS = 20
WIDEST_CHART_CENTIMETRES = 24
CENTIMETRES_BETWEEN_CHARTS = 0.4
FEWEST_WHOLE_AXIS_UNITS = 10


def written_chart(sheet, chart: PlacedChart, first_column: int) -> tuple[str, dict]:
    block = written_block(sheet, chart.plot, chart.anchor_row, first_column)
    anchor_column, width = chart_span(sheet, chart)
    chart.last_column = covered_column(sheet, anchor_column, width)
    operation = {"op": "add_chart", "sheet": chart.sheet, "range": block, "anchor": f"{get_column_letter(anchor_column)}{chart.anchor_row}", "title": chart.title, "width": width, "height": chart.height, **CHART_OPERATIONS[chart.kind]}
    return block, operation | ({"legend": "none"} if len(chart.plot.series) == 1 and chart.kind != "pie" else {})


def chart_span(sheet, chart: PlacedChart) -> tuple[int, float]:
    edges = [0.0]
    for column in range(1, chart.view_columns + 1):
        edges.append(edges[-1] + column_centimetres(sheet, column))
    if chart.slots == 1:
        return 1, rounded_down(min(max(edges[-1], NARROWEST_CHART_CENTIMETRES), WIDEST_CHART_CENTIMETRES))
    starts = [next(index for index, edge in enumerate(edges) if edge >= slot * edges[-1] / chart.slots) for slot in range(chart.slots)]
    ends = [edges[start] - CENTIMETRES_BETWEEN_CHARTS for start in starts[1:]] + [edges[-1]]
    return starts[chart.slot] + 1, rounded_down(min(ends[chart.slot] - edges[starts[chart.slot]], WIDEST_CHART_CENTIMETRES))


def rounded_down(centimetres: float) -> float:
    return floor(centimetres * 10) / 10


def covered_column(sheet, first_column: int, centimetres: float) -> int:
    column, covered = first_column, column_centimetres(sheet, first_column)
    while covered < centimetres:
        column += 1
        covered += column_centimetres(sheet, column)
    return column


def block_width(plot: Plot) -> int:
    return len(plot.series) + 1


def written_block(sheet, plot: Plot, first_row: int, first_column: int) -> str:
    for index in range(len(plot.categories)):
        sheet.cell(first_row + index + 1, first_column, category_formula(plot, index))
    for column, series in enumerate(plot.series, start=first_column + 1):
        sheet.cell(first_row, column, f"={series.header}")
        for offset, point in enumerate(series.points, start=1):
            sheet.cell(first_row + offset, column, point_formula(point)).number_format = axis_format(series)
    for column in range(first_column, first_column + block_width(plot)):
        sheet.column_dimensions[get_column_letter(column)].hidden = True
    return f"{get_column_letter(first_column)}{first_row}:{get_column_letter(first_column + block_width(plot) - 1)}{first_row + len(plot.categories)}"


def axis_format(series: Series) -> str:
    largest = max((abs(point.value) for point in series.points if point.value is not None), default=0)
    own_format = next((point.number_format for point in series.points if point.number_format), "General")
    if series.unit is None or series.unit.type != "percent" and largest < FEWEST_WHOLE_AXIS_UNITS:
        return own_format
    return number_format(series.unit, 0)


def column_centimetres(sheet, column: int) -> float:
    letter = get_column_letter(column)
    if letter not in sheet.column_dimensions:
        sheet.column_dimensions[letter].width = MINIMUM_WIDTH
    return column_pixels(sheet.column_dimensions[letter].width) / PIXELS_PER_CENTIMETRE
