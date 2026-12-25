from __future__ import annotations

import re

from core.currencies import WRITTEN_CURRENCIES
from schemas.text_blanks import display_width


FIGURE = re.compile(rf"[-+−]?\s*(?:{'|'.join(map(re.escape, WRITTEN_CURRENCIES))})?\s*\d[\d,]*(?:\.\d+)?(?P<unit>\D*)")
ASIDE = re.compile(r"\s*\([^()]*\)$")
EMPHASIS_MARKS = "*`"
NO_VALUE = frozenset(("", "-", "–", "—"))
UNIT_WIDTH_MAXIMUM = 12
UNBROKEN_CELL_WIDTH = 16
CELL_PADDING_WIDTH = 3


def plain(cell: str) -> str:
    return "".join(character for character in cell if character not in EMPHASIS_MARKS).strip()


def is_figure(cell: str) -> bool:
    match = FIGURE.fullmatch(ASIDE.sub("", plain(cell)))
    return match is not None and display_width(match["unit"].strip()) <= UNIT_WIDTH_MAXIMUM


def with_figures_aligned(rows: list[list[str]], alignments: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(alignment or ("right" if index and holds_figures(rows[1:], index) else "") for index, alignment in enumerate(alignments))


def holds_figures(rows: list[list[str]], index: int) -> bool:
    cells = [row[index] for row in rows if index < len(row) and plain(row[index]) not in NO_VALUE]
    return bool(cells) and all(is_figure(cell) for cell in cells)


def column_shares(rows: list[list[str]], available: float) -> list[float]:
    columns = [[plain(row[index]) for row in rows if index < len(row)] for index in range(max(map(len, rows)))]
    natural = [max(map(display_width, cells), default=0) + CELL_PADDING_WIDTH for cells in columns]
    narrowest = [max(map(unbroken_width, cells), default=0) + CELL_PADDING_WIDTH for cells in columns]
    spare = available - sum(narrowest)
    wrapping = sum(natural) - sum(narrowest)
    if sum(natural) <= available or spare <= 0 or not wrapping:
        widths = natural if sum(natural) <= available else narrowest
    else:
        widths = [least + spare * (whole - least) / wrapping for least, whole in zip(narrowest, natural)]
    return [width / sum(widths) for width in widths]


def unbroken_width(cell: str) -> int:
    whole = display_width(cell)
    return whole if whole <= UNBROKEN_CELL_WIDTH else max(map(display_width, cell.split()), default=0)
