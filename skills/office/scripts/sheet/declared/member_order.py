from __future__ import annotations

import datetime
import re

from core.number_format import WEEKDAYS as KOREAN_WEEKDAYS
from schemas.typed_values import ENGLISH_MONTHS


ENGLISH_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
KOREAN_HALVES = ("상반기", "하반기")
SHORTEST_ENGLISH_NAME = 3
WORD = re.compile(r"\d+|[^\W\d_]+")
YEARS = range(1900, 2101)


def shortened(names: tuple[str, ...], shortest: int) -> dict[str, int]:
    return {name[:length].casefold(): position for position, name in enumerate(names, start=1) for length in range(shortest, len(name) + 1)}


CALENDAR_WORDS = {
    **shortened(ENGLISH_MONTHS, SHORTEST_ENGLISH_NAME),
    **shortened(ENGLISH_WEEKDAYS, SHORTEST_ENGLISH_NAME),
    **shortened(KOREAN_WEEKDAYS, 1),
    **shortened(KOREAN_HALVES, len(KOREAN_HALVES[0])),
}


CALENDAR_UNITS = frozenset(("year", "fy", "half", "h", "quarter", "q", "month", "week", "wk", "w", "day", "년", "반기", "분기", "월", "주", "주차", "일"))


def is_year(number: object) -> bool:
    return isinstance(number, int) and number in YEARS


def sequence_key(member: object) -> tuple | None:
    if isinstance(member, datetime.date):
        return member.year, member.month, member.day
    if isinstance(member, (int, float)):
        return (member,)
    words = WORD.findall(str(member))
    numbers = [int(word) for word in words if word.isdigit()]
    names = [CALENDAR_WORDS[word.casefold()] for word in words if word.casefold() in CALENDAR_WORDS]
    years = [number for number in numbers if is_year(number)]
    return tuple(years + names + [number for number in numbers if not is_year(number)]) or None


def wording(member: object) -> tuple:
    return tuple(word.casefold() for word in WORD.findall(str(member)) if not word.isdigit() and word.casefold() not in CALENDAR_WORDS)


def sequence_keys(members: list) -> dict | None:
    keys = {member: sequence_key(member) for member in members}
    if not members or any(key is None for key in keys.values()):
        return None
    shares_wording = len({wording(member) for member in members}) == 1
    return keys if shares_wording or all(str(member)[0].isdigit() for member in members) else None


def is_sequence(members: list) -> bool:
    return sequence_keys(members) is not None


def is_calendar(members: list) -> bool:
    def names_a_time(member: object) -> bool:
        words = WORD.findall(str(member))
        return isinstance(member, datetime.date) or any(word.isdigit() and is_year(int(word)) or word.casefold() in CALENDAR_WORDS or word.casefold() in CALENDAR_UNITS for word in words)

    return is_sequence(members) and all(map(names_a_time, members))


def in_reading_order(members: list, size_of) -> list:
    keys = sequence_keys(members)
    if keys is not None:
        return sorted(members, key=keys.get)
    return sorted(members, key=lambda member: (size_of(member) is None, -(size_of(member) or 0)))


def cut_short(parts_of_member: dict) -> set:
    order = sequence_keys(list(parts_of_member))
    all_parts = list(dict.fromkeys(part for parts in parts_of_member.values() for part in parts))
    if order is None or len(order) < 2 or sequence_keys(all_parts) is None:
        return set()
    own = {member: {own_part(part) for part in parts} for member, parts in parts_of_member.items()}
    if not runs_from_one(set().union(*own.values())):
        return set()
    ordered = sorted(own, key=order.get)
    return {member for member in (ordered[0], ordered[-1]) if len(own[member]) < min(len(parts) for other, parts in own.items() if other != member)}


def own_part(part: object) -> tuple:
    key = sequence_key(part)[:2] if isinstance(part, datetime.date) else sequence_key(part)
    return tuple(number for number in key if not is_year(number))


def runs_from_one(parts: set) -> bool:
    numbers = sorted(part[0] for part in parts if len(part) == 1)
    return len(numbers) == len(parts) > 1 and numbers == list(range(1, len(numbers) + 1))
