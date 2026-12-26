from __future__ import annotations

from deck.compose.arrangements import SETTINGS
from deck.deck_kit import KIT_PATH
from look.charts import SERIES_TONES, series_color
from look.derive import Look, even, spaced
from look.palette import filled_palette, inverse_palette
from look.variables import color_declarations, rule, slide_declarations


COMPOSER_STYLESHEET = KIT_PATH / "compose.css"
ALONE_SCALES = {"large": 2.0, "open": 2.0, "roomy": 1.75, "regular": 1.5, "compact": 1.0}
DISPLAY_SCALES = {"large": 1.2, "open": 1.2, "roomy": 1.0, "regular": 0.8, "compact": 0.55}
GAP, PADDING, CELL_PADDING = 48, 22, 14
TITLE_LEAD = 8


def tone_declarations(palette: dict[str, str]) -> dict[str, str]:
    tones = {f"tone-{place + 1}": f"#{series_color(palette, place)}" for place in range(len(SERIES_TONES))}
    return tones | {f"series-{place + 1}": f"var(--tone-{place + 1})" for place in range(len(SERIES_TONES))} | {"rest": "var(--accent-soft)"}


def ground_rules(look: Look) -> list[str]:
    grounds = {"section": look.screen, ".inverse": inverse_palette(look.screen), ".fill": filled_palette(look.screen)}
    first, *others = grounds
    return [rule(first, slide_declarations(look) | tone_declarations(look.screen)), *(rule(name, color_declarations(grounds[name]) | tone_declarations(grounds[name])) for name in others)]


def size_rule(look: Look, setting: str) -> str:
    sizes, sized = look.slide_sizes, look.slide_sizes.in_setting(setting)
    midway = (sized.figure + sized.figure_medium) // 2
    declared = {
        "item-head": min(sized.heading, sizes.title - TITLE_LEAD), "item-text": sized.body, "cell": sized.table, "note": sized.small, "number": sized.figure_medium, "reading": sized.lead,
        "number-of-two": midway if setting == SETTINGS[-1] else sized.figure, "number-of-three": midway, "number-lead": midway if setting == SETTINGS[-1] else sizes.figure, "number-alone": round(sizes.figure * ALONE_SCALES[setting]),
        "ask": min(even((sized.heading + sizes.title) / 2), sizes.title - TITLE_LEAD), "display": even(sizes.display * DISPLAY_SCALES[setting]), "gap": spaced(GAP, setting), "pad": spaced(PADDING, setting), "cell-pad": spaced(CELL_PADDING, setting),
    }
    return rule(f"section.size-{setting}", {name: f"{pixels}px" for name, pixels in declared.items()})


def composer_styles(look: Look) -> str:
    return "\n".join([*ground_rules(look), *(size_rule(look, setting) for setting in SETTINGS), COMPOSER_STYLESHEET.read_text(encoding="utf-8")])
