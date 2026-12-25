from __future__ import annotations

from charts.look import ChartTones, TextLook
from core.units import points_to_pixels
from look.derive import THEME_COLORS


SERIES_NAMES = ("accent", "support", "accent-soft", "ink", "support-tint", "muted")
TEXT_NAME, TITLE_NAME, GRIDLINE_NAME, SLICE_TEXT_NAME = "muted", "ink", "line", "paper"
CHART_TEXT_POINTS = 8
CHART_TITLE_POINTS = 10.5
CHART_HEIGHT_RATIO = 0.42


def series_colors(palette: dict[str, str]) -> tuple[str, ...]:
    return tuple(f"#{palette[name].lower()}" for name in SERIES_NAMES)


def chart_tones(palette: dict[str, str]) -> ChartTones:
    size, title_size = points_to_pixels(CHART_TEXT_POINTS), points_to_pixels(CHART_TITLE_POINTS)
    return ChartTones(
        text=TextLook(f"#{palette[TEXT_NAME]}", size),
        label=TextLook(f"#{palette[TITLE_NAME]}", size),
        slice=TextLook(f"#{palette[SLICE_TEXT_NAME]}", size, bold=True),
        title=TextLook(f"#{palette[TITLE_NAME]}", title_size, bold=True),
        gridlines=f"#{palette[GRIDLINE_NAME]}",
        axis_line=f"#{palette[TITLE_NAME]}",
        frame=None,
        title_is_leading=True,
    )


def theme_palette(theme_colors: dict[str, str]) -> dict[str, str]:
    return {name: theme_colors[slot] for slot, name in THEME_COLORS.items()}
