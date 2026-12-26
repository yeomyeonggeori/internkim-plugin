from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
import html
import re

from core.office_theme import THEME_SLOTS
from deck.company_template.template import Template
from deck.deck_look import DeckLook
from deck.pptx_export.canvas import PRESENTATION_HEIGHT_EMU, PRESENTATION_WIDTH_EMU
from fonts.pptx_embedding import RunFont, run_font
from fonts.registry import REGULAR_WEIGHT
from look.derive import TITLE_WEIGHT, SlideSizes
from look.theme_part import theme_xml


SCHEME_NAMES = {"lt1": "bg1", "dk1": "tx1", "lt2": "bg2", "dk2": "tx2"}
REFERENCE_ORDER = ("lt1", "dk1", *(slot for slot in THEME_SLOTS if slot not in ("lt1", "dk1")))
LITERAL_COLOR = re.compile(r'<a:srgbClr val="([0-9A-F]{6})">(.*?)</a:srgbClr>')
LITERAL_FACES = re.compile(r'<a:latin typeface="([^"]*)"/><a:ea typeface="([^"]*)"/><a:cs typeface="[^"]*"/>')
MAJOR, MINOR = "mj", "mn"


@dataclass(frozen=True)
class DeckTheme:
    title: str
    part: bytes
    colors: dict[str, str]
    major: RunFont
    minor: RunFont
    sizes: SlideSizes
    canvas: tuple[int, int] = (PRESENTATION_WIDTH_EMU, PRESENTATION_HEIGHT_EMU)
    template: Template | None = None
    has_foot: bool = True

    @cached_property
    def scheme_names(self) -> dict[str, str]:
        if self.template:
            return self.template.scheme_names
        named: dict[str, str] = {}
        for slot in REFERENCE_ORDER:
            named.setdefault(self.colors[slot], SCHEME_NAMES.get(slot, slot))
        return named

    def referenced(self, xml: str, is_title: bool = False) -> str:
        xml = LITERAL_COLOR.sub(self.color_reference, xml)
        fonts = ((MAJOR, self.major), (MINOR, self.minor)) if is_title else ((MINOR, self.minor), (MAJOR, self.major))
        return LITERAL_FACES.sub(lambda match: face_reference(match, fonts), xml)

    def color_reference(self, match: re.Match) -> str:
        name = self.scheme_names.get(match.group(1))
        return f'<a:schemeClr val="{name}">{match.group(2)}</a:schemeClr>' if name else match.group(0)


def face_reference(match: re.Match, fonts: tuple[tuple[str, RunFont], ...]) -> str:
    written = (html.unescape(match.group(1)), html.unescape(match.group(2)))
    role = next((role for role, font in fonts if written == (font.latin, font.east_asian)), None)
    return f'<a:latin typeface="+{role}-lt"/><a:ea typeface="+{role}-ea"/><a:cs typeface="+{role}-cs"/>' if role else match.group(0)


def deck_theme(look: DeckLook, title: str) -> DeckTheme:
    major, minor = run_font(look.seeds.display, TITLE_WEIGHT), run_font(look.seeds.text, REGULAR_WEIGHT)
    theme = DeckTheme(title, theme_xml(look, look.screen, major.latin, minor.latin), look.theme_colors(look.screen), major, minor, look.slide_sizes, has_foot=not look.is_read_from_afar)
    return replace(theme, canvas=(look.template.measure.width, look.template.measure.height), template=look.template) if look.template else theme
