from __future__ import annotations

from openpyxl.drawing.colors import ColorChoice, SchemeColor

from core.css_color import contrast_ratio, hex_oklch
from core.office_theme import ACCENT_SLOTS, THEME_SLOTS
from look.charts import SERIES_TONES, series_color
from look.palette import MARK_CONTRAST, WHITE, palette, readable
from sheet.preview.colors import css_color, theme_palette


GREYEST_COLOR_CHROMA = 0.015
DEEPENING_STEPS = 24
FULL_CHANNEL = 255
INK_SLOT = THEME_SLOTS.index("dk1")


def table_colors(worksheet, bounds: tuple[int, int, int, int]) -> list[ColorChoice]:
    theme = theme_palette(worksheet.parent.loaded_theme)
    header = [worksheet.cell(bounds[0], column) for column in range(bounds[1], bounds[3] + 1)]
    shown = next((color for cell in header if (color := header_color(cell, theme)) is not None), None)
    if shown is None:
        return accents_from(0)
    if shown.type == "theme" and THEME_SLOTS[shown.theme] in ACCENT_SLOTS:
        return accents_from(ACCENT_SLOTS.index(THEME_SLOTS[shown.theme]))
    accent = readable(deepened(hex_of(shown, theme)), theme[INK_SLOT], (WHITE,), MARK_CONTRAST)
    tones = palette(WHITE, theme[INK_SLOT], accent, "")
    return [ColorChoice(srgbClr=series_color(tones, index)) for index in range(len(SERIES_TONES))]


def accents_from(first: int) -> list[ColorChoice]:
    return [ColorChoice(schemeClr=SchemeColor(val=slot)) for slot in (*ACCENT_SLOTS[first:], *ACCENT_SLOTS[:first])]


def header_color(cell, theme: tuple[str, ...]):
    if cell.fill.fill_type == "solid":
        fill = hex_of(cell.fill.fgColor, theme)
        if fill and (has_hue(fill) or contrast_ratio(fill, WHITE) >= MARK_CONTRAST):
            return cell.fill.fgColor
    lettering = hex_of(cell.font.color, theme)
    return cell.font.color if lettering and has_hue(lettering) and contrast_ratio(lettering, WHITE) >= MARK_CONTRAST else None


def deepened(color: str) -> str:
    from_white = [FULL_CHANNEL - int(color[start:start + 2], 16) for start in (0, 2, 4)]
    deepest = FULL_CHANNEL / max(from_white)
    shades = [shade(from_white, 1 + (deepest - 1) * step / DEEPENING_STEPS) for step in range(DEEPENING_STEPS + 1)]
    return next((color for color in shades if contrast_ratio(color, WHITE) >= MARK_CONTRAST), shades[-1])


def shade(from_white: list[int], depth: float) -> str:
    return "".join(f"{round(FULL_CHANNEL - distance * depth):02X}" for distance in from_white)


def has_hue(color: str) -> bool:
    return hex_oklch(color)[1] >= GREYEST_COLOR_CHROMA


def hex_of(color, theme: tuple[str, ...]) -> str | None:
    shown = css_color(color, theme)
    return shown.lstrip("#").upper() if shown else None
