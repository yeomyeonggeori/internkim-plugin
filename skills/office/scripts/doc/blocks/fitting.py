from __future__ import annotations

from math import ceil

from balance.fit import TIGHTEST, Draw, fit_rhythm, leaves_free
from balance.measure import PageMeasure
from balance.rhythm import Rhythm
from core.office_result import Issue
from doc.blocks.design import POINTS_PER_MILLIMETRE, Design
from doc.blocks.writing_grid import is_a_sheet_to_fill
from doc.doc_definitions import SHEET_RUNS_OVER


def fitted_rhythm(blocks: list, design: Design, draw: Draw, kept_free: float = 0.0) -> tuple[Rhythm, list[Issue]]:
    if not design.page.is_balanced:
        return Rhythm(), []
    drawn: dict[Rhythm, list[PageMeasure]] = {}

    def drawn_at(rhythm: Rhythm) -> list[PageMeasure]:
        drawn[rhythm] = draw(rhythm)
        return drawn[rhythm]

    is_sheet = is_a_sheet_to_fill(blocks)
    rhythm = fit_rhythm(drawn_at, is_sheet, kept_free)
    tightest = drawn.get(TIGHTEST) or []
    return rhythm, [runs_over_issue(design.at(TIGHTEST), tightest, kept_free)] if is_sheet and runs_over(tightest, kept_free) else []


def runs_over(pages: list[PageMeasure], kept_free: float) -> bool:
    return len(pages) == 2 or len(pages) == 1 and not leaves_free(pages, kept_free)


def runs_over_issue(design: Design, pages: list[PageMeasure], kept_free: float) -> Issue:
    last = pages[-1]
    too_much = last.content_bottom + (kept_free if len(pages) == 2 else kept_free - 1) * last.body_height
    lines = ceil(too_much / (design.sizes.body * design.leading))
    rows = ceil(too_much / (design.writing_row * POINTS_PER_MILLIMETRE))
    return SHEET_RUNS_OVER.issue(f"the sheet is {lines} lines of text or {rows} rows too long for one page, with its rows already {design.writing_row:g} mm high", f"page {last.number}")
