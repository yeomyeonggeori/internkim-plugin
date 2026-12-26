from __future__ import annotations

from typing import Callable

from balance.measure import PageMeasure
from balance.rhythm import Rhythm
from balance.tokens import LOOSEN_LIMIT, SEARCH_STEPS, SPARSE_LAST_PAGE_FILL

Draw = Callable[[Rhythm], list[PageMeasure]]
TIGHTEST = Rhythm(1.0)


def fit_rhythm(draw: Draw, belongs_on_one_page: bool = False, kept_free: float = 0.0) -> Rhythm:
    pages = draw(Rhythm())
    if len(pages) == 1:
        return Rhythm() if leaves_free(pages, kept_free) else tightened(draw, 1, kept_free) or Rhythm()
    is_sparse = pages[-1].fill < SPARSE_LAST_PAGE_FILL
    if not is_sparse and not (belongs_on_one_page and len(pages) == 2):
        return Rhythm()
    return tightened(draw, len(pages) - 1, kept_free) or is_sparse and loosened(draw, len(pages)) or Rhythm()


def leaves_free(pages: list[PageMeasure], share: float) -> bool:
    return pages[-1].fill <= 1 - share


def tightened(draw: Draw, page_count: int, kept_free: float) -> Rhythm | None:
    def fits(tightness: float) -> bool:
        pages = draw(Rhythm(tightness))
        return len(pages) <= page_count and leaves_free(pages, kept_free)

    tightest = draw(TIGHTEST)
    if len(tightest) > page_count:
        return None
    return Rhythm(smallest_accepted(fits, TIGHTEST.tightness)) if leaves_free(tightest, kept_free) else TIGHTEST


def loosened(draw: Draw, page_count: int) -> Rhythm | None:
    def fills_the_last_page(looseness: float) -> bool:
        pages = draw(Rhythm(-looseness))
        return len(pages) == page_count and pages[-1].fill >= SPARSE_LAST_PAGE_FILL

    return Rhythm(-smallest_accepted(fills_the_last_page, LOOSEN_LIMIT)) if fills_the_last_page(LOOSEN_LIMIT) else None


def smallest_accepted(accepts: Callable[[float], bool], accepted: float) -> float:
    low, high = 0.0, accepted
    for _ in range(SEARCH_STEPS):
        middle = (low + high) / 2
        low, high = (low, middle) if accepts(middle) else (middle, high)
    return high
