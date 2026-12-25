from __future__ import annotations

from dataclasses import dataclass
import re

from core.office_result import OfficeFailure
from core.page_sizes import DEFAULT_PAPER, PAPERS, PAPER_NAMES, Paper
from core.units import CSS_PIXELS_PER_INCH, MILLIMETRES_PER_INCH, PIXELS_PER_CENTIMETRE, PIXELS_PER_POINT
from page.page_definitions import PAGE_SIZE_UNKNOWN


CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
PAGE_RULE = re.compile(r"@page\b[^{]*\{((?:[^{}]|\{[^{}]*\})*)\}", re.IGNORECASE)
MARGIN_BOX = re.compile(r"@[\w-]+\s*\{[^{}]*\}")
LENGTH = re.compile(r"(\d*\.?\d+)(mm|cm|in|pt|px)")
PIXELS_PER_UNIT = {"mm": PIXELS_PER_CENTIMETRE / 10, "cm": PIXELS_PER_CENTIMETRE, "in": CSS_PIXELS_PER_INCH, "pt": PIXELS_PER_POINT, "px": 1}
PORTRAIT = "portrait"
LANDSCAPE = "landscape"
AUTOMATIC = "auto"


@dataclass(frozen=True)
class Sheet:
    width: float
    height: float
    paper: str | None = None

    @property
    def viewport(self) -> tuple[float, float]:
        return self.width, self.height

    @property
    def millimetres(self) -> tuple[float, float]:
        return tuple(round(side * MILLIMETRES_PER_INCH / CSS_PIXELS_PER_INCH, 1) for side in self.viewport)

    @property
    def label(self) -> str:
        width, height = self.millimetres
        size = f"{width:g} x {height:g} mm"
        return f"{self.paper} {LANDSCAPE if self.width > self.height else PORTRAIT} ({size})" if self.paper else size

    def turned(self, orientation: str | None) -> "Sheet":
        is_turned = orientation == LANDSCAPE and self.width < self.height or orientation == PORTRAIT and self.width > self.height
        return Sheet(self.height, self.width, self.paper) if is_turned else self


def length_in_pixels(text: str) -> float | None:
    length = LENGTH.fullmatch(text.casefold())
    return float(length.group(1)) * PIXELS_PER_UNIT[length.group(2)] if length else None


def page_declarations(stylesheet: str) -> dict[str, str]:
    bodies = PAGE_RULE.findall(CSS_COMMENT.sub("", stylesheet))
    declarations = [declaration.partition(":") for body in bodies for declaration in MARGIN_BOX.sub("", body).split(";")]
    return {name.strip().casefold(): value.replace("!important", "").strip() for name, _, value in declarations if value.strip()}


def paper_sheet(paper: Paper) -> Sheet:
    return Sheet(paper.exact_pixels["width"], paper.exact_pixels["height"], paper.name)


def sheet_of(size: str | None) -> Sheet:
    words = (size or AUTOMATIC).casefold().split()
    orientation = next((word for word in words if word in (PORTRAIT, LANDSCAPE)), None)
    named = [word for word in words if word not in (PORTRAIT, LANDSCAPE, AUTOMATIC)]
    lengths = [length_in_pixels(word) for word in named]
    if not named:
        return paper_sheet(DEFAULT_PAPER).turned(orientation)
    if len(named) <= 2 and all(lengths):
        return Sheet(lengths[0], lengths[-1]).turned(orientation)
    paper = next((paper for paper in PAPERS if [paper.name.casefold()] == named), None)
    if paper is None:
        raise OfficeFailure(PAGE_SIZE_UNKNOWN.issue(f"@page size is {size!r}, which is neither {', '.join(PAPER_NAMES)} nor two lengths", "@page"))
    return paper_sheet(paper).turned(orientation)
