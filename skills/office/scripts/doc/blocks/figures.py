from __future__ import annotations

from dataclasses import dataclass

from core.figure_phrase import holds_a_number
from doc.blocks.charts import FENCE
from schemas.text_blanks import display_width


FIGURES_FENCE_OPENING = f"{FENCE}figures"
FIGURES_MAXIMUM = 4
FIGURE_WIDTH_MAXIMUM = 24
SEPARATOR = "|"


@dataclass(frozen=True)
class Figures:
    entries: tuple[tuple[str, str], ...] = ()
    problems: tuple[str, ...] = ()
    line: int = 0

    def source(self) -> str:
        return figures_fence(self.entries)


def figures_fence(entries) -> str:
    return "\n".join([FIGURES_FENCE_OPENING, *(fence_row(label, figure) for label, figure in entries), FENCE])


def fence_row(*cells: str) -> str:
    return f" {SEPARATOR} ".join(cell.replace(SEPARATOR, "/") for cell in cells)


def parse_figures_fence(lines: list[str], line_number: int) -> Figures:
    written = [line.strip() for line in lines if line.strip()]
    entries = [tuple(cell.strip() for cell in line.strip(SEPARATOR).split(SEPARATOR)) for line in written]
    problems = [f"{line!r} {problem}" for line, entry in zip(written, entries) if (problem := entry_problem(entry))]
    if not 1 <= len(entries) <= FIGURES_MAXIMUM:
        problems.append(f"{len(entries)} figures; the row holds 1 to {FIGURES_MAXIMUM}")
    return Figures(tuple(entry for entry in entries if not entry_problem(entry)), tuple(problems), line_number)


def entry_problem(cells: tuple[str, ...]) -> str:
    if len(cells) != 2 or not cells[0] or not holds_a_number(cells[1]):
        return f"is not one label {SEPARATOR} figure pair with a number in the figure"
    return "" if is_short_figure(cells[1]) else "has a figure too long to set large"


def is_short_figure(figure: str) -> bool:
    return display_width(figure) <= FIGURE_WIDTH_MAXIMUM
