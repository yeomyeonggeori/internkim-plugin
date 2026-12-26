from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from functools import cached_property

from balance.measure import Body
from balance.rhythm import Rhythm
from balance.tokens import BODY_BOTTOM_MARGIN_MILLIMETERS, BODY_SIDE_MARGIN_MILLIMETERS, BODY_TOP_MARGIN_MILLIMETERS
from core.page_sizes import DEFAULT_PAPER, Paper
from core.text_script import is_east_asian
from core.units import MILLIMETRES_PER_INCH, POINTS_PER_INCH
from fonts.measure import FontFace, text_width_points
from fonts.registry import BOLD_WEIGHT, MONOSPACE, REGULAR_WEIGHT, default_family, resolved_face
from look.derive import Look, PrintSizes
from look.variables import print_declarations, rule, size_declarations


POINTS_PER_MILLIMETRE = POINTS_PER_INCH / MILLIMETRES_PER_INCH
TEXT, DISPLAY, FIGURES, CODE = "text", "display", "figures", "code"
REGULAR, BOLD, BODY = "regular", "bold", "body"
AIRY, COMPACT = "airy", "compact"
DENSITY_SPACES = {AIRY: 1.15, "regular": 1.0, COMPACT: 0.82}
DENSITY_LEADINGS = {AIRY: 1.04, "regular": 1.0, COMPACT: 0.94}
EAST_ASIAN_LEADING = 1.68
LATIN_LEADING = 1.5
WRITING_ROW = 11.0
WRITING_ROW_MINIMUM = 7.0
SHEET_MARGIN, SHEET_FOOT = 16.0, 20.0
ROWS_LEFT_FOR_A_HEADING = 3
WRITING_WIDTH = 34.0
WRITING_WIDTH_MINIMUM = 15.0
HANGING_INDENT = 34.0
HANGING_MEASURE_MINIMUM = 100.0
EAST_ASIAN_SHARE = 0.2


@dataclass(frozen=True)
class Spaces:
    title: float = 3.0
    lead: float = 4.0
    fields: float = 7.0
    figures: float = 5.0
    section: float = 7.5
    subsection: float = 5.0
    paragraph: float = 2.2
    item: float = 1.2
    caption: float = 1.8
    object: float = 4.0
    callout: float = 5.0
    letterhead: float = 6.0
    signature: float = 10.0
    inside_section: float = 3.0
    inside_fields: float = 3.4
    inside_figures: float = 3.2
    inside_figure: float = 0.8
    inside_callout: float = 3.6
    inside_row: float = 1.55

    def scaled(self, factor: float) -> Spaces:
        return Spaces(**{name: value * factor for name, value in asdict(self).items()})


@dataclass(frozen=True)
class Widths:
    item: float = 5.8
    callout: float = 4.4
    column: float = 4.0
    field: float = 10.0
    field_label: float = 4.0
    number: float = 2.2
    unit: float = 0.8
    lead: float = 150.0
    band: float = 11.0


@dataclass(frozen=True)
class Leadings:
    title: float = 1.18
    heading: float = 1.3
    lead: float = 1.55
    figure: float = 1.1
    small: float = 1.4


@dataclass(frozen=True)
class Trackings:
    kind: float = 0.06
    title: float = -0.015
    figure: float = -0.02
    label: float = 0.04


@dataclass(frozen=True)
class Rules:
    strong: float = 0.8
    hairline: float = 0.4


@dataclass(frozen=True)
class Voice:
    size: str
    color: str = "ink"
    family: str = TEXT
    weight: str = REGULAR
    leading: str = "small"
    tracking: str = ""
    is_capital: bool = False


SPACES = Spaces()
WIDTHS = Widths()
LEADINGS = Leadings()
TRACKINGS = Trackings()
RULES = Rules()
VOICES = {
    "body": Voice("body", leading=BODY),
    "kind": Voice("kind", "accent-text", weight=BOLD, tracking="kind", is_capital=True),
    "title": Voice("title", family=DISPLAY, weight=DISPLAY, leading="title", tracking="title"),
    "lead": Voice("lead", "muted", leading="lead"),
    "step-when": Voice("body", weight=BOLD, leading=BODY),
    "field-label": Voice("label", "muted", weight=BOLD),
    "field-value": Voice("table"),
    "figure": Voice("figure", family=FIGURES, weight=FIGURES, leading="figure", tracking="figure"),
    "figure-unit": Voice("unit", weight=BOLD, leading="figure"),
    "figure-caption": Voice("caption", "muted"),
    "section": Voice("heading", family=DISPLAY, weight=DISPLAY, leading="heading"),
    "subsection": Voice("subheading", weight=BOLD, leading="heading"),
    "minor-section": Voice("body", weight=BOLD, leading="heading"),
    "caption": Voice("caption", "muted"),
    "cell": Voice("table"),
    "header": Voice("label", "muted", weight=BOLD, tracking="label", is_capital=True),
    "total": Voice("table", weight=BOLD),
    "code": Voice("table", family=CODE),
    "running": Voice("label", "muted"),
}
BULLETS = ("–", "·", "–")
SECTION_VOICES = ("section", "subsection", "minor-section")


@dataclass(frozen=True)
class Page:
    paper: Paper = DEFAULT_PAPER
    top: float = BODY_TOP_MARGIN_MILLIMETERS
    right: float = BODY_SIDE_MARGIN_MILLIMETERS
    bottom: float = BODY_BOTTOM_MARGIN_MILLIMETERS
    left: float = BODY_SIDE_MARGIN_MILLIMETERS
    is_landscape: bool = False
    has_running_lines: bool = True
    is_balanced: bool = True

    @property
    def width(self) -> float:
        return max(self.paper.millimetres) if self.is_landscape else self.paper.width_millimetres

    @property
    def height(self) -> float:
        return min(self.paper.millimetres) if self.is_landscape else self.paper.height_millimetres

    @property
    def text_width(self) -> float:
        return self.width - self.left - self.right

    @property
    def body(self) -> Body:
        return Body(self.top * POINTS_PER_MILLIMETRE, (self.height - self.bottom) * POINTS_PER_MILLIMETRE)

    def with_margins(self, millimetres: float) -> Page:
        return replace(self, top=millimetres, right=millimetres, bottom=millimetres, left=millimetres)

    @property
    def bands(self) -> dict[str, float]:
        return {"top": min(WIDTHS.band, self.top / 2), "bottom": min(WIDTHS.band, self.bottom / 2)}

    def of_a_sheet(self) -> Page:
        return replace(self.with_margins(SHEET_MARGIN), bottom=SHEET_FOOT)


@dataclass(frozen=True)
class Design:
    look: Look
    page: Page = Page()
    is_east_asian: bool = True
    hangs_from_headings: bool = True
    body_size: float | None = None
    rhythm: Rhythm = field(default_factory=Rhythm)

    def at(self, rhythm: Rhythm) -> Design:
        return replace(self, rhythm=rhythm)

    @property
    def language(self) -> str:
        return "ko-KR" if self.is_east_asian else "en-US"

    @cached_property
    def sizes(self) -> PrintSizes:
        given = asdict(self.look.print_sizes)
        factor = self.rhythm.type * ((self.body_size or given["body"]) / given["body"])
        return PrintSizes(**{name: round(size * factor * 2) / 2 for name, size in given.items()})

    @cached_property
    def spaces(self) -> Spaces:
        return SPACES.scaled(DENSITY_SPACES[self.look.seeds.density] * self.rhythm.space)

    @property
    def leading(self) -> float:
        return (EAST_ASIAN_LEADING if self.is_east_asian else LATIN_LEADING) * DENSITY_LEADINGS[self.look.seeds.density] * self.rhythm.leading

    @property
    def indent(self) -> float:
        density = self.look.seeds.density
        hangs = self.hangs_from_headings and density != COMPACT and (not self.is_east_asian or density == AIRY)
        return HANGING_INDENT if hangs and self.page.text_width - HANGING_INDENT >= HANGING_MEASURE_MINIMUM else 0.0

    @property
    def item_width(self) -> float:
        return WIDTHS.item * max(1.0, self.sizes.body / PrintSizes.body)

    @property
    def writing_row(self) -> float:
        return min(WRITING_ROW, max(WRITING_ROW_MINIMUM, WRITING_ROW * self.rhythm.space))

    @property
    def writing_rows_on_a_page(self) -> int:
        return int((self.page.height - self.page.top - self.page.bottom) / self.writing_row) - ROWS_LEFT_FOR_A_HEADING

    @property
    def inside_writing_row(self) -> float:
        cell = VOICES["cell"]
        return (self.writing_row - self.voice_size(cell) * self.voice_leading(cell) / POINTS_PER_MILLIMETRE) / 2

    @property
    def colors(self) -> dict[str, str]:
        return self.look.print

    def voice_size(self, voice: Voice) -> float:
        return getattr(self.sizes, voice.size)

    def voice_leading(self, voice: Voice) -> float:
        return self.leading if voice.leading == BODY else getattr(LEADINGS, voice.leading)

    def voice_family(self, voice: Voice) -> str:
        return default_family(MONOSPACE).name if voice.family == CODE else getattr(self.look.seeds, voice.family)

    def voice_weight(self, voice: Voice) -> int:
        return {REGULAR: REGULAR_WEIGHT, BOLD: BOLD_WEIGHT, DISPLAY: self.look.display_weight, FIGURES: self.look.figure_weight}[voice.weight]

    def voice_tracking(self, voice: Voice) -> float:
        return getattr(TRACKINGS, voice.tracking) if voice.tracking else 0.0

    def is_set_in_capitals(self, voice: Voice) -> bool:
        return voice.is_capital and not self.is_east_asian

    def text_width(self, voice: Voice, text: str) -> float:
        text = text.upper() if self.is_set_in_capitals(voice) else text
        size = self.voice_size(voice)
        face = FontFace(str(resolved_face(self.voice_family(voice), self.voice_weight(voice)).path), 0, "", False)
        return text_width_points(face, text, size) + self.voice_tracking(voice) * size * len(text)

    def stylesheet(self) -> str:
        return "\n".join([rule(":root", self.declarations()), *(self.voice_rule(name, voice) for name, voice in VOICES.items())])

    def voice_rule(self, name: str, voice: Voice) -> str:
        declarations = {
            "font-family": f"'{self.voice_family(voice)}'",
            "font-size": f"var(--size-{voice.size})",
            "font-weight": self.voice_weight(voice),
            "line-height": f"var(--leading-{voice.leading})",
            "color": f"var(--{voice.color})",
            "letter-spacing": f"{self.voice_tracking(voice):g}em",
            "text-transform": "uppercase" if self.is_set_in_capitals(voice) else "none",
        }
        return f".{name} {{ {' '.join(f'{property}: {value};' for property, value in declarations.items())} }}"

    @property
    def figure_color(self) -> str:
        return "accent" if self.colors["accent"] == self.colors["accent-large"] else "accent-text"

    def declarations(self) -> dict[str, str]:
        measures = {
            **length_declarations("width", asdict(WIDTHS) | {"item": self.item_width}, "mm"),
            **length_declarations("inside", {name.removeprefix("inside_"): value for name, value in asdict(self.spaces).items() if name.startswith("inside_")}, "mm"),
            **length_declarations("inside", {"writing_row": self.inside_writing_row}, "mm"),
            **length_declarations("leading", asdict(LEADINGS), ""),
            **length_declarations("rule", asdict(RULES), "pt"),
        }
        return print_declarations(self.look) | size_declarations(self.sizes, "pt") | measures | {"leading-body": f"{self.leading:.3f}", "indent": f"{self.indent:g}mm", "writing-row": f"{self.writing_row:.4g}mm"}


def length_declarations(prefix: str, lengths: dict[str, float], unit: str) -> dict[str, str]:
    return {f"{prefix}-{name.replace('_', '-')}": f"{value:.4g}{unit}" for name, value in lengths.items()}


def is_east_asian_text(text: str) -> bool:
    letters = [character for character in text if character.isalpha()]
    return not letters or sum(map(is_east_asian, letters)) >= len(letters) * EAST_ASIAN_SHARE
