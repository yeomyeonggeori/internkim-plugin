from __future__ import annotations

from openpyxl.styles import Alignment, Border, Color, Font, NamedStyle, PatternFill, Side

from core.css_color import contrast_ratio, hex_oklch, tinted
from core.office_theme import THEME_SLOTS
from fonts.preview import DEFAULT_FAMILY
from fonts.registry import OFFICE_FAMILY, SERIF_BODY, shipped_family
from look.derive import Look
from look.palette import FILLED_CONTRAST, READING_CONTRAST
from look.theme_part import slot_of
from sheet.declared.vocabulary import PROBLEM


TITLE = "Title"
DOCUMENT_TITLE = "Document Title"
DOCUMENT_SENDER = "Document Sender"
FACT_NAME = "Fact Name"
FACT = "Fact"
LEADING_FACT = "Leading Fact"
DOCUMENT_HEADER = "Document Header"
GROUP = "Group"
GRAND_TOTAL = "Grand Total"
DOCUMENT_INPUT = "Document Input"
HEADING = "Heading 2"
NOTE = "Explanatory Text"
ANSWER = "Answer"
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
HEADING_POINTS = ANSWER_POINTS = 12.5
GRAND_TOTAL_POINTS = LEADING_FACT_POINTS = 12.5
SCREEN_TITLE_SHARE = 0.65
DOCUMENT_TITLE_SHARE = 0.85
TINT_STEPS = 20
PALEST_TINT_STEP = 19
STRONGEST_TINT_STEP = 16
NEUTRAL_TINT = 0.4
PALE_TINT = 0.88
WARNING_HUE_DEGREES = 25
DULLEST_WARNING_CHROMA = 0.08
GREYEST_INPUT_CHROMA = 0.05
# ECMA-376 Part 1, 18.8.18 family: how an application picks a stand-in for a font the computer does not have
ROMAN, SWISS = 1, 2


class BuiltinStyle(NamedStyle):
    def as_name(self):
        reference = super().as_name()
        reference.customBuiltin = self.builtinId is not None
        return reference


def painted(name: str, tint: float = 0.0) -> Color:
    return Color(theme=THEME_SLOTS.index(slot_of(name)), tint=tint)


def rule(name: str, weight: str = "thin") -> Side:
    return Side(style=weight, color=painted(name))


def ruled(bottom: Side, top: Side | None = None) -> Border:
    return Border(left=Side(), right=Side(), top=top or Side(), bottom=bottom, diagonal=Side())


def reading_tint(color: str, ground: str) -> float:
    steps = (step / TINT_STEPS for step in range(TINT_STEPS))
    return next((-step for step in steps if contrast_ratio(tinted(color, -step), ground) >= READING_CONTRAST), -1.0)


def ground_tint(text_color: str, fill_color: str) -> float:
    steps = (step / TINT_STEPS for step in range(STRONGEST_TINT_STEP, PALEST_TINT_STEP))
    return next((step for step in steps if contrast_ratio(text_color, tinted(fill_color, step)) >= FILLED_CONTRAST), PALEST_TINT_STEP / TINT_STEPS)


def workbook_styles(look: Look) -> list[NamedStyle]:
    lined = ruled(rule("line"))
    return [
        named(TITLE, display_text(look, round(look.print_sizes.title * SCREEN_TITLE_SHARE))),
        named(HEADING, display_text(look, HEADING_POINTS)),
        named(NOTE, text("muted", NOTE_POINTS)),
        named(ANSWER, text("ink", ANSWER_POINTS)),
        named(HEADER, text("accent-text", HEADER_POINTS, bold=True), ruled(rule("accent", "medium"))),
        named(LINE, text("ink"), lined),
        named(DETAIL, text("muted"), lined),
        named(SUBTOTAL, text("ink", bold=True), lined),
        named(TOTAL, text("ink", bold=True), ruled(rule("accent", "medium"), rule("ink"))),
        *document_styles(look, lined),
        input_style(look, lined),
    ]


def document_styles(look: Look, lined: Border) -> list[NamedStyle]:
    band, on_band = filled(painted("accent")), max(("paper", "ink"), key=lambda color: contrast_ratio(look.print[color], look.print["accent"]))
    return [
        named(DOCUMENT_TITLE, display_text(look, round(look.print_sizes.title * DOCUMENT_TITLE_SHARE)), ruled(rule("accent", "medium"))),
        named(DOCUMENT_SENDER, text("ink", LEADING_FACT_POINTS, bold=True), ruled(rule("accent", "medium"))),
        named(FACT_NAME, text("muted", HEADER_POINTS)),
        named(FACT, text("ink")),
        named(LEADING_FACT, text("accent-text", LEADING_FACT_POINTS, bold=True)),
        named(DOCUMENT_HEADER, text(on_band, HEADER_POINTS, bold=True), fill=band),
        named(GROUP, text("accent-text", bold=True), lined),
        named(GRAND_TOTAL, text(on_band, GRAND_TOTAL_POINTS, bold=True), fill=band),
        named(DOCUMENT_INPUT, document_input_text(look), lined),
    ]


def document_input_text(look: Look) -> Font:
    if not tells_an_input(look):
        return text(highlight_color(look))
    return text("support", tint=reading_tint(look.print["support"], look.print["paper"]))


def input_style(look: Look, border: Border) -> NamedStyle:
    if tells_an_input(look):
        return named(INPUT, text("support", tint=reading_tint(look.print["support"], look.print["support-tint"])), border, filled(painted("support-tint")))
    if highlight_color(look) == "ink":
        return named(INPUT, text("ink"), border, filled(painted("line", NEUTRAL_TINT)))
    return named(INPUT, text("accent-text"), border, filled(painted("accent", PALE_TINT)))


def tells_an_input(look: Look) -> bool:
    _, chroma, _ = hex_oklch(look.print["support"])
    return chroma >= GREYEST_INPUT_CHROMA and not reads_as_warning(look.print["support-text"], look.print["negative"])


def named(name: str, font: Font, border: Border | None = None, fill: PatternFill | None = None) -> NamedStyle:
    return BuiltinStyle(name=name, font=font, border=border or ruled(Side()), fill=fill, alignment=Alignment(vertical="center"), builtinId=BUILTIN_IDS.get(name))


def filled(color: Color) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def text(color: str, points: float = BODY_POINTS, bold: bool = False, tint: float = 0.0) -> Font:
    return Font(name=OFFICE_FAMILY, family=SWISS, scheme="minor", sz=points, bold=bold, color=painted(color, tint))


def title_family(look: Look) -> str:
    return look.seeds.display if look.seeds.display != DEFAULT_FAMILY else OFFICE_FAMILY


def stand_in_kind(family_name: str) -> int:
    family = shipped_family(family_name)
    return ROMAN if family is not None and family.role == SERIF_BODY else SWISS


def display_text(look: Look, points: float, color: str = "ink") -> Font:
    family = title_family(look)
    return Font(name=family, family=stand_in_kind(family), scheme="major", sz=points, bold=True, color=painted(color))


def dress(cell, style: str, horizontal: str = "left", number_format: str | None = None, indent: int = 0, wraps: bool = False, vertical: str = "center") -> None:
    shown_as = number_format or cell.number_format
    cell.style = style
    cell.alignment = Alignment(horizontal=horizontal, vertical=vertical, indent=indent, wrap_text=wraps)
    cell.number_format = shown_as


def rule_off(cell) -> None:
    cell.border = ruled(rule("ink"))


def set_apart(cell) -> None:
    cell.border = Border(left=Side(style="thick", color=painted("paper")))


def highlight_color(look: Look) -> str:
    return "ink" if reads_as_warning(look.print["accent-text"], look.print["negative"]) else "accent-text"


def reads_as_warning(color: str, warning: str) -> bool:
    (_, chroma, hue), (_, _, warning_hue) = hex_oklch(color), hex_oklch(warning)
    return chroma >= DULLEST_WARNING_CHROMA and abs((hue - warning_hue + 180) % 360 - 180) < WARNING_HUE_DEGREES


def mark_colors(look: Look, means: str) -> dict[str, object]:
    text_color = "negative" if means == PROBLEM else highlight_color(look)
    fill_color = {"negative": "negative", "accent-text": "accent", "ink": "line"}[text_color]
    tint = NEUTRAL_TINT if fill_color == "line" else ground_tint(look.print[text_color], look.print[fill_color])
    return {"fontColor": slot_of(text_color), "fill": f"{slot_of(fill_color)} +{tint:.0%}", "bold": True}
