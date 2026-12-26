from __future__ import annotations

import io
import json
import math
from pathlib import Path
import sys

from fontTools.misc.transform import Identity
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

from fonts.docx_embedding import subset_data

SLANT_DEGREES = 14
SLANT = Identity.skew(math.radians(SLANT_DEGREES))
WEIGHT_AXIS = "wght"


def write_slanted_face(source: Path, weight: int, characters: str, target: Path) -> None:
    font = at_weight(TTFont(io.BytesIO(subset_data(source, characters))), weight)
    outlines = slanted_outlines(font)
    draw = draw_truetype if "glyf" in font else draw_postscript
    draw(font, outlines)
    font["post"].italicAngle = -SLANT_DEGREES
    font.save(target)


def at_weight(font: TTFont, weight: int) -> TTFont:
    if "fvar" not in font:
        return font
    axes = font["fvar"].axes
    places = {axis.axisTag: min(max(weight, axis.minValue), axis.maxValue) if axis.axisTag == WEIGHT_AXIS else axis.defaultValue for axis in axes}
    return instancer.instantiateVariableFont(font, places)


def slanted_outlines(font: TTFont) -> dict[str, DecomposingRecordingPen]:
    glyphs = font.getGlyphSet()
    outlines = {name: DecomposingRecordingPen(glyphs) for name in font.getGlyphOrder()}
    for name, outline in outlines.items():
        glyphs[name].draw(TransformPen(outline, SLANT))
    return outlines


def draw_truetype(font: TTFont, outlines: dict[str, DecomposingRecordingPen]) -> None:
    for name, outline in outlines.items():
        pen = TTGlyphPen(None)
        outline.replay(pen)
        glyph = pen.glyph()
        glyph.recalcBounds(font["glyf"])
        font["glyf"][name] = glyph
        font["hmtx"][name] = font["hmtx"][name][0], getattr(glyph, "xMin", 0)


def draw_postscript(font: TTFont, outlines: dict[str, DecomposingRecordingPen]) -> None:
    drawings = font["CFF "].cff.topDictIndex[0].CharStrings
    for name, outline in outlines.items():
        pen = T2CharStringPen(font["hmtx"][name][0], None)
        outline.replay(pen)
        drawings[name] = pen.getCharString(drawings[name].private, drawings[name].globalSubrs)


if __name__ == "__main__":
    for face in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")):
        write_slanted_face(Path(face["source"]), face["weight"], face["characters"], Path(face["target"]))
