from __future__ import annotations

from render.office_preview import pixels
from core.units import points_to_pixels


DEFAULT_FONT_SIZE_POINTS = 10
HIGHLIGHT_COLORS = {
    "yellow": "#ffff00", "green": "#00ff00", "cyan": "#00ffff", "magenta": "#ff00ff", "blue": "#0000ff", "red": "#ff0000",
    "darkBlue": "#000080", "darkCyan": "#008080", "darkGreen": "#008000", "darkMagenta": "#800080", "darkRed": "#800000",
    "darkYellow": "#808000", "darkGray": "#808080", "lightGray": "#c0c0c0", "black": "#000000", "white": "#ffffff",
}
BORDER_STYLES = {"single": "solid", "thick": "solid", "double": "double", "dotted": "dotted", "dashed": "dashed", "dashSmallGap": "dashed", "dotDash": "dashed", "dotDotDash": "dotted", "triple": "double", "wave": "solid"}
NO_BORDER = ("nil", "none")
DOUBLE_BORDER_PIXELS = 3.0


def hex_color(value: str | None) -> str | None:
    if not value or value == "auto":
        return None
    return f"#{value.lower()}" if len(value) == 6 else None


def text_decoration(properties: dict) -> str | None:
    lines = [name for name, flag in (("underline", properties.get("underline")), ("line-through", properties.get("strike"))) if flag]
    return " ".join(lines) or None


def border_value(border: dict | None) -> str | None:
    if not is_drawn(border):
        return None
    return f"{pixels(border_width(border))} {border_style(border)} {hex_color(border.get('color')) or '#000000'}"


def is_drawn(border: dict | None) -> bool:
    return bool(border) and border.get("style") not in NO_BORDER


def border_style(border: dict) -> str:
    return BORDER_STYLES.get(border.get("style"), "solid")


def border_width(border: dict | None) -> float:
    if not is_drawn(border):
        return 0.0
    width = points_to_pixels(border.get("size", 4) / 8)
    return max(width, DOUBLE_BORDER_PIXELS) if border_style(border) == "double" else width
