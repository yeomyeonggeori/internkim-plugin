from __future__ import annotations

from datetime import timedelta
import re

from schemas.typed_values import ENGLISH_MONTHS
from sheet.declared.moments import written_moment
from sheet.declared.source_tables import invalid
from sheet.workbook.cell_values import ISO_DATE, typed_date


MONTHS_IN_YEAR = 12
QUARTERS_IN_YEAR = 4
YEAR_PARTS = (
    (re.compile(r"(?P<year>\d{4})(?:[-./]|년 ?)(?P<part>0?[1-9]|1[0-2])월?"), MONTHS_IN_YEAR),
    (re.compile(r"(?P<year>\d{4})\D{0,2}[Qq](?P<part>[1-4])"), QUARTERS_IN_YEAR),
    (re.compile(r"[Qq](?P<part>[1-4])\D{0,2}(?P<year>\d{4})"), QUARTERS_IN_YEAR),
    (re.compile(r"(?P<year>\d{4})년 ?(?P<part>[1-4])분기"), QUARTERS_IN_YEAR),
)
NAMED_MONTH = re.compile(r"(?P<name>[A-Za-z]{3,9}) (?P<year>\d{4})")
LAST_NUMBER = re.compile(r"\d+(?=\D*$)")


def period_labels(first: object, count: int, location: str) -> list:
    text = str(first).strip()
    if ISO_DATE.fullmatch(text):
        return [typed_date(text) + timedelta(days=offset) for offset in range(count)]
    if count == 1 and (moment := written_moment(text)) is not None:
        return [moment]
    for pattern, parts_in_year in YEAR_PARTS:
        match = pattern.fullmatch(text)
        if match is not None:
            return [year_part_label(match, parts_in_year, offset) for offset in range(count)]
    named = NAMED_MONTH.fullmatch(text)
    if named is not None and month_number(named["name"]):
        return [named_month_label(named, offset) for offset in range(count)]
    number = LAST_NUMBER.search(text)
    if number is None:
        raise invalid(f"{location}: {text!r} holds no number to count periods from", location, 'write the first period as "2026-01", "2026 Q1", 2026 or "Month 1"')
    return [counted_label(text, number, offset) for offset in range(count)]


def year_part_label(match, parts_in_year: int, offset: int) -> str:
    year, part = divmod(int(match["year"]) * parts_in_year + int(match["part"]) - 1 + offset, parts_in_year)
    is_padded = match["part"].startswith("0") or len(match["part"]) == 2 and match.string.endswith(match["part"])
    written = {"year": str(year), "part": str(part + 1).zfill(2 if is_padded else 1)}
    label = match.string
    for name in sorted(written, key=match.start, reverse=True):
        label = label[:match.start(name)] + written[name] + label[match.end(name):]
    return label


def month_number(name: str) -> int | None:
    return next((index for index, month in enumerate(ENGLISH_MONTHS, start=1) if month.casefold().startswith(name.casefold())), None)


def named_month_label(match, offset: int) -> str:
    year, month = divmod(int(match["year"]) * MONTHS_IN_YEAR + month_number(match["name"]) - 1 + offset, MONTHS_IN_YEAR)
    is_shortened = match["name"].casefold() not in (name.casefold() for name in ENGLISH_MONTHS) or len(match["name"]) == 3
    return f"{ENGLISH_MONTHS[month][:len(match['name'])] if is_shortened else ENGLISH_MONTHS[month]} {year}"


def counted_label(text: str, number, offset: int) -> int | str:
    counted = str(int(number.group()) + offset).zfill(len(number.group()))
    label = text[:number.start()] + counted + text[number.end():]
    return int(label) if label.isdigit() else label
