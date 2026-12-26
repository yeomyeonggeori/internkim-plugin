from __future__ import annotations

from collections import Counter
import re

from core.figure_phrase import FigurePhrase, figure_phrase
from schemas.text_blanks import display_width

ASIDE = re.compile(r"\s*\([^()]*\)$")
EMPHASIS_MARKS = "*`"
NO_VALUE = frozenset(("", "-", "–", "—"))
WRITE_IN_MARK = re.compile(r"_{3,}")
WRITE_IN_LINE = re.compile(rf"(?P<label>(?:(?!{WRITE_IN_MARK.pattern}).)*?)\s*{WRITE_IN_MARK.pattern}[\s.,;:]*")
BOXES_TO_TICK = frozenset("☐□")
BLANK_IN_A_PHRASE = "_" * 7
SHORT_MARK = re.compile(r"(?<!_)_{3,9}(?!_)")
BLANK_IN_A_LINE = "_" * 14
UNIT_WIDTH_MAXIMUM = 12
LABEL_AND_VALUE = 2


def plain(cell: str) -> str:
    return "".join(character for character in cell if character not in EMPHASIS_MARKS).strip()


def cell_figure(cell: str) -> FigurePhrase | None:
    phrase = figure_phrase(plain(cell))
    is_figure = not phrase.qualifier and phrase.amount is not None and display_width(unit_of(phrase)) <= UNIT_WIDTH_MAXIMUM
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


def with_room_to_write(line: str) -> str:
    return SHORT_MARK.sub(lambda mark: BLANK_IN_A_PHRASE if is_joined_to_words(mark) else BLANK_IN_A_LINE, line)


def is_joined_to_words(mark: re.Match) -> bool:
    following = mark.string[mark.end() :][:1]
    return following == "/" or following.isalnum() or mark.string[: mark.start()].endswith("/")


def write_in_columns(rows: list[list[str]]) -> tuple[int, ...]:
    return tuple(index for index in range(len(rows[0])) if asks_for_writing([row[index] for row in rows[1:] if index < len(row) and row[index].strip()]))


def asks_for_writing(cells: list[str]) -> bool:
    return bool(cells) and all(holds_a_mark(cell) for cell in cells)


def columns_to_tick(rows: list[list[str]]) -> tuple[int, ...]:
    return tuple(index for index in range(len(rows[0])) if all(index < len(row) and row[index].strip() in BOXES_TO_TICK for row in rows[1:]))


def columns_to_fill(rows: list[list[str]]) -> tuple[int, ...]:
    return (*write_in_columns(rows), *columns_to_tick(rows))


def name_of(cell: str) -> str:
    return WRITE_IN_MARK.split(cell, maxsplit=1)[0].strip() or WRITE_IN_MARK.sub("", cell).strip()


def without_missing_values(rows: list[list[str]], to_write_in: tuple[int, ...]) -> list[list[str]]:
    if len(rows[0]) <= LABEL_AND_VALUE:
        return rows
    return [rows[0], *(["" if index not in to_write_in and is_a_bare_mark(cell) else cell for index, cell in enumerate(row)] for row in rows[1:])]


def is_a_bare_mark(cell: str) -> bool:
    return holds_a_mark(cell) and is_write_in(cell) and not ready_to_write_in(cell).strip()


def with_figures_aligned(rows: list[list[str]], alignments: tuple[str, ...]) -> tuple[str, ...]:
    beside_words = columns_with_words(rows, alignments)
    return tuple(alignment or ("right" if index in beside_words or index and holds_figures(rows[1:], index) else "") for index, alignment in enumerate(alignments))


def columns_with_words(rows: list[list[str]], alignments: tuple[str, ...]) -> tuple[int, ...]:
    return tuple(index for index, alignment in enumerate(alignments) if index and not alignment and shared_unit(rows[1:], index) is not None and not holds_figures(rows[1:], index))


def row_alignments(row: list[str], alignments: tuple[str, ...], beside_words: tuple[int, ...], units: dict[int, str | None]) -> tuple[str, ...]:
    return tuple("" if index in beside_words and is_worded(row[index], units[index]) else alignment for index, alignment in enumerate(alignments))


def is_worded(cell: str, unit: str | None) -> bool:
    phrase = figure_phrase(plain(cell))
    return plain(cell) not in NO_VALUE and (phrase.amount is None or unit_of(phrase) != unit)


def shared_unit(rows: list[list[str]], index: int) -> str | None:
    cells = filled_cells(rows, index)
    units = Counter(unit_of(phrase) for phrase in map(cell_figure, cells) if phrase)
    unit, count = units.most_common(1)[0] if units else (None, 0)
    return unit if count * 2 > len(cells) else None


def unit_of(phrase: FigurePhrase) -> str:
    return ASIDE.sub("", phrase.unit).strip()


def holds_figures(rows: list[list[str]], index: int) -> bool:
    cells = filled_cells(rows, index)
    return bool(cells) and all(cell_figure(cell) for cell in cells)


def filled_cells(rows: list[list[str]], index: int) -> list[str]:
    return [row[index] for row in rows if index < len(row) and plain(row[index]) not in NO_VALUE]
