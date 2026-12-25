from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from core.office_result import ERROR, Issue, IssueKind
from core.office_routing import LOOK_FILE_NAME
from deck.deck_kit import KIT_PATH
from look.charts import SERIES_TONES, series_color
from look.derive import Look
from look.palette import filled_palette, inverse_palette
from look.requested_look import read_requested_look
from look.variables import color_declarations, fill_declarations, inverse_declarations, panel_declarations, rule, slide_declarations


LOOK_STYLESHEET_PATH = KIT_PATH / "look.css"
BLOCK = "block"
TEXT_STYLES = ("display", "title", "heading", "lead", "body", "small", "label", "figure", "figure-medium")
COLOR_STYLES = ("muted", "accent", "accent-text", "support-text")
GROUND_STYLES = ("panel", "tint", "inverse", "fill")
RULE_STYLES = ("rule", "hair", "rows")
TABLE_STYLES = ("open", "total", "mark", "number")
SHAPE_STYLES = ("steps", "sides")
STYLE_NAMES = TEXT_STYLES + COLOR_STYLES + GROUND_STYLES + RULE_STYLES + TABLE_STYLES + SHAPE_STYLES

LOOK_MISSING = IssueKind("LOOK_MISSING", ERROR, "look.json, what the deck looks like, is missing", "write look.json first, as references/look.md shows, then run office check look.json")


def read_deck_look(directory: Path) -> tuple[Look | None, list[Issue]]:
    path = directory / LOOK_FILE_NAME
    if not path.is_file():
        return None, [LOOK_MISSING.issue(f"{LOOK_FILE_NAME} was not found beside outline.json", LOOK_FILE_NAME)]
    return read_requested_look(path)


def look_style(look: Look) -> str:
    return "\n".join([*look_rules(look), LOOK_STYLESHEET_PATH.read_text(encoding="utf-8")])


def series_declarations(palette: dict[str, str]) -> dict[str, str]:
    return {f"series-{index + 1}": f"#{series_color(palette, index)}" for index in range(len(SERIES_TONES))}


def look_palettes(look: Look) -> tuple[dict[str, str], ...]:
    return look.screen, inverse_palette(look.screen), filled_palette(look.screen)


def look_rules(look: Look) -> list[str]:
    panel, (screen, inverse, filled) = panel_declarations(look.seeds.grouping), look_palettes(look)
    rules = [rule("section", slide_declarations(look) | series_declarations(screen)), rule(".inverse", inverse_declarations(look) | panel | series_declarations(inverse)), rule(".fill", fill_declarations(look) | panel | series_declarations(filled))]
    if look.seeds.grouping != BLOCK:
        return rules
    ink, paper = f"#{look.screen['ink']}", f"#{look.screen['paper']}"
    dark, light = {"panel-ground": ink, "panel-ink": paper}, {"panel-ground": paper, "panel-ink": ink}
    return rules + [rule("section", dark), rule(".fill", dark), rule(".inverse", light), rule(".panel", inverse_declarations(look)), rule(".inverse .panel", color_declarations(look.screen))]


def look_colors(look: Look) -> list[str]:
    return sorted({color for palette in look_palettes(look) for color in (*palette.values(), *(series_color(palette, index) for index in range(len(SERIES_TONES))))})


def look_families(look: Look) -> list[str]:
    return list(dict.fromkeys((look.seeds.display, look.seeds.text, look.seeds.figures)))


def style_sizes(look: Look) -> dict[str, int]:
    return {name.replace("_", "-"): size for name, size in asdict(look.slide_sizes).items()}


def look_limits(look: Look) -> dict[str, object]:
    return {"lookSizes": style_sizes(look), "lookColors": look_colors(look), "lookFamilies": look_families(look)}


def look_summary(look: Look) -> dict:
    return {
        "sizes": style_sizes(look),
        "colors": {name: f"#{look.screen[name]}" for name in ("paper", "ink", "muted", "accent", "support")},
        "fonts": {"display": look.seeds.display, "text": look.seeds.text},
        "styles": list(STYLE_NAMES),
    }
