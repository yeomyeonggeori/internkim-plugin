from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import groupby

from openpyxl.utils import get_column_letter

from sheet.column_fit import CELL_PADDING, narrowest_width, text_characters
from sheet.declared.units import NumberFormat


DAY, WEEK, MONTH = "day", "week", "month"
DAYS_PER_WEEK = 7
MOST_DAYS, MOST_WEEKS = 35, 40
MONTHS_PER_YEAR = 12
HEAD_FORMATS = {
    "ko": {DAY: "d", WEEK: "d", MONTH: "m", "month": 'yyyy"년" m"월"', "month alone": 'm"월"', "year": 'yyyy"년"'},
    "en": {DAY: "d", WEEK: "d", MONTH: "mmm", "month": "mmmm yyyy", "month alone": "mmm", "year": "yyyy"},
}
WEEKDAYS = {"ko": "월화수목금토일", "en": "MoTuWeThFrSaSu"}
LONGEST_CODE = 4
FEWEST_HEADS_UNDER_A_YEAR = 3
NARROWEST_CELL, WIDEST_CELL = 9, 24
ROOM_BESIDE_A_CODE = 1.4


@dataclass
class Grid:
    columns: range
    group_rows: list[tuple[int, int, int]] = field(default_factory=list)
    weekday_row: int | None = None
    lines: dict[str, int] = field(default_factory=dict)
    quiet_lines: set[int] = field(default_factory=set)
    codes: tuple[str, ...] = ()
    quiet_codes: tuple[str, ...] = ()
    bar: str = ""
    tints_what_is_written: bool = False

    def width(self, texts: Iterable[str], is_tight: bool) -> float:
        shown = [text for text in texts if text]
        if all(len(text) <= LONGEST_CODE for text in shown):
            return max(map(text_characters, shown), default=1) + ROOM_BESIDE_A_CODE
        needed = max(narrowest_width(text, 3 if is_tight else 2) for text in shown) + CELL_PADDING
        return min(needed if is_tight else max(needed, NARROWEST_CELL), WIDEST_CELL)


@dataclass(frozen=True)
class Calendar:
    days: tuple[date, ...]
    step: str
    first: object

    @property
    def names_weekdays(self) -> bool:
        return self.step == DAY and len({day.weekday() for day in self.days}) > 1

    @property
    def rows_above(self) -> int:
        return 1 + int(self.names_weekdays)

    @property
    def end_of_a_head(self) -> str:
        return {DAY: "{head}", WEEK: f"{{head}}+{DAYS_PER_WEEK - 1}", MONTH: "EOMONTH({head},0)"}[self.step]

    def next_head(self, before: str, index: int) -> str:
        return f"=EDATE({before},1)" if self.step == MONTH else f"={before}+{(self.days[index] - self.days[index - 1]).days}"

    def group_of(self, day: date) -> tuple[int, ...]:
        return (day.year,) if self.step == MONTH else (day.year, day.month)


def calendar_over(first: date, last: date, starts: str) -> Calendar:
    span = (last - first).days + 1
    if span <= MOST_DAYS:
        return Calendar(tuple(first + timedelta(days=offset) for offset in range(span)), DAY, f"=MIN({starts})")
    monday = first - timedelta(days=first.weekday())
    weeks = (last - monday).days // DAYS_PER_WEEK + 1
    if weeks <= MOST_WEEKS:
        return Calendar(tuple(monday + timedelta(days=DAYS_PER_WEEK * offset) for offset in range(weeks)), WEEK, f"=MIN({starts})-WEEKDAY(MIN({starts}),2)+1")
    months = (last.year - first.year) * MONTHS_PER_YEAR + last.month - first.month + 1
    return Calendar(tuple(month_after(first, offset) for offset in range(months)), MONTH, f"=EOMONTH(MIN({starts}),-1)+1")


def month_after(day: date, months: int) -> date:
    years, month = divmod(day.month - 1 + months, MONTHS_PER_YEAR)
    return date(day.year + years, month + 1, 1)


def put_calendar(placed, calendar: Calendar) -> None:
    formats, row, columns = HEAD_FORMATS[placed.language], placed.header_row, placed.grid.columns
    cells = {column: f"{get_column_letter(column)}{row}" for column in columns}
    for index, (column, day) in enumerate(zip(columns, calendar.days)):
        put_day(placed, row, column, calendar.next_head(cells[column - 1], index) if index else calendar.first, formats[calendar.step], day)
        if calendar.names_weekdays:
            put_weekday(placed, row - 1, column, cells[column], day)
    placed.grid.weekday_row = row - 1 if calendar.names_weekdays else None
    groups = [list(days) for _, days in groupby(zip(columns, calendar.days), key=lambda head: calendar.group_of(head[1]))]
    for first, *others in groups:
        members = [first, *others]
        is_narrow = len(members) < FEWEST_HEADS_UNDER_A_YEAR and len(groups) > 1
        put_day(placed, row - calendar.rows_above, first[0], f"={cells[first[0]]}", formats["year" if calendar.step == MONTH else "month alone" if is_narrow else "month"], first[1])
        placed.grid.group_rows.append((row - calendar.rows_above, first[0], members[-1][0]))


def put_weekday(placed, row: int, column: int, head: str, day: date) -> None:
    letters, length = WEEKDAYS[placed.language], len(WEEKDAYS[placed.language]) // DAYS_PER_WEEK
    first = f"{length}*WEEKDAY({head},2)-{length - 1}" if length > 1 else f"WEEKDAY({head},2)"
    placed.put(row, column, f'=MID("{letters}",{first},{length})')
    placed.texts[(row, column)] = letters[length * day.weekday():][:length]


def put_day(placed, row: int, column: int, content: object, code: str, day: date) -> None:
    placed.put(row, column, content, NumberFormat(code, is_signed=False))
    placed.texts[(row, column)] = day
