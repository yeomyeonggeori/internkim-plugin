from __future__ import annotations

from openpyxl.styles import Alignment, Border, Color, Font, NamedStyle, PatternFill, Side

from core.css_color import contrast_ratio
from core.office_theme import THEME_SLOTS
from look.derive import THEME_COLORS, Look
from look.palette import FILLED_CONTRAST, READING_CONTRAST
from sheet.declared.theme import OFFICE_FAMILY, SWISS, stand_in_kind, title_family
from sheet.preview.colors import tinted


TITLE = "Title"
HEADING = "Heading 2"
NOTE = "Explanatory Text"
FIGURE = "Key Figure"
FIGURE_NOTE = "Key Figure Note"
HEADER = "Column Header"
LINE = "Row"
DETAIL = "Detail"
SUBTOTAL = "Subtotal"
TOTAL = "Total"
INPUT = "Input"
# ECMA-376 Part 1, 18.8.7 cellStyle and Annex G.2: the ids of the built-in cell styles
BUILTIN_IDS = {TITLE: 15, HEADING: 17, INPUT: 20, TOTAL: 25, NOTE: 53}
ROW_POINTS = 20
BODY_POINTS = 11
HEADER_POINTS = 9
NOTE_POINTS = 9.5
FIGURE_POINTS = 16
HEADING_POINTS = 12.5
SCREEN_TITLE_SHARE = 0.65
TINT_STEPS = 20
PALEST_TINT_STEP = 19
STRONGEST_TINT_STEP = 16
SLOT_OF = {name: slot for slot, name in reversed(THEME_COLORS.items())}


class BuiltinStyle(NamedStyle):
    def as_name(self):
        reference = super().as_name()
        reference.customBuiltin = self.builtinId is not None
        return reference


def painted(name: str, tint: float = 0.0) -> Color:
    return Color(theme=THEME_SLOTS.index(SLOT_OF[name]), tint=tint)


def rule(name: str, weight: str = "thin") -> Side:
    return Side(style=weight, color=painted(name))


def ruled(bottom: Side, top: Side | None = None) -> Border:
    return Border(left=Side(), right=Side(), top=top or Side(), bottom=bottom, diagonal=Side())


def reading_tint(color: str, ground: str) -> float:
    steps = (step / TINT_STEPS for step in range(TINT_STEPS))
    return next((-step for step in steps if contrast_ratio(tinted(color, -step), ground) >= READING_CONTRAST), -1.0)


def ground_tint(color: str) -> float:
    steps = (step / TINT_STEPS for step in range(STRONGEST_TINT_STEP, PALEST_TINT_STEP))
    return next((step for step in steps if contrast_ratio(color, tinted(color, step)) >= FILLED_CONTRAST), PALEST_TINT_STEP / TINT_STEPS)


def workbook_styles(look: Look) -> list[NamedStyle]:
    lined = ruled(rule("line"))
    return [
        named(TITLE, display_text(look, round(look.print_sizes.title * SCREEN_TITLE_SHARE))),
        named(HEADING, display_text(look, HEADING_POINTS)),
        named(NOTE, text("muted", NOTE_POINTS)),
        named(FIGURE, figure_text(look, "ink")),
        named(FIGURE_NOTE, text("muted")),
        named(HEADER, text("muted", HEADER_POINTS, bold=True), ruled(rule("ink"))),
        named(LINE, text("ink"), lined),
        named(DETAIL, text("muted"), lined),
        named(SUBTOTAL, text("ink", bold=True), lined),
        named(TOTAL, text("ink", bold=True), ruled(rule("ink", "medium"), rule("ink"))),
        named(INPUT, text("support", tint=reading_tint(look.print["support"], look.print["support-tint"])), lined, open_fill()),
    ]


def named(name: str, font: Font, border: Border | None = None, fill: PatternFill | None = None) -> NamedStyle:
    return BuiltinStyle(name=name, font=font, border=border or ruled(Side()), fill=fill, alignment=Alignment(vertical="center"), builtinId=BUILTIN_IDS.get(name))


def open_fill() -> PatternFill:
    return PatternFill("solid", fgColor=painted("support-tint"))


def text(color: str, points: float = BODY_POINTS, bold: bool = False, tint: float = 0.0) -> Font:
    return Font(name=OFFICE_FAMILY, family=SWISS, scheme="minor", sz=points, bold=bold, color=painted(color, tint))


def display_text(look: Look, points: float, color: str = "ink") -> Font:
    family = title_family(look)
    return Font(name=family, family=stand_in_kind(family), scheme="major", sz=points, bold=True, color=painted(color))


def figure_text(look: Look, color: str) -> Font:
    if look.seeds.figures == look.seeds.display:
        return display_text(look, FIGURE_POINTS, color)
    return Font(name=look.seeds.figures, family=stand_in_kind(look.seeds.figures), sz=FIGURE_POINTS, bold=True, color=painted(color))


def dress(cell, style: str, horizontal: str = "left", number_format: str | None = None, indent: int = 0, wraps: bool = False) -> None:
    shown_as = number_format or cell.number_format
    cell.style = style
    cell.alignment = Alignment(horizontal=horizontal, vertical="center", indent=indent, wrap_text=wraps)
    cell.number_format = shown_as


def rule_off(cell) -> None:
    cell.border = ruled(rule("ink"))


def leave_open(cell) -> None:
    cell.fill = open_fill()


def mark_colors(look: Look) -> dict[str, object]:
    slot = SLOT_OF["negative"]
    return {"fontColor": slot, "fill": f"{slot} +{ground_tint(look.print['negative']):.0%}", "bold": True}