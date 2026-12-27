from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pypdfium2

from pdf.off_page import SHOWN_TEXT_LENGTH, page_texts


COVERED_SHARE = 0.15
COVERED_HEIGHT = 0.3
COVERED_POINTS = 2


@dataclass(frozen=True)
class CoveredText:
    page: int
    text: str
    over: str

    def told(self) -> str:
        return f'the text "{self.text[:SHOWN_TEXT_LENGTH]}" is drawn over "{self.over[:SHOWN_TEXT_LENGTH]}"'


def covered_texts(pdf_path: Path) -> list[CoveredText]:
    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return [CoveredText(number, *pair) for number in range(1, len(document) + 1) for pair in pairs_drawn_together(page_texts(document[number - 1]))]
    finally:
        document.close()


def pairs_drawn_together(texts: list[tuple[str, tuple[float, ...]]]) -> Iterator[tuple[str, str]]:
    ordered = sorted(texts, key=lambda drawn: drawn[1][0])
    for index, (text, bounds) in enumerate(ordered):
        for other, other_bounds in ordered[index + 1:]:
            if other_bounds[0] >= bounds[2]:
                break
            if text != other and covers(bounds, other_bounds):
                yield text, other


def covers(first: tuple[float, ...], second: tuple[float, ...]) -> bool:
    width = min(first[2], second[2]) - max(first[0], second[0])
    height = min(first[3], second[3]) - max(first[1], second[1])
    if width <= COVERED_POINTS or height <= 0:
        return False
    smaller = min(area(first), area(second))
    return width * height > COVERED_SHARE * smaller and height > COVERED_HEIGHT * min(first[3] - first[1], second[3] - second[1])


def area(bounds: tuple[float, ...]) -> float:
    left, bottom, right, top = bounds
    return (right - left) * (top - bottom)
