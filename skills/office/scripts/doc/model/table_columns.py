from __future__ import annotations

import re

from core.figure_phrase import FigurePhrase, figure_phrase
from schemas.text_blanks import display_width


ASIDE = re.compile(r"\s*\([^()]*\)$")
EMPHASIS_MARKS = "*`"
NO_VALUE = frozenset(("", "-", "–", "—"))
UNIT_WIDTH_MAXIMUM = 12


def plain(cell: str) -> str:
    return "".join(character for character in cell if character not in EMPHASIS_MARKS).strip()


def cell_figure(cell: str) -> FigurePhrase | None:
    phrase = figure_phrase(plain(cell))
    is_figure = not phrase.qualifier and phrase.amount is not None and display_width(ASIDE.sub("", phrase.unit).strip()) <= UNIT_WIDTH_MAXIMUM
    return phrase if is_figure else None


def with_figures_aligned(rows: list[list[str]], alignments: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(alignment or ("right" if index and holds_figures(rows[1:], index) else "") for index, alignment in enumerate(alignments))


def holds_figures(rows: list[list[str]], index: int) -> bool:
    cells = [row[index] for row in rows if index < len(row) and plain(row[index]) not in NO_VALUE]
    return bool(cells) and all(cell_figure(cell) for cell in cells)
