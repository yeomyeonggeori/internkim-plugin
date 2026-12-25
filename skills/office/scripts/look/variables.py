from __future__ import annotations

from dataclasses import asdict

from look.derive import Look
from look.palette import filled_palette, inverse_palette


SLIDE_SPACES = {"s1": 8, "s2": 16, "s3": 24, "s4": 40, "s5": 64, "s6": 96}
RULED, TINTED = "rule", "tint"


def color_declarations(palette: dict[str, str]) -> dict[str, str]:
    return {name: f"#{value}" for name, value in palette.items()}


def font_declarations(look: Look) -> dict[str, str]:
    return {
        "display-font": f"'{look.seeds.display}'",
        "text-font": f"'{look.seeds.text}'",
        "figure-font": f"'{look.seeds.figures}'",
        "display-weight": str(look.display_weight),
        "figure-weight": str(look.figure_weight),
    }


def size_declarations(sizes, unit: str) -> dict[str, str]:
    return {f"size-{name.replace('_', '-')}": f"{value:g}{unit}" for name, value in asdict(sizes).items()}


def slide_declarations(look: Look) -> dict[str, str]:
    spaces = {name: f"{pixels}px" for name, pixels in SLIDE_SPACES.items()}
    return color_declarations(look.screen) | font_declarations(look) | size_declarations(look.slide_sizes, "px") | spaces | {"corner": f"{look.slide_corner}px"} | panel_declarations(look.seeds.grouping)


def print_declarations(look: Look) -> dict[str, str]:
    return color_declarations(look.print) | font_declarations(look) | size_declarations(look.print_sizes, "pt") | {"corner": f"{look.print_corner:g}mm"}


def panel_declarations(grouping: str) -> dict[str, str]:
    if grouping == RULED:
        return {"panel-ground": "transparent", "panel-ink": "var(--ink)", "panel-rule": "2px solid var(--ink)", "panel-padding": "var(--s3) 0 0", "panel-corner": "0"}
    ground, ink = ("var(--surface)", "var(--ink)") if grouping == TINTED else ("var(--ink)", "var(--paper)")
    return {"panel-ground": ground, "panel-ink": ink, "panel-rule": "0", "panel-padding": "var(--s4)", "panel-corner": "var(--corner)"}


def inverse_declarations(look: Look) -> dict[str, str]:
    return color_declarations(inverse_palette(look.screen))


def fill_declarations(look: Look) -> dict[str, str]:
    return color_declarations(filled_palette(look.screen))


def rule(selector: str, declarations: dict[str, str]) -> str:
    return f"{selector} {{ {' '.join(f'--{name}: {value};' for name, value in declarations.items())} }}"
