from __future__ import annotations

import functools
import json
from pathlib import Path

from fonts.registry import shipped_family


DIGITS = "0123456789,.:"
LARGE_WEIGHTS = (600, 700, 800, 900)


def digit_sides(family_name: str) -> dict[str, dict[str, tuple[float, float]]]:
    family = shipped_family(family_name)
    return {str(weight): face_sides(family.path(family.face(weight))) for weight in LARGE_WEIGHTS} if family else {}


@functools.lru_cache(maxsize=None)
def face_sides(path: Path) -> dict[str, tuple[float, float]]:
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTFont

    with TTFont(path) as font:
        glyphs, names, size = font.getGlyphSet(), font.getBestCmap(), font["head"].unitsPerEm
        found = {}
        for digit in DIGITS:
            glyph, pen = glyphs[names[ord(digit)]], BoundsPen(glyphs)
            glyph.draw(pen)
            left, _, right, _ = pen.bounds
            found[digit] = (round(left / size, 4), round((glyph.width - right) / size, 4))
        return found


def digit_script(family_names: tuple[str, ...]) -> str:
    return f"window.deckKitDigits = {json.dumps({name: digit_sides(name) for name in family_names})};\n"
