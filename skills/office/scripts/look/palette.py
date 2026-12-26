from __future__ import annotations

from core.css_color import contrast_ratio, hex_oklch, relative_luminance
from look.seeds import ACCENT_CONTRAST, Seeds


WHITE = "FFFFFF"
BLACK = "000000"
WARNING_RED = "C4321C"
READING_CONTRAST = 4.6
FILLED_CONTRAST = 4.5
MARK_CONTRAST = 3.1
SHADE_STEPS = 20
BRIGHT_LIGHTNESS, BRIGHT_CHROMA = 0.67, 0.1


def mixed(first: str, second: str, share: float) -> str:
    channels = zip(bytes.fromhex(first), bytes.fromhex(second))
    return "".join(f"{round(start + (end - start) * share):02X}" for start, end in channels)


def readable(color: str, target: str, grounds: tuple[str, ...], minimum: float) -> str:
    for step in range(SHADE_STEPS + 1):
        candidate = mixed(color, target, step / SHADE_STEPS)
        if all(contrast_ratio(candidate, ground) >= minimum for ground in grounds):
            return candidate
    return target


def palette(paper: str, ink: str, accent: str, support: str) -> dict[str, str]:
    second = support or mixed(ink, paper, 0.45)
    surface = mixed(paper, ink, 0.05)
    tint = mixed(paper, accent, 0.12)
    negative_tint = mixed(paper, WARNING_RED, 0.1)
    support_tint = mixed(paper, second, 0.16)
    grounds = (paper, surface)
    return {
        "paper": paper,
        "ink": ink,
        "muted": readable(mixed(ink, paper, 0.42), ink, grounds, READING_CONTRAST),
        "faint": readable(mixed(ink, paper, 0.58), ink, (paper,), MARK_CONTRAST),
        "line": mixed(ink, paper, 0.84),
        "surface": surface,
        "tint": tint,
        "accent": accent,
        "accent-soft": mixed(paper, accent, 0.4),
        "accent-large": readable(accent, ink, (paper,), ACCENT_CONTRAST),
        "accent-text": readable(accent, ink, (*grounds, tint), READING_CONTRAST),
        "on-accent": text_on(accent, paper, ink),
        "support": second,
        "support-text": readable(second, ink, (*grounds, support_tint), READING_CONTRAST),
        "support-tint": support_tint,
        "negative": readable(WARNING_RED, ink, (*grounds, negative_tint), READING_CONTRAST),
        "negative-tint": negative_tint,
    }


def text_on(fill: str, paper: str, ink: str) -> str:
    nearest = max((paper, ink), key=lambda color: contrast_ratio(color, fill))
    extreme = WHITE if relative_luminance(nearest) > relative_luminance(fill) else BLACK
    reached = readable(nearest, extreme, (fill,), FILLED_CONTRAST)
    return reached if contrast_ratio(reached, fill) >= FILLED_CONTRAST else max((WHITE, BLACK), key=lambda color: contrast_ratio(color, fill))


def screen_palette(seeds: Seeds) -> dict[str, str]:
    return palette(seeds.paper, seeds.ink, seeds.accent, seeds.support)


def print_palette(seeds: Seeds) -> dict[str, str]:
    return palette(WHITE, min((seeds.paper, seeds.ink), key=relative_luminance), seeds.accent, seeds.support)


def inverse_palette(colors: dict[str, str]) -> dict[str, str]:
    return palette(colors["ink"], colors["paper"], readable(colors["accent"], colors["paper"], (colors["ink"],), ACCENT_CONTRAST), colors["support"])


def can_fill_a_page(colors: dict[str, str]) -> bool:
    lightness, chroma, _ = hex_oklch(colors["accent"])
    lighter = max((colors["paper"], colors["ink"]), key=relative_luminance)
    is_bright = lightness >= BRIGHT_LIGHTNESS and chroma >= BRIGHT_CHROMA
    return is_bright or contrast_ratio(lighter, colors["accent"]) >= FILLED_CONTRAST


def filled_palette(colors: dict[str, str]) -> dict[str, str]:
    paper, ink = colors["accent"], colors["on-accent"]
    grounds = (paper, mixed(paper, ink, 0.1))
    return {
        **colors,
        "paper": paper,
        "ink": ink,
        "muted": readable(mixed(ink, paper, 0.2), ink, (paper,), FILLED_CONTRAST),
        "line": mixed(paper, ink, 0.3),
        "surface": grounds[1],
        "accent": ink,
        "accent-large": ink,
        "accent-text": ink,
        "accent-soft": mixed(paper, ink, 0.4),
        "on-accent": paper,
    }
