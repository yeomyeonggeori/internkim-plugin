from __future__ import annotations

from math import ceil

from balance.fit import Draw, fit_rhythm
from balance.measure import PageMeasure
from balance.rhythm import Rhythm
from core.office_result import Issue
from doc.blocks.design import POINTS_PER_MILLIMETRE, Design
from doc.blocks.writing_grid import is_a_sheet_to_fill
from doc.doc_definitions import SHEET_RUNS_OVER


TIGHTEST = Rhythm(1.0)


def fitted_rhythm(blocks: list, design: Design, draw: Draw) -> tuple[Rhythm, list[Issue]]:
    if not design.page.is_balanced:
        return Rhythm(), []
    drawn: dict[Rhythm, list[PageMeasure]] = {}

    def drawn_at(rhythm: Rhythm) -> list[PageMeasure]:
        drawn[rhythm] = draw(rhythm)
        return drawn[rhythm]

    is_sheet = is_a_sheet_to_fill(blocks)
    rhythm = fit_rhythm(drawn_at, is_sheet)
    runs_over = is_sheet and len(drawn[rhythm]) == 2 and TIGHTEST in drawn
    return rhythm, [runs_over_issue(design.at(TIGHTEST), drawn[TIGHTEST][-1])] if runs_over else []


def runs_over_issue(design: Design, last: PageMeasure) -> Issue:
    lines = ceil(last.content_bottom / (design.sizes.body * design.leading))
    rows = ceil(last.content_bottom / (design.writing_row * POINTS_PER_MILLIMETRE))
    return SHEET_RUNS_OVER.issue(f"the sheet runs onto a second page by {lines} lines of text or {rows} rows, with its rows already {design.writing_row:g} mm high", "page 2")
