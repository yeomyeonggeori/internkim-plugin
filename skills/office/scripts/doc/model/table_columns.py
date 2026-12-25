from __future__ import annotations

import re

from core.figure_phrase import FigurePhrase, figure_phrase
from schemas.text_blanks import display_width

ASIDE = re.compile(r"\s*\([^()]*\)$")
EMPHASIS_MARKS = "*`"
NO_VALUE = frozenset(("", "-", "–", "—"))
WRITE_IN_MARK = re.compile(r"_{3,}")
WRITE_IN_LINE = re.compile(rf"(?P<label>.*?)\s*{WRITE_IN_MARK.pattern}")
BLANK_IN_A_PHRASE = "_" * 7
UNIT_WIDTH_MAXIMUM = 12


def plain(cell: str) -> str:
    return "".join(character for character in cell if character not in EMPHASIS_MARKS).strip()


def cell_figure(cell: str) -> FigurePhrase | None:
    phrase = figure_phrase(plain(cell))
    is_figure = not phrase.qualifier and phrase.amount is not None and display_width(ASIDE.sub("", phrase.unit).strip()) <= UNIT_WIDTH_MAXIMUM
    return phrase if is_figure else None


def columns_without_content(rows: list[list[str]]) -> tuple[int, ...]:
    if len(rows) < 2:
        return ()
    return tuple(index for index in range(len(rows[0])) if all(index >= len(row) or is_left_open(row[index]) for row in rows[1:]))


def is_left_open(cell: str) -> bool:
    return not cell.strip() or is_write_in(cell)


def is_write_in(cell: str) -> bool:
    return all(WRITE_IN_LINE.fullmatch(line.strip()) for line in cell.split("\n"))


def holds_a_mark(cell: str) -> bool:
    return WRITE_IN_MARK.search(cell) is not None


def ready_to_write_in(cell: str) -> str:
    if is_write_in(cell):
        return "\n".join(WRITE_IN_LINE.fullmatch(line.strip())["label"] for line in cell.split("\n"))
    return WRITE_IN_MARK.sub(lambda mark: max(mark[0], BLANK_IN_A_PHRASE, key=len), cell)


def write_in_columns(rows: list[list[str]]) -> tuple[int, ...]:
    return tuple(index for index in range(len(rows[0])) if asks_for_writing([row[index] for row in rows[1:] if index < len(row) and row[index].strip()]))


def asks_for_writing(cells: list[str]) -> bool:
    return bool(cells) and all(holds_a_mark(cell) for cell in cells)


def with_figures_aligned(rows: list[list[str]], alignments: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(alignment or ("right" if index and holds_figures(rows[1:], index) else "") for index, alignment in enumerate(alignments))


def holds_figures(rows: list[list[str]], index: int) -> bool:
    cells = [row[index] for row in rows if index < len(row) and plain(row[index]) not in NO_VALUE]
    return bool(cells) and all(cell_figure(cell) for cell in cells)
