from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

from core.page_sizes import DEFAULT_PAPER
from core.units import MILLIMETRES_PER_INCH, millimetres_to_pixels
from sheet.declared.styles import BODY_POINTS
from sheet.sheet_definitions import READABLE_PRINT_POINTS


COMFORTABLE_PRINT_POINTS = 9
READABLE_SCALE = READABLE_PRINT_POINTS / BODY_POINTS
COMFORTABLE_SCALE = COMFORTABLE_PRINT_POINTS / BODY_POINTS
SCALE_STEP = 0.01
SURE_FIT = 0.985
BARELY_USED = 1 / 3


@dataclass(frozen=True)
class PageShape:
    orientation: str
    side_millimetres: float
    top_millimetres: float = 15
    bottom_millimetres: float = 17
    footer_millimetres: float = 8

    @property
    def margins(self) -> dict[str, float]:
        millimetres = {"left": self.side_millimetres, "right": self.side_millimetres, "top": self.top_millimetres, "bottom": self.bottom_millimetres, "header": self.footer_millimetres, "footer": self.footer_millimetres}
        return {side: length / MILLIMETRES_PER_INCH for side, length in millimetres.items()}

    @property
    def content(self) -> tuple[float, float]:
        short, long = DEFAULT_PAPER.millimetres
        width, height = (long, short) if self.orientation == "landscape" else (short, long)
        return millimetres_to_pixels(width - 2 * self.side_millimetres), millimetres_to_pixels(height - self.top_millimetres - self.bottom_millimetres)


@dataclass(frozen=True)
class Pages:
    starts: tuple[int, ...]
    count: int
    last_fill: float
    broken: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class PagePlan:
    shape: PageShape
    scale: float
    pages: Pages
    pages_wide: int

    @property
    def is_scaled(self) -> bool:
        return bool(self.pages.starts) or self.pages_wide > 1

    @property
    def percent(self) -> int:
        return int(self.scale * 100)

    @property
    def width(self) -> float:
        return self.shape.content[0] * SURE_FIT * 100 / self.percent if self.is_scaled else self.shape.content[0] / self.scale

    @property
    def rank(self) -> tuple:
        return self.pages_wide, self.pages.count > 1, self.scale < COMFORTABLE_SCALE, self.pages.count, self.shape.side_millimetres < SHAPES[0].side_millimetres, -round(self.scale, 2), self.shape.content[0]


SHAPES = tuple(PageShape(orientation, side) for side in (15, 7) for orientation in ("portrait", "landscape"))
WIDEST_SHEET = max(shape.content[0] for shape in SHAPES) / (READABLE_SCALE + SCALE_STEP)
COMFORTABLE_SHEET = max(shape.content[0] for shape in SHAPES) / COMFORTABLE_SCALE
UPRIGHT_SHEET = SHAPES[0].content[0] / COMFORTABLE_SCALE


@dataclass(frozen=True)
class ColumnPages:
    title_count: int
    starts: tuple[int, ...]
    width: float
    whole_width: float

    @property
    def count(self) -> int:
        return len(self.starts) + 1

    def sheet_width(self, plan: PagePlan) -> float:
        return plan.width * self.whole_width / self.width


def column_pages(widths: list[float], title_count: int) -> ColumnPages:
    titles, columns = sum(widths[:title_count]), widths[title_count:]

    @lru_cache(maxsize=None)
    def evenly(start: int, count: int) -> tuple[float, tuple[int, ...]]:
        if count == 1:
            return sum(columns[start:]), ()
        splits = ((max(sum(columns[start:end]), rest), (end, *starts)) for end in range(start + 1, len(columns) - count + 2) for rest, starts in [evenly(end, count - 1)])
        return min(splits)

    candidates = (evenly(0, count) for count in range(1, len(columns) + 1))
    widest, starts = next(((widest, starts) for widest, starts in candidates if titles + widest <= WIDEST_SHEET), evenly(0, max(len(columns), 1)))
    return ColumnPages(title_count, tuple(title_count + start + 1 for start in starts), titles + widest, sum(widths))


class Reading(NamedTuple):
    pages_wide: int
    is_small: bool
    is_sideways: bool

    @property
    def is_at_ease(self) -> bool:
        return self == Reading(1, False, False)


def reading(widths: list[float], title_count: int, is_timeline: bool) -> Reading:
    columns = column_pages(widths, title_count)
    return Reading(columns.count, columns.width > COMFORTABLE_SHEET, not is_timeline and columns.width > UPRIGHT_SHEET)


def paginated(blocks: list[tuple[int, int]], heights: dict[int, float], capacity: float, repeated: float) -> Pages:
    starts, broken, count, used, previous_end = [], [], 1, 0.0, blocks[0][0] - 1
    for first, last in blocks:
        first_of_gap = previous_end + 1
        gap, height = (sum(heights[row] for row in range(*span)) for span in ((first_of_gap, first), (first, last + 1)))
        previous_end = last
        if used and used + gap + height > capacity:
            has_room_for_gap = used + gap <= capacity
            starts.append(first if has_room_for_gap else first_of_gap)
            count, used, gap = count + 1, 0.0, 0.0 if has_room_for_gap else gap
        broken += [(first, last)] if used + gap + height > capacity else []
        used += gap
        for row in range(first, last + 1):
            is_full = used and used + heights[row] > capacity
            count, used = (count + 1, repeated + heights[row]) if is_full else (count, used + heights[row])
    return Pages(tuple(starts), count, used / capacity, tuple(broken))


def page_plan(width: float, blocks: list[tuple[int, int]], heights: dict[int, float], repeated: float = 0.0, shapes: tuple[PageShape, ...] = SHAPES, pages_wide: int = 1) -> PagePlan:
    plans = [plan for shape in shapes if (plan := shaped_plan(shape, width, pages_wide, blocks, heights, repeated)) is not None]
    return min(plans, key=lambda plan: plan.rank)


def shaped_plan(shape: PageShape, width: float, pages_wide: int, blocks: list[tuple[int, int]], heights: dict[int, float], repeated: float) -> PagePlan | None:
    content_width, content_height = shape.content
    widest = min(1.0, content_width * SURE_FIT / width)
    if widest < READABLE_SCALE:
        return None

    def at(scale: float) -> PagePlan:
        return PagePlan(shape, scale, paginated(blocks, heights, content_height * SURE_FIT / scale, repeated), pages_wide)

    natural = at(widest)
    if natural.pages.count == 1 or natural.pages.count > 2 and natural.pages.last_fill > BARELY_USED:
        return natural
    smaller = [at(widest - step * SCALE_STEP) for step in range(1, int((widest - READABLE_SCALE) / SCALE_STEP) + 1)]
    fewer = next((plan for plan in smaller if plan.pages.count < natural.pages.count), None)
    whole = next((plan for plan in smaller if plan.scale >= COMFORTABLE_SCALE and plan.pages.count == natural.pages.count and len(plan.pages.broken) < len(natural.pages.broken)), natural)
    return fewer or whole
