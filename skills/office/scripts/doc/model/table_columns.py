from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

from core.currencies import WRITTEN_CURRENCIES
from schemas.text_blanks import display_width


FIGURE = re.compile(rf"(?P<sign>[-+−]?)\s*(?:{'|'.join(map(re.escape, WRITTEN_CURRENCIES))})?\s*(?P<number>\d[\d,]*(?:\.\d+)?)(?P<unit>\D*)")
ASIDE = re.compile(r"\s*\([^()]*\)$")
EMPHASIS_MARKS = "*`"
NO_VALUE = frozenset(("", "-", "–", "—"))
UNIT_WIDTH_MAXIMUM = 12
MINUS_SIGNS = ("-", "−")


@dataclass(frozen=True)
class FigureParts:
    value: str
    unit: str
    amount: Decimal


def plain(cell: str) -> str:
    return "".join(character for character in cell if character not in EMPHASIS_MARKS).strip()


def figure_parts(cell: str) -> FigureParts | None:
    text = plain(cell)
    match = FIGURE.fullmatch(ASIDE.sub("", text))
    if match is None or display_width(match["unit"].strip()) > UNIT_WIDTH_MAXIMUM:
        return None
    amount = Decimal(match["number"].replace(",", ""))
    return FigureParts(text[:match.start("unit")].strip(), text[match.start("unit"):].strip(), -amount if match["sign"] in MINUS_SIGNS else amount)


def is_figure(cell: str) -> bool:
    return figure_parts(cell) is not None


def with_figures_aligned(rows: list[list[str]], alignments: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(alignment or ("right" if index and holds_figures(rows[1:], index) else "") for index, alignment in enumerate(alignments))


def holds_figures(rows: list[list[str]], index: int) -> bool:
    cells = [row[index] for row in rows if index < len(row) and plain(row[index]) not in NO_VALUE]
    return bool(cells) and all(is_figure(cell) for cell in cells)
