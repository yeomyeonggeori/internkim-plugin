from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from pptx import Presentation

from deck.compose.forms import Outline, Page, written_width
from deck.compose.written import texts_in
from powerpoint.operations.show import run_by_itself


SECONDS_TO_LOOK_UP = 4
CHARACTERS_READ_IN_A_SECOND = 10
SHORTEST_STAY, LONGEST_STAY = 8, 40


@dataclass(frozen=True)
class Show:
    seconds: tuple[float, ...]
    loops: bool

    def to_json(self) -> dict:
        return {"loops": self.loops, "secondsOfEachSlide": list(self.seconds)}


def show_of(outline: Outline, stated_seconds: float | None, loops: bool) -> Show | None:
    if stated_seconds is None and not loops:
        return None
    return Show(tuple(stated_seconds or time_to_read(page) for page in outline.pages), loops)


def time_to_read(page: Page) -> int:
    characters = sum(map(written_width, texts_in(replace(page, notes=""))))
    return min(LONGEST_STAY, max(SHORTEST_STAY, round(SECONDS_TO_LOOK_UP + characters / CHARACTERS_READ_IN_A_SECOND)))


def write_show(pptx_path: Path, show: Show) -> None:
    presentation = Presentation(str(pptx_path))
    run_by_itself(presentation, list(presentation.slides), list(show.seconds), show.loops)
    presentation.save(str(pptx_path))
