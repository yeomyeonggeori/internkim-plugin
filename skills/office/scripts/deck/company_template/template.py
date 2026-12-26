from __future__ import annotations

import base64
from dataclasses import dataclass, field
from pathlib import Path

from core.office_result import ERROR, WARNING, IssueKind
from core.units import EMU_PER_POINT
from deck.page_frame import PAGE_HEIGHT, PageFrame, PixelBox
from fonts.registry import BOLD_WEIGHT, REGULAR_WEIGHT, ResolvedFace, resolved_face
from look.seeds import Seeds


COVER, STATEMENT, PAGE = "cover", "statement", "page"
ANCHORS = {"t": "flex-start", "ctr": "center", "b": "flex-end"}
ALIGNMENTS = {"ctr": "center", "r": "right"}

TEMPLATE_WITHOUT_FRAME = IssueKind(
    "TEMPLATE_WITHOUT_FRAME", ERROR, "the template has no layout with a title and room under it, so its master cannot carry a deck",
    "delete template.pptx from the deck's folder, build the deck in the skill's own look, and tell the person why",
)
TEMPLATE_SIDE_EMPTY = IssueKind(
    "TEMPLATE_SIDE_EMPTY", WARNING, "the template's layouts leave one side of every slide empty, as when a file made for 4:3 was widened",
    "deliver the deck, and tell the person that the template's layouts need to be stretched to its slide",
)


@dataclass(frozen=True)
class SlideMeasure:
    width: int
    height: int

    @property
    def pixels_per_emu(self) -> float:
        return PAGE_HEIGHT / self.height

    @property
    def pixels_wide(self) -> int:
        return round(self.width * self.pixels_per_emu)

    def pixels(self, emu: float) -> float:
        return round(emu * self.pixels_per_emu, 1)

    def points(self, pixels: float) -> float:
        return pixels / self.pixels_per_emu / EMU_PER_POINT


@dataclass(frozen=True)
class TextPlace:
    box: PixelBox
    insets: tuple[float, float, float, float]
    anchor: str
    alignment: str
    points: float
    size: float
    is_bold: bool
    color: str
    line_height: float
    font: str
    element: object = field(repr=False, compare=False)
    context: object = field(repr=False, compare=False)

    @property
    def face(self) -> ResolvedFace:
        return resolved_face(self.font, BOLD_WEIGHT if self.is_bold else REGULAR_WEIGHT)

    @property
    def inner(self) -> PixelBox:
        above, after, below, before = self.insets
        return PixelBox(self.box.left + before, self.box.top + above, self.box.width - before - after, self.box.height - above - below)

    @property
    def declarations(self) -> dict[str, str]:
        placed = {side: f"{getattr(self.box, side):g}px" for side in ("left", "top", "width", "height")}
        return placed | {
            "padding": " ".join(f"{inset:g}px" for inset in self.insets),
            "justify-content": ANCHORS.get(self.anchor, "flex-start"),
            "text-align": ALIGNMENTS.get(self.alignment, "left"),
            "font-family": f"'{self.face.family.name}'",
            "font-size": f"{self.size:g}px",
            "font-weight": str(BOLD_WEIGHT if self.is_bold else REGULAR_WEIGHT),
            "line-height": f"{self.line_height:.3f}",
            "color": self.color,
        }


@dataclass(frozen=True)
class TemplatePage:
    layout_part: str
    title: TextPlace
    said: TextPlace | None = None
    number: TextPlace | None = None
    footer: TextPlace | None = None
    footer_text: str = ""

    @property
    def places(self) -> dict[str, TextPlace]:
        placed = {"title": self.title, "said": self.said, "number": self.number, "footer": self.footer}
        return {name: place for name, place in placed.items() if place is not None}


@dataclass(frozen=True)
class Template:
    path: Path
    measure: SlideMeasure
    pages: dict[str, TemplatePage]
    grounds: dict[str, bytes]
    frame: PageFrame
    seeds: Seeds
    scheme_names: dict[str, str]
    widening: float

    @property
    def page(self) -> TemplatePage:
        return self.pages[PAGE]

    @property
    def ground_uris(self) -> dict[str, str]:
        return {name: f"data:image/png;base64,{base64.b64encode(ground).decode('ascii')}" for name, ground in self.grounds.items()}

    def page_name(self, arrangement: str, holds_more: bool) -> str:
        return arrangement if arrangement in self.pages and not (holds_more and arrangement == STATEMENT) else PAGE

    def share_that_fits(self, place: TextPlace, texts: tuple[str, ...]) -> float:
        from deck.company_template.places import fitted_share

        return fitted_share(place, texts, self.measure, self.widening)
