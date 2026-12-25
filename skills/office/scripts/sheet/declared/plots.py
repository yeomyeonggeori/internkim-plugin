from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from math import ceil

from sheet.declared.source_tables import invalid
from sheet.declared.units import Unit
from sheet.declared.vocabulary import PARTIAL_MARK
from sheet.operations.charts import DEFAULT_HEIGHT, SERIES_PALETTE


BAR_KINDS = ("column", "stacked", "bar")
MOST_SERIES = len(SERIES_PALETTE)
MOST_BARS_SIDE_BY_SIDE = 40
BAR_CENTIMETRES = 0.5
BAR_CHART_FRAME_CENTIMETRES = 3
TALLEST_CHART_CENTIMETRES = 18
NARROWEST_CHART_CENTIMETRES = 14
ROW_CENTIMETRES = 15 / 72 * 2.54
MISSING_POINT = "=NA()"
HIGHEST_COUNTED_BY_ONES = 4


@dataclass(frozen=True)
class Point:
    cell: str | None = None
    value: Decimal | None = None
    number_format: str | None = None
    is_partial: bool = False


@dataclass(frozen=True)
class Series:
    name: object
    header: str
    points: list[Point]
    unit: Unit | None = None


@dataclass(frozen=True)
class Plot:
    categories: list[str]
    series: list[Series]
    categories_are_periods: bool
    series_are_periods: bool = False
    adds_up: bool = True
    default_names: tuple[str, ...] = ()

    def swapped(self) -> Plot:
        series = [Series(category, category, [entry.points[index] for entry in self.series], self.series[0].unit) for index, category in enumerate(self.categories)]
        return Plot([entry.header for entry in self.series], series, self.series_are_periods, self.categories_are_periods, self.adds_up)


@dataclass
class PlacedChart:
    sheet: str
    anchor_row: int
    slot: int
    slots: int
    view_columns: int
    kind: str
    title: str
    plot: Plot
    height: float
    last_column: int = 1

    @property
    def last_row(self) -> int:
        return self.anchor_row + rows_spanned(self.height) - 1

    @property
    def counts_by_ones(self) -> bool:
        values = [[point.value or 0 for point in series.points] for series in self.plot.series]
        heights = [sum(bar) for bar in zip(*values)] if self.kind == "stacked" else [value for series in values for value in series]
        return self.kind != "pie" and max(map(abs, heights)) <= HIGHEST_COUNTED_BY_ONES and all(value % 1 == 0 for value in heights)


def rows_spanned(centimetres: float) -> int:
    return ceil(centimetres / ROW_CENTIMETRES)


def drawn_plot(plot: Plot, kind: str) -> Plot:
    if kind == "pie" or not plot.series:
        return plot
    runs_over_time = kind == "line" and plot.series_are_periods and not plot.categories_are_periods
    is_crowded = len(plot.series) > MOST_SERIES
    has_fewer_series = len(plot.categories) < len(plot.series) or plot.series_are_periods and len(plot.categories) == len(plot.series)
    return plot.swapped() if runs_over_time or is_crowded and has_fewer_series else plot


def drawn_kind(plot: Plot, kind: str) -> str:
    values = [point.value for series in plot.series for point in series.points if point.value is not None]
    is_crowded = len(plot.series) > 1 and len(plot.series) * len(plot.categories) > MOST_BARS_SIDE_BY_SIDE
    return "stacked" if kind == "column" and is_crowded and plot.adds_up and all(value >= 0 for value in values) else kind


def chosen_series(plot: Plot, names: list[str] | tuple[str, ...], location: str) -> Plot:
    if not names:
        return plot
    known = {str(series.name): series for series in plot.series}
    unknown = [name for name in names if name not in known]
    if unknown:
        raise invalid(f"{location}.series: no series {unknown[0]!r}; the view draws {', '.join(known)}", f"{location}.series")
    return Plot(plot.categories, [known[name] for name in names], plot.categories_are_periods, plot.series_are_periods, plot.adds_up)


def chart_height(plot: Plot, kind: str) -> float:
    if kind != "bar":
        return DEFAULT_HEIGHT
    bars = len(plot.categories) * len(plot.series)
    return min(max(DEFAULT_HEIGHT, BAR_CHART_FRAME_CENTIMETRES + BAR_CENTIMETRES * bars), TALLEST_CHART_CENTIMETRES)


def placed_chart(entry: dict, plot: Plot, sheet: str, anchor_row: int, slot: int, slots: int, view_columns: int, location: str) -> PlacedChart:
    chosen = drawn_plot(chosen_series(plot, entry.get("series") or plot.default_names, location), entry["type"])
    if not chosen.series or not chosen.categories:
        raise invalid(f"{location}.view: {entry['view']!r} has no numbers to draw", f"{location}.view")
    kind = drawn_kind(chosen, entry["type"])
    return PlacedChart(sheet, anchor_row, slot, slots, view_columns, kind, entry.get("title") or entry["view"], chosen, chart_height(chosen, kind))


def category_formula(plot: Plot, index: int) -> str:
    is_partial = any(series.points[index].is_partial for series in plot.series)
    return f'={plot.categories[index]}&"{PARTIAL_MARK}"' if is_partial else f"={plot.categories[index]}"


def point_formula(point: Point) -> str:
    return f"=IF(ISNUMBER({point.cell}),{point.cell},NA())" if point.cell else MISSING_POINT
