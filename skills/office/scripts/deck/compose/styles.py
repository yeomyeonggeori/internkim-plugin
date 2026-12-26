from __future__ import annotations

from deck.compose.arrangements import SETTINGS
from deck.deck_kit import KIT_PATH
from look.charts import SERIES_TONES, series_color
from deck.company_template.template import Template
from deck.deck_look import DeckLook
from look.derive import Look, even, spaced
from look.palette import filled_palette, inverse_palette
from look.variables import color_declarations, rule, slide_declarations


COMPOSER_STYLESHEET = KIT_PATH / "compose.css"
ALONE_SCALES = {"large": 2.0, "open": 2.0, "roomy": 1.75, "regular": 1.5, "compact": 1.0}
DISPLAY_SCALES = {"large": 1.2, "open": 1.2, "roomy": 1.0, "regular": 0.74, "compact": 0.55}
GAP, PADDING = 48, 22
LINE, LINE_CHARACTERS = 1180, 30
CELL_PADDINGS = {"large": 20, "open": 16, "roomy": 16, "regular": 12, "compact": 8}
TITLE_LEAD = 8


def tone_declarations(palette: dict[str, str]) -> dict[str, str]:
    tones = {f"tone-{place + 1}": f"#{series_color(palette, place)}" for place in range(len(SERIES_TONES))}
    return tones | {f"series-{place + 1}": f"var(--tone-{place + 1})" for place in range(len(SERIES_TONES))} | {"rest": "var(--accent-soft)"}


def ground_rules(look: DeckLook) -> list[str]:
    grounds = {"section": look.screen, ".inverse": inverse_palette(look.screen), ".fill": filled_palette(look.screen)}
    first, *others = grounds
    return [rule(first, slide_declarations(look) | look.page_declarations | tone_declarations(look.screen)), *(rule(name, color_declarations(grounds[name]) | tone_declarations(grounds[name])) for name in others)]


def size_rule(look: Look, setting: str) -> str:
    sizes, sized = look.slide_sizes, look.slide_sizes.in_setting(setting)
    midway = (sized.figure + sized.figure_medium) // 2
    below_the_title = max(sizes.label, sizes.title - TITLE_LEAD)
    declared = {
        "item-head": min(sized.heading, below_the_title), "item-text": sized.body, "cell": sized.table, "note": sized.small, "number": sized.figure_medium, "reading": sized.lead,
        "number-of-two": midway if setting == SETTINGS[-1] else sized.figure, "number-of-three": midway, "number-lead": midway if setting == SETTINGS[-1] else sizes.figure, "number-alone": round(sizes.figure * ALONE_SCALES[setting]),
        "ask": min(even((sized.heading + sizes.title) / 2), below_the_title), "display": even(sizes.display * DISPLAY_SCALES[setting]), "line-width": max(LINE, LINE_CHARACTERS * sized.body), "gap": spaced(GAP, setting), "pad": spaced(PADDING, setting), "cell-pad": CELL_PADDINGS[setting],
    }
    return rule(f"section.size-{setting}", {name: f"{pixels}px" for name, pixels in declared.items()})


def template_rules(template: Template) -> list[str]:
    grounds = [f".on-{name} {{ background-image: url({ground}); background-size: 100% 100%; }}" for name, ground in template.ground_uris.items()]
    places = [f".{name}-{part} {{ {declared(place.declarations)} }}" for name, page in template.pages.items() for part, place in page.places.items()]
    return [*grounds, *places, f".in-template * {{ letter-spacing: {template.widening:g}em !important; }}"]


def declared(declarations: dict[str, str]) -> str:
    return " ".join(f"{name}: {value};" for name, value in declarations.items())


def composer_styles(look: DeckLook) -> str:
    composed = COMPOSER_STYLESHEET.read_text(encoding="utf-8")
    return "\n".join([*ground_rules(look), *(size_rule(look, setting) for setting in SETTINGS), composed, *(template_rules(look.template) if look.template else ())])
