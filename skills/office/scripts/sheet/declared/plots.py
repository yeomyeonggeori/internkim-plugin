from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from math import ceil

from openpyxl.formula.translate import Translator
from openpyxl.worksheet.cell_range import CellRange

from core.units import MILLIMETRES_PER_INCH, POINTS_PER_INCH
from look.charts import SERIES_TONES
from sheet.declared.source_tables import invalid
from sheet.declared.styles import ROW_POINTS
from sheet.declared.units import NumberFormat, Unit
from sheet.declared.vocabulary import MEANINGS, PARTIAL_MARK
from sheet.operations.charts import DEFAULT_HEIGHT


BAR_KINDS = ("column", "stacked", "bar")
MOST_SERIES = len(SERIES_TONES)
MOST_BARS_SIDE_BY_SIDE = 40
BAR_CENTIMETRES = 0.5
BAR_CHART_FRAME_CENTIMETRES = 3
TALLEST_CHART_CENTIMETRES = 18
NARROWEST_CHART_CENTIMETRES = 14
ROW_CENTIMETRES = ROW_POINTS / POINTS_PER_INCH * MILLIMETRES_PER_INCH / 10
MISSING_POINT = "=NA()"
FEWEST_POINTS_OF_A_LIMIT = 4
HIGHEST_COUNTED_BY_ONES = 4


@dataclass(frozen=True)
class Mark:
    text: str
    range: str
    formula: str
    marked: list[str]
    means: str
    cell_count: int
    judged: str = ""

    def condition_at(self, cell: str | None) -> str:
        if cell is None or "!" in cell:
            return ""
        found = next((cells for cells in (self.range, self.judged) if cells and CellRange(cell).issubset(CellRange(cells))), None)
        return Translator(self.formula, origin=found.partition(":")[0]).translate_formula(cell).removeprefix("=") if found else ""


@dataclass(frozen=True)
class Point:
    cell: str | None = None
    value: Decimal | None = None
    number_format: NumberFormat | None = None
    is_partial: bool = False
    condition: str = ""


@dataclass(frozen=True)
class Series:
    name: object
    header: str
    points: list[Point]
    unit: Unit | None = None
    measure: str = ""
    carries: frozenset[str] = frozenset()
    is_limit: bool = False
    means: str = ""

    @property
    def is_the_same_throughout(self) -> bool:
        values = {point.value for point in self.points}
        return len(self.points) >= FEWEST_POINTS_OF_A_LIMIT and len(values) == 1 and None not in values


LimitNamed = Callable[[str], Series | None]


@dataclass(frozen=True)
class Plot:
    categories: list[str]
    series: list[Series]
    categories_are_periods: bool
    series_are_periods: bool = False
    adds_up: bool = True
    default_names: tuple[str, ...] = ()
    groups: tuple[tuple[str, str], ...] = ()

    @property
    def repeats_a_series(self) -> bool:
        names = {series.name for series in self.series}
        return any(series.carries & (names - {series.name}) for series in self.series)

    def swapped(self) -> Plot:
        series = [Series(category, category, [entry.points[index] for entry in self.series], self.series[0].unit) for index, category in enumerate(self.categories)]
        return Plot([entry.header for entry in self.series], series, self.series_are_periods, self.categories_are_periods, self.adds_up)


@dataclass(frozen=True)
class ChartSpot:
    sheet: str
    row: int
    first_column: int
    last_column: int
    slot: int
    slots: int


@dataclass(frozen=True)
class PlacedChart:
    spot: ChartSpot
    kind: str
    title: str
    plot: Plot
    height: float

    @property
    def sheet(self) -> str:
        return self.spot.sheet

    @property
    def last_row(self) -> int:
        return self.spot.row + rows_spanned(self.height) - 1

    @property
    def groups(self) -> tuple[tuple[str, str], ...]:
        return self.plot.groups if self.kind in ("column", "stacked") else ()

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
    if plot.repeats_a_series:
        return "column" if kind == "stacked" else kind
    values = [point.value for series in plot.series for point in series.points if point.value is not None]
    is_crowded = len(plot.series) > 1 and len(plot.series) * len(plot.categories) > MOST_BARS_SIDE_BY_SIDE
    return "stacked" if kind == "column" and is_crowded and plot.adds_up and all(value >= 0 for value in values) else kind


def chosen_series(plot: Plot, names: list[str] | tuple[str, ...], limit_named: LimitNamed, location: str) -> Plot:
    if not names:
        require_one_unit(plot, location)
        return plot
    known = {str(series.name): series for series in plot.series}
    chosen = [[series for series in plot.series if name in (str(series.name), series.measure)] for name in names]
    limits = {name: limit_named(name) for name, found in zip(names, chosen) if not found}
    unknown = next((name for name, limit in limits.items() if limit is None), None)
    if unknown is not None:
        raise invalid(f"{location}.series: no series {unknown!r}; the view draws {', '.join(known)}", f"{location}.series")
    named = [series for found in chosen for series in found]
    drawn = named if len(named) + len(limits) == len(names) else [series for series in plot.series if series in named]
    return replace(plot, series=[*drawn, *(replace(limit, points=limit.points * len(plot.categories)) for limit in limits.values())])


def with_limits_told(plot: Plot) -> Plot:
    has_course = any(not series.is_the_same_throughout for series in plot.series)
    return replace(plot, series=[replace(series, is_limit=series.is_limit or has_course and series.is_the_same_throughout) for series in plot.series])


def with_marked_points(plot: Plot, marks: list[Mark]) -> Plot:
    marked = [found for series in plot.series if not series.is_limit for means in MEANINGS if (found := marked_series(series, [mark for mark in marks if mark.means == means], means)) is not None]
    return replace(plot, series=[*plot.series, *marked])


def marked_series(series: Series, marks: list[Mark], means: str) -> Series | None:
    points = [replace(point, value=None, condition=any_of([condition for mark in marks if (condition := mark.condition_at(point.cell))])) for point in series.points]
    return Series(series.name, series.header, points, series.unit, means=means) if any(point.condition for point in points) else None


def any_of(conditions: list[str]) -> str:
    return conditions[0] if len(conditions) == 1 else f"OR({','.join(conditions)})" if conditions else ""


def require_one_unit(plot: Plot, location: str) -> None:
    if len({series.unit for series in plot.series}) > 1:
        listed = ", ".join(f"{series.name} ({series.unit.name or series.unit.type})" for series in plot.series)
        raise invalid(f"{location}: the view's measures are in different units and one chart draws one: {listed}", f"{location}.series", 'set "series" to the measures the chart is about')


def chart_height(plot: Plot, kind: str) -> float:
    if kind != "bar":
        return DEFAULT_HEIGHT
    bars = len(plot.categories) * len(plot.series)
    return min(max(DEFAULT_HEIGHT, BAR_CHART_FRAME_CENTIMETRES + BAR_CENTIMETRES * bars), TALLEST_CHART_CENTIMETRES)


def charts_beside(centimetres: float, count: int) -> int:
    return max(1, min(count, int(centimetres // NARROWEST_CHART_CENTIMETRES)))


def placed_chart(entry: dict, view_title: str, plot: Plot, limit_named: LimitNamed, marks: list[Mark], spot: ChartSpot, location: str) -> PlacedChart:
    chosen = drawn_plot(chosen_series(plot, entry.get("series") or plot.default_names, limit_named, location), entry["type"])
    if not chosen.series or not chosen.categories:
        raise invalid(f"{location}.view: {entry['view']!r} has no numbers to draw", f"{location}.view")
    kind = drawn_kind(chosen, entry["type"])
    title = entry.get("title") or view_title
    chosen = with_marked_points(with_limits_told(chosen), marks) if kind == "line" else chosen
    return PlacedChart(spot, kind, "" if title == view_title else title, chosen, chart_height(chosen, kind))


def category_formula(plot: Plot, category: str, index: int) -> str:
    is_partial = any(series.points[index].is_partial for series in plot.series)
    return f'={category}&"{PARTIAL_MARK}"' if is_partial else f"={category}"


def point_formula(point: Point) -> str:
    if point.condition:
        return f"=IF({point.condition},{point.cell},NA())"
    return f"=IF(ISNUMBER({point.cell}),{point.cell},NA())" if point.cell else MISSING_POINT
