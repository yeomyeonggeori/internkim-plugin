from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from core.css_color import contrast_ratio, hex_oklch, oklch_hex, relative_luminance
from core.office_result import ERROR, Issue, IssueKind
from core.office_schema import Choice, Field, HexColor, Record, Text
from fonts.registry import shipped_family


INK_CONTRAST = 7.0
ACCENT_CONTRAST = 3.0
NEAREST_ACCENT_DISTANCE = 0.08
LIGHTEST_DARK_PAPER = 0.3
DARKEST_LIGHT_PAPER = 0.95
DARK_PAPER_CHROMA = 0.06
LIGHT_PAPER_CHROMA = {"quiet": 0.025, "firm": 0.045, "loud": 0.08}
COLOR_FIELDS = ("paper", "ink", "accent", "support")
FAMILY_FIELDS = ("display", "text", "figures")
CONTRASTS = ("quiet", "firm", "loud")
CORNERS = ("square", "soft", "round")
GROUPINGS = ("rule", "tint", "block")
DENSITIES = ("airy", "regular", "compact")
REGULAR_READING, LARGE_READING = "regular", "large"
READINGS = (REGULAR_READING, LARGE_READING)
AT_A_DESK, IN_A_ROOM, FROM_AFAR, ON_A_LOOP = "desk", "room", "far", "loop"
SHOWINGS = (AT_A_DESK, IN_A_ROOM, FROM_AFAR, ON_A_LOOP)

LOOK_SEEDS = Record("look", "what a file looks like, decided once from its subject; code derives every other color, size and space", (
    Field("subject", Text(non_empty=True), "three things a person in this subject's world sees every day, in a phrase each", required=True),
    Field("paper", HexColor(), "the page: a color of something the subject names, light or dark; code keeps its hue and sets it as pale or as deep as reading needs", required=True),
    Field("ink", HexColor(), "the text, reading on paper at 7:1", required=True),
    Field("accent", HexColor(), "the one color kept for what matters most", required=True),
    Field("support", HexColor(), "a second color for charts and inputs"),
    Field("display", Text(non_empty=True), "the family of titles and large figures", required=True),
    Field("text", Text(non_empty=True), "the family of everything else", required=True),
    Field("figures", Text(non_empty=True), "the family of large figures, only when they should differ from titles"),
    Field("contrast", Choice(CONTRASTS), "how far titles and figures stand from body text: quiet for reading, loud for a room", required=True),
    Field("corner", Choice(CORNERS), "the corners of panels and bars", required=True),
    Field("grouping", Choice(GROUPINGS), "what holds parts together: hairline rules, tinted panels or inverted blocks", required=True),
    Field("density", Choice(DENSITIES), "how open a printed document is set", required=True),
    Field("reading", Choice(READINGS), "the size of a printed document's text: large only for readers who see poorly, as many old people do, or who read it off a wall; readers who are busy, new to the subject or to be spared effort get regular"),
    Field("shown", Choice(SHOWINGS), "how a deck is read: desk by one person with nobody speaking, room on a screen while someone speaks, loop in passing on a screen that runs by itself"),
))

LOOK_INVALID = IssueKind("LOOK_INVALID", ERROR, "the look is not one the skill can read", "write the look file as office guide look shows, colors as #RRGGBB and the other fields with the words listed")
LOOK_UNREADABLE = IssueKind("LOOK_UNREADABLE", ERROR, "two colors of the look cannot be read against each other", "darken or lighten one of the two until the contrast reaches the ratio the message names")
LOOK_FAMILY_UNKNOWN = IssueKind("LOOK_FAMILY_UNKNOWN", ERROR, "the look names a font family the skill does not have", "choose a family office guide look lists, or one the person asked for by name")
LOOK_ISSUE_KINDS = (LOOK_INVALID, LOOK_UNREADABLE, LOOK_FAMILY_UNKNOWN)


@dataclass(frozen=True)
class Seeds:
    subject: str
    paper: str
    ink: str
    accent: str
    support: str
    display: str
    text: str
    figures: str
    contrast: str
    corner: str
    grouping: str
    density: str
    reading: str = REGULAR_READING
    shown: str = ""

    def to_json(self) -> dict[str, str]:
        written = {name: f"#{getattr(self, name)}" if name in COLOR_FIELDS and getattr(self, name) else getattr(self, name) for name in self.__dataclass_fields__}
        implied = {"figures": self.display, "reading": REGULAR_READING}
        return {name: value for name, value in written.items() if value and value != implied.get(name)}


def read_seeds(path: Path, known_families: tuple[str, ...] = ()) -> tuple[Seeds | None, list[Issue]]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return None, [LOOK_INVALID.issue(f"{path.name}: line {error.lineno} is not JSON ({error.msg})", path.name)]
    return seeds_of(document, path.name, known_families)


def seeds_of(document: object, name: str, known_families: tuple[str, ...] = ()) -> tuple[Seeds | None, list[Issue]]:
    problems = LOOK_SEEDS.problems(document, name)
    if problems:
        return None, problems
    values = {field: str(document.get(field) or "").strip() for field in Seeds.__dataclass_fields__}
    colors = {field: values[field].lstrip("#").upper() for field in COLOR_FIELDS}
    colors["paper"] = rested_paper(colors["paper"], colors["ink"], values["contrast"])
    seeds = Seeds(**{**values, **colors, "figures": values["figures"] or values["display"], "reading": values["reading"] or REGULAR_READING})
    problems = [*family_problems(seeds, name, known_families), *contrast_problems(seeds, name)]
    return (None, problems) if problems else (seeds, [])


def rested_paper(paper: str, ink: str, contrast: str) -> str:
    lightness, chroma, hue = hex_oklch(paper)
    is_dark = relative_luminance(paper) < relative_luminance(ink)
    rested_lightness = min(lightness, LIGHTEST_DARK_PAPER) if is_dark else max(lightness, DARKEST_LIGHT_PAPER)
    rested_chroma = min(chroma, DARK_PAPER_CHROMA if is_dark else LIGHT_PAPER_CHROMA[contrast])
    return paper if (rested_lightness, rested_chroma) == (lightness, chroma) else oklch_hex(rested_lightness, rested_chroma, hue).lstrip("#").upper()


def family_problems(seeds: Seeds, name: str, known_families: tuple[str, ...]) -> list[Issue]:
    return [
        LOOK_FAMILY_UNKNOWN.issue(f"{name}: {field} is {getattr(seeds, field)!r}", f"{name}.{field}")
        for field in FAMILY_FIELDS
        if shipped_family(getattr(seeds, field)) is None and getattr(seeds, field) not in known_families
    ]


def contrast_problems(seeds: Seeds, name: str) -> list[Issue]:
    pairs = (("ink", "paper", INK_CONTRAST), ("accent", "paper", ACCENT_CONTRAST))
    unreadable = [
        LOOK_UNREADABLE.issue(f"{name}: {first} on {second} is {contrast_ratio(getattr(seeds, first), getattr(seeds, second)):.1f}:1; it needs {minimum:g}:1", f"{name}.{first}")
        for first, second, minimum in pairs
        if contrast_ratio(getattr(seeds, first), getattr(seeds, second)) < minimum
    ]
    if unreadable or color_distance(seeds.accent, seeds.ink) >= NEAREST_ACCENT_DISTANCE:
        return unreadable
    return [LOOK_UNREADABLE.issue(f"{name}: accent and ink are nearly the same color, so nothing stands out", f"{name}.accent", "choose an accent a reader tells from the text at a glance")]


def color_distance(first: str, second: str) -> float:
    (first_lightness, first_chroma, _), (second_lightness, second_chroma, _) = hex_oklch(first), hex_oklch(second)
    return abs(first_lightness - second_lightness) + abs(first_chroma - second_chroma)
