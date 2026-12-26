from __future__ import annotations

from dataclasses import dataclass, field

from doc.blocks.charts import FENCE
from doc.blocks.figures import SEPARATOR, fence_row


STEPS_FENCE_OPENING = f"{FENCE}steps"


@dataclass(frozen=True)
class Step:
    when: str
    text: str


@dataclass(frozen=True)
class Steps:
    entries: tuple[Step, ...] = ()
    problems: tuple[str, ...] = ()
    line: int = field(default=0, compare=False)

    def source(self) -> str:
        return steps_fence((step.when, step.text) for step in self.entries)


def steps_fence(entries) -> str:
    return "\n".join([STEPS_FENCE_OPENING, *(fence_row(when, text) for when, text in entries), FENCE])


def parse_steps_fence(lines: list[str], line_number: int) -> Steps:
    written = [line.strip() for line in lines if line.strip()]
    read = [tuple(cell.strip() for cell in line.split(SEPARATOR, 1)) for line in written]
    problems = [f"{line!r} is not one when {SEPARATOR} what line" for line, cells in zip(written, read) if len(cells) != 2 or not cells[1]]
    if not any(cells[0] for cells in read if len(cells) == 2):
        problems.append("no line says when; use a numbered list")
    return Steps(tuple(Step(*cells) for cells in read if len(cells) == 2), tuple(problems), line_number)
