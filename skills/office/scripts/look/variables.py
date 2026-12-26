from __future__ import annotations

from dataclasses import asdict

from look.derive import Look


RULED = "rule"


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
    return color_declarations(look.screen) | font_declarations(look) | size_declarations(look.slide_sizes, "px") | {"corner": f"{look.slide_corner}px"}


def print_declarations(look: Look) -> dict[str, str]:
    return color_declarations(look.print) | font_declarations(look) | size_declarations(look.print_sizes, "pt") | {"corner": f"{look.print_corner:g}mm"}


def rule(selector: str, declarations: dict[str, str]) -> str:
    return f"{selector} {{ {' '.join(f'--{name}: {value};' for name, value in declarations.items())} }}"
