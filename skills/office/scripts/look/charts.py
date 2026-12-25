from __future__ import annotations

from dataclasses import dataclass, replace

from charts.look import ChartLook, LabelLook, TextLook
from core.css_color import contrast_ratio, tinted
from core.units import points_to_pixels
from look.derive import THEME_COLORS


@dataclass(frozen=True)
class SeriesTone:
    name: str
    tint: float = 0.0


SERIES_TONES = (
    SeriesTone("accent"), SeriesTone("support"), SeriesTone("accent-soft"), SeriesTone("ink"),
    SeriesTone("accent", -0.4), SeriesTone("support", 0.4), SeriesTone("muted"), SeriesTone("support", -0.5),
)
TEXT_NAME, TITLE_NAME, GRIDLINE_NAME = "muted", "ink", "line"
CHART_TEXT_POINTS = 8
CHART_TITLE_POINTS = 10.5
CHART_HEIGHT_RATIO = 0.42


def chart_in_look(chart: ChartLook, palette: dict[str, str], slice_count: int = 0, text_scale: float = 1.0) -> ChartLook:
    text_size = points_to_pixels(CHART_TEXT_POINTS * text_scale)
    colors = tuple(f"#{series_color(palette, index).lower()}" for index in range(len(SERIES_TONES)))
    return replace(
        chart,
        series_colors=colors,
        slice_colors=colors,
        text=TextLook(css_color(palette, TEXT_NAME), text_size),
        title=TextLook(css_color(palette, TITLE_NAME), points_to_pixels(CHART_TITLE_POINTS * text_scale), bold=True),
        title_is_leading=True,
        gridlines=css_color(palette, GRIDLINE_NAME) if chart.gridlines else None,
        axis_line=css_color(palette, TITLE_NAME),
        frame=None,
        labels=tuple(labels_in_look(labels, palette, index, slice_count, text_size) if labels else None for index, labels in enumerate(chart.labels)),
    )


def labels_in_look(labels: LabelLook, palette: dict[str, str], series: int, slice_count: int, text_size: float) -> LabelLook:
    def label_on(name: str):
        return replace(labels.default, text=TextLook(css_color(palette, name), text_size, bold=labels.default.is_inside))

    if not labels.default.is_inside:
        return LabelLook(label_on(TITLE_NAME))
    return LabelLook(label_on(name_on_series(palette, series)), {index: label_on(name_on_series(palette, index)) for index in range(slice_count)})


def series_tone(index: int) -> SeriesTone:
    return SERIES_TONES[index % len(SERIES_TONES)]


def series_color(palette: dict[str, str], index: int) -> str:
    tone = series_tone(index)
    return tinted(palette[tone.name], tone.tint)


def name_on_series(palette: dict[str, str], index: int) -> str:
    return max(("paper", "ink"), key=lambda name: contrast_ratio(palette[name], series_color(palette, index)))


def css_color(palette: dict[str, str], name: str) -> str:
    return f"#{palette[name].lower()}"


def theme_palette(theme_colors: dict[str, str]) -> dict[str, str]:
    return {name: theme_colors[slot] for slot, name in THEME_COLORS.items()}
