from __future__ import annotations

from typing import Callable

from balance.measure import PageMeasure
from balance.rhythm import Rhythm
from balance.tokens import LOOSEN_LIMIT, SEARCH_STEPS, SPARSE_LAST_PAGE_FILL

Draw = Callable[[Rhythm], list[PageMeasure]]


def fit_rhythm(draw: Draw, belongs_on_one_page: bool = False) -> Rhythm:
    pages = draw(Rhythm())
    is_sparse = len(pages) > 1 and pages[-1].fill < SPARSE_LAST_PAGE_FILL
    if not is_sparse and not (belongs_on_one_page and len(pages) == 2):
        return Rhythm()
    return tightened(draw, len(pages)) or is_sparse and loosened(draw, len(pages)) or Rhythm()


def tightened(draw: Draw, page_count: int) -> Rhythm | None:
    def removes_the_last_page(tightness: float) -> bool:
        return len(draw(Rhythm(tightness))) < page_count

    smallest = smallest_accepted(removes_the_last_page, 1.0)
    return None if smallest is None else Rhythm(smallest)


def loosened(draw: Draw, page_count: int) -> Rhythm | None:
    def fills_the_last_page(looseness: float) -> bool:
        pages = draw(Rhythm(-looseness))
        return len(pages) == page_count and pages[-1].fill >= SPARSE_LAST_PAGE_FILL

    smallest = smallest_accepted(fills_the_last_page, LOOSEN_LIMIT)
    return None if smallest is None else Rhythm(-smallest)


def smallest_accepted(accepts: Callable[[float], bool], largest: float) -> float | None:
    if not accepts(largest):
        return None
    low, high = 0.0, largest
    for _ in range(SEARCH_STEPS):
        middle = (low + high) / 2
        low, high = (low, middle) if accepts(middle) else (middle, high)
    return high
