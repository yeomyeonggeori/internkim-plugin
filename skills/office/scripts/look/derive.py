from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from functools import cached_property

from core.css_color import relative_luminance
from core.office_theme import THEME_SLOTS
from fonts.registry import bundled_family
from look.palette import print_palette, screen_palette
from look.seeds import AT_A_DESK, FROM_AFAR, IN_A_ROOM, LARGE_READING, ON_A_LOOP, REGULAR_READING, Seeds


HEAVIEST_WEIGHT = 800
TITLE_WEIGHT = 700
QUIET = "quiet"
THEME_COLORS = dict(zip(THEME_SLOTS, ("paper", "ink", "surface", "muted", "accent", "support", "accent-soft", "negative", "support-tint", "line", "accent-text", "muted")))


SETTING_SCALES = {"large": 1.4, "open": 1.2, "roomy": 1.1, "regular": 1.0, "compact": 0.86}


@dataclass(frozen=True)
class SlideSizes:
    display: int
    title: int
    heading: int
    figure: int
    figure_medium: int
    lead: int = 36
    body: int = 30
    table: int = 26
    small: int = 22
    label: int = 20

    def in_setting(self, setting: str) -> SlideSizes:
        return SlideSizes(**{name: max(self.small, even(pixels * SETTING_SCALES[setting])) for name, pixels in asdict(self).items()})


def even(pixels: float) -> int:
    return round(pixels / 2) * 2


def spaced(pixels: int, setting: str) -> int:
    return even(pixels * SETTING_SCALES[setting])


@dataclass(frozen=True)
class PrintSizes:
    title: float
    heading: float
    figure: float = 22
    lead: float = 12.5
    subheading: float = 11
    body: float = 10.5
    table: float = 9.5
    unit: float = 9.5
    caption: float = 9
    kind: float = 8.5
    label: float = 8


SIZES_AT_A_DESK = {"quiet": SlideSizes(104, 50, 34, 120, 60), "firm": SlideSizes(128, 58, 38, 160, 72), "loud": SlideSizes(168, 66, 40, 224, 84)}
SIZES_IN_A_ROOM = {contrast: replace(sizes, small=24) for contrast, sizes in SIZES_AT_A_DESK.items()}
TEXT_FROM_AFAR = {"lead": 56, "body": 50, "table": 50, "small": 44, "label": 44}
SIZES_FROM_AFAR = {"quiet": SlideSizes(120, 76, 60, 200, 112, **TEXT_FROM_AFAR), "firm": SlideSizes(140, 80, 64, 230, 120, **TEXT_FROM_AFAR), "loud": SlideSizes(168, 84, 68, 260, 132, **TEXT_FROM_AFAR)}
SLIDE_SIZES = {AT_A_DESK: SIZES_AT_A_DESK, IN_A_ROOM: SIZES_IN_A_ROOM, FROM_AFAR: SIZES_FROM_AFAR, ON_A_LOOP: SIZES_FROM_AFAR}
LARGE_TEXT = {"figure": 26, "lead": 16, "subheading": 14.5, "body": 14, "table": 13, "unit": 12, "caption": 12, "kind": 11, "label": 11}
PRINT_SIZES = {
    REGULAR_READING: {"quiet": PrintSizes(24, 13), "firm": PrintSizes(28, 14), "loud": PrintSizes(34, 15)},
    LARGE_READING: {"quiet": PrintSizes(28, 17, **LARGE_TEXT), "firm": PrintSizes(32, 18, **LARGE_TEXT), "loud": PrintSizes(38, 19, **LARGE_TEXT)},
}
SLIDE_CORNERS = {"square": 0, "soft": 8, "round": 22}
PRINT_CORNERS_MILLIMETERS = {"square": 0.0, "soft": 1.6, "round": 3.2}


@dataclass(frozen=True)
class Look:
    seeds: Seeds
    source: str = "file"

    @cached_property
    def screen(self) -> dict[str, str]:
        return screen_palette(self.seeds)

    @cached_property
    def print(self) -> dict[str, str]:
        return print_palette(self.seeds)

    @property
    def is_dark(self) -> bool:
        return relative_luminance(self.seeds.paper) < relative_luminance(self.seeds.ink)

    @property
    def shown(self) -> str:
        return self.seeds.shown or IN_A_ROOM

    @property
    def slide_sizes(self) -> SlideSizes:
        return SLIDE_SIZES[self.shown][self.seeds.contrast]

    @property
    def print_sizes(self) -> PrintSizes:
        return PRINT_SIZES[self.seeds.reading][self.seeds.contrast]

    @property
    def reading_scale(self) -> float:
        return self.print_sizes.body / PrintSizes.body

    @property
    def slide_corner(self) -> int:
        return SLIDE_CORNERS[self.seeds.corner]

    @property
    def print_corner(self) -> float:
        return PRINT_CORNERS_MILLIMETERS[self.seeds.corner]

    @property
    def display_weight(self) -> int:
        return heaviest_weight(self.seeds.display, TITLE_WEIGHT if self.seeds.contrast == QUIET else HEAVIEST_WEIGHT)

    @property
    def figure_weight(self) -> int:
        return heaviest_weight(self.seeds.figures, self.display_weight)

    def theme_colors(self, palette: dict[str, str]) -> dict[str, str]:
        return {slot: palette[name] for slot, name in THEME_COLORS.items()}


def heaviest_weight(family_name: str, wanted: int) -> int:
    family = bundled_family(family_name)
    weights = sorted(face.weight for face in family.faces) if family is not None else []
    return max((weight for weight in weights if weight <= wanted), default=wanted)
