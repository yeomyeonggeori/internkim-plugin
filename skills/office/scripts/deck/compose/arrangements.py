from __future__ import annotations

from dataclasses import dataclass

from deck.compose.forms import Chart, Figure, Item, Page, written_width


SETTINGS = ("large", "open", "roomy", "regular", "compact")
SHORT_HEAD, SHORT_TEXT = 30, 150
SHORT_NAME, LEAST_NAMES_IN_TWO_COLUMNS = 24, 4
MOST_COLUMNS_BESIDE_A_READING = 4
MOST_LABELS_IN_A_NARROW_CHART = 7
MOST_COLUMN_LABELS, MOST_COLUMN_SERIES = 8, 2
LEAD_AND_TWO = 3


@dataclass(frozen=True)
class Arrangement:
    name: str
    family: str


ARRANGEMENTS = {arrangement.name: arrangement for arrangement in (
    Arrangement("cover", "cover"),
    Arrangement("statement", "statement"),
    Arrangement("columns", "columns"),
    Arrangement("grid", "columns"),
    Arrangement("rows", "rows"),
    Arrangement("stacked", "rows"),
    Arrangement("names", "names"),
    Arrangement("name-grid", "names"),
    Arrangement("one-figure", "figure"),
    Arrangement("lead-figure", "figure"),
    Arrangement("figure-columns", "columns"),
    Arrangement("figure-rows", "rows"),
    Arrangement("table-full", "table"),
    Arrangement("table-beside", "beside"),
    Arrangement("chart-beside", "beside"),
    Arrangement("chart-over", "chart"),
    Arrangement("step-columns", "columns"),
    Arrangement("step-rows", "rows"),
    Arrangement("step-stacked", "rows"),
    Arrangement("drawing", "drawing"),
    Arrangement("asks", "asks"),
    Arrangement("ask-rows", "asks"),
)}


def arrangements_for(page: Page, is_cover: bool) -> tuple[str, ...]:
    if not page.form:
        return ("cover",) if is_cover else ("statement",)
    return FORM_ARRANGEMENTS[page.form](page)


def are_even(parts: tuple[Item, ...] | tuple[Figure, ...]) -> bool:
    return len({bool(part.text) for part in parts}) == 1


def point_arrangements(page: Page) -> tuple[str, ...]:
    points = page.body
    longest_text, longest_head = (max(written_width(getattr(point, name)) for point in points) for name in ("text", "head"))
    if not longest_text:
        return ("name-grid", "names") if len(points) >= LEAST_NAMES_IN_TWO_COLUMNS and longest_head <= SHORT_NAME and not page.photo else ("names",)
    if page.photo:
        return ("rows",)
    if len(points) == 1:
        return ("asks",)
    if not are_even(points):
        return ("stacked",)
    if longest_head > SHORT_HEAD:
        return ("rows", "grid") if len(points) >= 4 else ("rows", "columns")
    if len(points) <= 3:
        return ("columns", "rows") if longest_text <= SHORT_TEXT else ("rows", "columns")
    return ("grid", "rows") if longest_text <= SHORT_TEXT else ("rows", "grid")


def figure_arrangements(page: Page) -> tuple[str, ...]:
    if len(page.body) == 1:
        return ("one-figure",)
    if page.photo:
        return ("figure-columns",)
    columns = ("figure-columns",) if are_even(page.body) else ()
    if len(page.body) == LEAD_AND_TWO:
        return ("lead-figure", *columns, "figure-rows")
    return (*columns, "figure-rows", "lead-figure")


def step_arrangements(page: Page) -> tuple[str, ...]:
    return ("step-columns", "step-rows" if are_even(page.body) else "step-stacked")


def ask_arrangements(page: Page) -> tuple[str, ...]:
    return ("asks", "ask-rows") if are_even(page.body) and not page.space else ("asks",)


def table_arrangements(page: Page) -> tuple[str, ...]:
    if not page.body.reading:
        return ("table-full",)
    return ("table-beside", "table-full") if len(page.body.columns) <= MOST_COLUMNS_BESIDE_A_READING else ("table-full",)


def chart_arrangements(page: Page) -> tuple[str, ...]:
    is_wide = len(page.body.labels) > MOST_LABELS_IN_A_NARROW_CHART or len(page.body.series) > MOST_COLUMN_SERIES
    return ("chart-over", "chart-beside") if is_wide else ("chart-beside", "chart-over")


FORM_ARRANGEMENTS = {
    "points": point_arrangements,
    "figures": figure_arrangements,
    "table": table_arrangements,
    "chart": chart_arrangements,
    "steps": step_arrangements,
    "drawing": lambda page: ("drawing",),
    "asks": ask_arrangements,
}


def chart_kinds(chart: Chart) -> tuple[str, ...]:
    if chart.shows == "ranking":
        return ("bar",)
    if chart.shows == "share":
        return ("donut", "bar") if len(chart.series) == 1 else ("stacked100",)
    if len(chart.labels) > MOST_COLUMN_LABELS or len(chart.series) > MOST_COLUMN_SERIES:
        return ("line",)
    return ("column", "bar") if len(chart.series) == 1 else ("column", "bar", "line")
