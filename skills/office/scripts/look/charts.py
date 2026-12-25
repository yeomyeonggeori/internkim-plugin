from __future__ import annotations

from dataclasses import replace

from charts.look import ChartLook, LabelLook, TextLook
from core.css_color import contrast_ratio
from core.units import points_to_pixels
from look.derive import THEME_COLORS


SERIES_NAMES = ("accent", "support", "accent-soft", "ink", "muted", "support-tint")
TEXT_NAME, TITLE_NAME, GRIDLINE_NAME = "muted", "ink", "line"
CHART_TEXT_POINTS = 8
CHART_TITLE_POINTS = 10.5
CHART_HEIGHT_RATIO = 0.42


def chart_in_look(chart: ChartLook, palette: dict[str, str], slice_count: int = 0) -> ChartLook:
    colors = tuple(css_color(palette, name) for name in SERIES_NAMES)
    return replace(
        chart,
        series_colors=colors,
        slice_colors=colors,
        text=TextLook(css_color(palette, TEXT_NAME), points_to_pixels(CHART_TEXT_POINTS)),
        title=TextLook(css_color(palette, TITLE_NAME), points_to_pixels(CHART_TITLE_POINTS), bold=True),
        title_is_leading=True,
        gridlines=css_color(palette, GRIDLINE_NAME) if chart.gridlines else None,
        axis_line=css_color(palette, TITLE_NAME),
        frame=None,
        labels=tuple(labels_in_look(labels, palette, index, slice_count) if labels else None for index, labels in enumerate(chart.labels)),
    )


def labels_in_look(labels: LabelLook, palette: dict[str, str], series: int, slice_count: int) -> LabelLook:
    def label_on(name: str):
        return replace(labels.default, text=TextLook(css_color(palette, name), points_to_pixels(CHART_TEXT_POINTS), bold=labels.default.is_inside))

    if not labels.default.is_inside:
        return LabelLook(label_on(TITLE_NAME))
    return LabelLook(label_on(name_on(palette, series_name(series))), {index: label_on(name_on(palette, series_name(index))) for index in range(slice_count)})


def series_name(index: int) -> str:
    return SERIES_NAMES[index % len(SERIES_NAMES)]


def name_on(palette: dict[str, str], fill: str) -> str:
    return max(("paper", "ink"), key=lambda name: contrast_ratio(palette[name], palette[fill]))


def css_color(palette: dict[str, str], name: str) -> str:
    return f"#{palette[name].lower()}"


def theme_palette(theme_colors: dict[str, str]) -> dict[str, str]:
    return {name: theme_colors[slot] for slot, name in THEME_COLORS.items()}
