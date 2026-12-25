from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import accumulate

from core.excel_limits import fitting_sheet_name
from sheet.declared.placed import ROWS_BETWEEN_PARTS, Placed, Spot


SUMMARY_SHEETS = {"ko": "요약", "en": "Summary"}
MOST_COLUMNS_BESIDE = 6
MOST_ROWS_BESIDE = 40
WIDEST_BESIDE_CENTIMETRES = 18
PAGE_CENTIMETRES = 17.5
LANE_CENTIMETRES = 12.5
ROWS_WITH_SHEET_TITLE = 2
ROWS_ON_A_COMFORTABLE_PAGE = 30
ROWS_ON_A_READABLE_PAGE = 34


@dataclass(frozen=True)
class Part:
    title: str
    sheet: str | None
    compile: Callable[[Spot], Placed]
    measured: Placed
    charts: tuple[tuple[str, dict], ...]
    rows: int

    @property
    def fits_beside(self) -> bool:
        return self.measured.column_count <= MOST_COLUMNS_BESIDE and self.measured.last_row <= MOST_ROWS_BESIDE and self.measured.centimetres <= WIDEST_BESIDE_CENTIMETRES


@dataclass(frozen=True)
class Lane:
    first_column: int
    last_column: int


@dataclass
class ViewSheet:
    name: str
    title: str | None
    parts: list[Part]
    lanes: list[Lane] = field(default_factory=list)
    lane_of_part: list[int] = field(default_factory=list)
    first_rows: list[int] = field(default_factory=list)
    page_starts: list[int] = field(default_factory=list)

    @property
    def is_side_by_side(self) -> bool:
        return len(self.lanes) > 1

    @property
    def spots(self) -> list[Spot]:
        has_headings = len(self.parts) > 1
        return [Spot(self.name, row, self.lanes[lane].first_column, has_headings) for row, lane in zip(self.first_rows, self.lane_of_part)]


def view_sheets(parts: list[Part], workbook_title: str | None, taken: Iterable[str], language: str) -> list[ViewSheet]:
    groups = grouped_parts(parts)
    used = {name.casefold() for name in [*taken, *(group[0].sheet for group in groups if group[0].sheet)]}
    sheets = []
    for group in groups:
        name = group[0].sheet or free_name(group[0].title if len(group) == 1 else SUMMARY_SHEETS[language], used)
        used.add(name.casefold())
        sheets.append(laid_out(name, sheet_title(group, name, workbook_title, is_first=not sheets), group))
    return sheets


def grouped_parts(parts: list[Part]) -> list[list[Part]]:
    groups: dict[object, list[Part]] = {}
    for index, part in enumerate(parts):
        groups.setdefault(part.sheet or (part.fits_beside or index + 2), []).append(part)
    return list(groups.values())


def sheet_title(group: list[Part], name: str, workbook_title: str | None, is_first: bool) -> str | None:
    if is_first and workbook_title:
        return workbook_title
    if len(group) == 1:
        return group[0].title
    return None if is_first else name


def free_name(wanted: str, used: set[str]) -> str:
    candidates = (fitting_sheet_name(f"{number} {wanted}" if number > 1 else wanted) for number in range(1, len(used) + 2))
    return next(name for name in candidates if name.casefold() not in used)


def laid_out(name: str, title: str | None, parts: list[Part]) -> ViewSheet:
    if len(parts) == 1:
        return stacked(name, title, parts, ROWS_WITH_SHEET_TITLE)
    first_row = ROWS_WITH_SHEET_TITLE + 1 if title else 1
    if not all(part.fits_beside for part in parts):
        return stacked(name, title, parts, first_row)
    attempts = [two_across(name, title, parts, first_row, rows) for rows in (ROWS_ON_A_COMFORTABLE_PAGE, ROWS_ON_A_READABLE_PAGE)]
    return min(attempts, key=lambda sheet: len(sheet.page_starts))


def stacked(name: str, title: str | None, parts: list[Part], first_row: int) -> ViewSheet:
    first_rows = list(accumulate((part.rows + ROWS_BETWEEN_PARTS for part in parts[:-1]), initial=first_row))
    lane = Lane(1, max(part.measured.column_count for part in parts))
    return ViewSheet(name, title, parts, [lane], [0] * len(parts), first_rows)


def two_across(name: str, title: str | None, parts: list[Part], first_row: int, rows_on_a_page: int) -> ViewSheet:
    page_start, next_rows = 1, [first_row, first_row]
    lane_of_part, first_rows, page_starts = [], [], []
    for part in parts:
        lane = int(next_rows[1] < next_rows[0])
        if max(next_rows) > max(page_start, first_row) and next_rows[lane] + part.rows > page_start + rows_on_a_page:
            page_start = max(next_rows)
            page_starts.append(page_start)
            next_rows, lane = [page_start, page_start], 0
        lane_of_part.append(lane)
        first_rows.append(next_rows[lane])
        next_rows[lane] += part.rows + ROWS_BETWEEN_PARTS
    left, right = (max((part.measured.column_count for part, own in zip(parts, lane_of_part) if own == lane), default=0) for lane in (0, 1))
    return ViewSheet(name, title, parts, [Lane(1, left), Lane(left + 2, left + 1 + right)], lane_of_part, first_rows, page_starts)
