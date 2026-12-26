from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache
from itertools import accumulate, pairwise
from math import inf

from deck.compose.choice import SETTING_COSTS, Candidate
from deck.compose.forms import Page, Table, TablePart
from deck.compose.measure import Box, MeasuredPage
from deck.compose.sections import DeckFrame, Setting, section_markup


ACROSS_THE_PAGE = "table-full"
ROWS_THAT_END_TOGETHER = 2


@dataclass(frozen=True)
class MeasuredTable:
    setting: Setting
    measured: MeasuredPage

    def boxes(self, kind: str) -> list[Box]:
        return [box for box in self.measured.boxes if box.kind == kind]

    @property
    def row_heights(self) -> list[float]:
        rows = self.boxes("row")
        ending = self.measured.bottom - rows[-ROWS_THAT_END_TOGETHER].top
        return [*(row.bottom - row.top for row in rows[:-ROWS_THAT_END_TOGETHER]), ending]

    @property
    def room_for_rows(self) -> float:
        return self.measured.frame.foot_line - self.boxes("row")[0].top

    @property
    def fewest_parts(self) -> int:
        count, held = 1, 0.0
        for height in self.row_heights:
            goes_over = held + height > self.room_for_rows
            count, held = count + goes_over, height if goes_over else held + height
        return count

    def parts(self, count: int) -> list[range]:
        cuts = even_cuts(self.row_heights, count, self.room_for_rows)
        return [] if cuts is None else [range(first, last) for first, last in pairwise((0, *cuts, len(self.boxes("row"))))]


def even_cuts(heights: list[float], count: int, room: float) -> tuple[int, ...] | None:
    reached = (0.0, *accumulate(heights))

    @cache
    def evenest(first: int, count: int) -> tuple[float, tuple[int, ...]]:
        lasts = [len(heights)] if count == 1 else range(first + 1, len(heights))
        ways = []
        for last in lasts:
            load = reached[last] - reached[first]
            unevenness, later = (0.0, ()) if count == 1 else evenest(last, count - 1)
            ways.append((round(load**2) + unevenness if load <= room else inf, -last, later))
        unevenness, last, later = min(ways, default=(inf, 0, ()))
        return unevenness, (-last, *later) if count > 1 else ()

    unevenness, cuts = evenest(0, count)
    return None if unevenness == inf else cuts


def page_part(page: Page, part: TablePart) -> Page:
    table: Table = page.body
    return replace(page, body=replace(table, reading=table.reading if part.is_last else "", part=part), caveat=page.caveat if part.is_last else "", notes=page.notes if part.number == 1 else "")


def page_parts(page: Page, table: MeasuredTable, count: int) -> list[Page]:
    parts = table.parts(count)
    return [page_part(page, TablePart(number, len(parts), places)) for number, places in enumerate(parts, start=1)]


def ways_to_go_on(candidates: list[Candidate]) -> list[tuple[int, MeasuredTable]]:
    whole = [MeasuredTable(candidate.setting, candidate.measured) for candidate in candidates if candidate.setting.arrangement == ACROSS_THE_PAGE and candidate.stays_in_its_width]
    ways = [(table.fewest_parts + spare, table) for table in whole for spare in (0, 1)]
    return sorted(ways, key=lambda way: (way[0], SETTING_COSTS[way[1].setting.size]))


def continued_table(page: Page, number: int, candidates: list[Candidate], frame: DeckFrame, measure: Callable[[list[str]], list[MeasuredPage]]) -> list[tuple[Page, Candidate]]:
    for count, table in ways_to_go_on(candidates):
        parts = page_parts(page, table, count)
        measured = measure([section_markup(part, number, table.setting, frame) for part in parts]) if parts else []
        placed = [(part, Candidate(table.setting, 0, held)) for part, held in zip(parts, measured, strict=True)]
        if placed and all(candidate.fits for _, candidate in placed):
            return placed
    return []
