from __future__ import annotations

from dataclasses import dataclass, replace
import functools
import itertools
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import ImageFont

from fonts.font_files import mapped_code_points
from fonts.registry import BOLD_WEIGHT, REGULAR_WEIGHT, ResolvedFace, resolved_face, width_matched_face
from fonts.type_setting import UNKERNED, TypeSetting
from core.text_script import NO_BREAK_SPACE, has_east_asian, is_breaking_space, is_ideograph


MEASURE_SIZE = 200


@dataclass(frozen=True)
class FontFace:
    path: str
    index: int
    family: str
    substituted: bool
    bold: bool = False
    behind: FontFace | None = None

    @property
    def drawers(self) -> tuple[FontFace, ...]:
        return (self, self.behind) if self.behind is not None else (self,)

    @property
    def css_families(self) -> str:
        return ", ".join(f"'{drawer.family}'" for drawer in self.drawers)


@functools.lru_cache(maxsize=None)
def font_face(family: str, bold: bool) -> FontFace:
    weight = BOLD_WEIGHT if bold else REGULAR_WEIGHT
    shipped, matched = face_of(resolved_face(family, weight), bold), width_matched_face(family, weight)
    return shipped if matched is None else replace(face_of(matched, bold), behind=shipped)


def face_of(resolved: ResolvedFace, bold: bool) -> FontFace:
    return FontFace(str(resolved.path), 0, resolved.typeface, resolved.is_substitute, bold)


def is_width_matched(face: FontFace) -> bool:
    return face.behind is not None and not face.substituted


@functools.lru_cache(maxsize=None)
def loaded_font(path: str, index: int):
    return ImageFont.truetype(path, MEASURE_SIZE, index=index)


def drawn_runs(face: FontFace, text: str) -> list[tuple[FontFace, str]]:
    if face.behind is None:
        return [(face, text)]
    covered = mapped_code_points(Path(face.path))
    runs = itertools.groupby(text, key=lambda character: ord(character) in covered or character == NO_BREAK_SPACE)
    return [(face if is_covered else face.behind, "".join(characters)) for is_covered, characters in runs]


def text_width_points(face: FontFace, text: str, size: float, setting: TypeSetting = UNKERNED) -> float:
    return sum(loaded_font(drawer.path, drawer.index).getlength(run, features=setting.shaping_features) for drawer, run in drawn_runs(face, text)) * size / MEASURE_SIZE


def line_height_points(face: FontFace, size: float, text: str = "") -> float:
    drawers = [drawer for drawer, _ in drawn_runs(face, text)] or [face]
    return size * max(line_height_ratio(drawer.path, drawer.index) for drawer in drawers)


@functools.lru_cache(maxsize=None)
def line_height_ratio(path: str, index: int) -> float:
    with TTFont(path, fontNumber=index, lazy=True) as font:
        units, header, metrics = font["head"].unitsPerEm, font["hhea"], font.get("OS/2")
    own_height = header.ascent - header.descent
    if metrics is None or metrics.usWinAscent + metrics.usWinDescent <= 0:
        return (own_height + header.lineGap) / units
    line_box = metrics.usWinAscent + metrics.usWinDescent
    # OpenType "Recommendations for OpenType Fonts", Baseline to Baseline Distances: MAX(0, LineGap - (usWin height - hhea height))
    external_leading = max(0, header.lineGap - (line_box - own_height))
    return (line_box + external_leading) / units


@functools.lru_cache(maxsize=None)
def baseline_lift_ratio(path: str, index: int) -> float:
    with TTFont(path, fontNumber=index, lazy=True) as font:
        return (font["hhea"].ascent + font["hhea"].descent) / 2 / font["head"].unitsPerEm


def baseline_lift_points(face: FontFace, size: float, text: str = "") -> float:
    drawers = [drawer for drawer, _ in drawn_runs(face, text)] or [face]
    return size * max(baseline_lift_ratio(drawer.path, drawer.index) for drawer in drawers)


@functools.lru_cache(maxsize=None)
def ink_reach_ratios(path: str, index: int, text: str) -> tuple[float, float]:
    _, top, _, bottom = loaded_font(path, index).getbbox(text, anchor="ls")
    return -top / MEASURE_SIZE, bottom / MEASURE_SIZE


def ink_reach_points(face: FontFace, size: float, text: str) -> tuple[float, float]:
    reaches = [ink_reach_ratios(drawer.path, drawer.index, run) for drawer, run in drawn_runs(face, text) if run.strip()] or [(0.0, 0.0)]
    return size * max(above for above, _ in reaches), size * max(below for _, below in reaches)


def split_breakable(text: str) -> list[str]:
    pieces, current = [], ""
    for character in text:
        if is_breaking_space(character) or is_ideograph(character):
            if current:
                pieces.append(current)
            pieces.append(character)
            current = ""
            continue
        if current and has_east_asian(current) != has_east_asian(character):
            pieces.append(current)
            current = ""
        current += character
    if current:
        pieces.append(current)
    return pieces
