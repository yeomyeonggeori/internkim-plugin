from __future__ import annotations

import datetime
from decimal import Decimal
from itertools import groupby
import re

from openpyxl.utils.datetime import from_excel, to_excel

from sheet.declared.units import DATE, TIME, NumberFormat, Unit
from sheet.declared.vocabulary import MOMENT_TYPES
from sheet.workbook.cell_values import ISO_DATE, typed_date


TIME_OF_DAY = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
TWO_DIGIT_HOUR_LENGTH = len("09:30")
FORMATS = {DATE.type: NumberFormat("yyyy-mm-dd", is_signed=False), TIME.type: NumberFormat("hh:mm", is_signed=False)}
READS_A_WRITTEN_MOMENT = ("DATEVALUE", "TIMEVALUE")
TIME_DIGITS = 12
MINUTES_IN_AN_HOUR = 60
MINUTES_IN_A_DAY = 24 * MINUTES_IN_AN_HOUR


class ClockTime(datetime.time):
    def __str__(self) -> str:
        return self.strftime("%H:%M")


Moment = datetime.date | ClockTime


def written_moment(text: str) -> Moment | None:
    if ISO_DATE.fullmatch(text):
        return typed_date(text)
    return written_time(text) if len(text) == TWO_DIGIT_HOUR_LENGTH else None


def written_time(text: str) -> ClockTime | None:
    clock = TIME_OF_DAY.fullmatch(text)
    return ClockTime(int(clock[1]), int(clock[2])) if clock else None


def are_times_of_day(values: list) -> bool:
    written = [str(value).strip() for value in values if value not in (None, "")]
    return bool(written) and all(map(written_time, written)) and any(map(written_moment, written))


def in_time_order(records: list[list], column_types: list[str]) -> list[list]:
    if TIME.type not in column_types:
        return records
    places = [column_types.index(kind) for kind in MOMENT_TYPES if kind in column_types]
    moments = [[written_moment(text) or written_time(text) for place in places for text in [str(record[place]).strip()]] for record in records]
    if any(None in moment for moment in moments):
        return records
    listed = list(zip(moments, records))
    if any(is_in_order_within(listed, before) for before in (None, *range(min(places)))):
        return records
    return [record for _, record in sorted(listed, key=lambda row: row[0])]


def is_in_order_within(listed: list[tuple], place: int | None) -> bool:
    runs = [(member, [moment for moment, _ in rows]) for member, rows in groupby(listed, key=lambda row: None if place is None else row[1][place])]
    names_each_once = len({str(member) for member, _ in runs}) == len(runs) and (place is None or len(runs) < len(listed))
    return names_each_once and all(moments == sorted(moments) for _, moments in runs)


def is_moment(value: object) -> bool:
    return isinstance(value, (datetime.date, ClockTime))


def moment_unit(value: Moment) -> Unit:
    return TIME if isinstance(value, ClockTime) else DATE


def moment_format(value: object) -> NumberFormat | None:
    return FORMATS[moment_unit(value).type] if is_moment(value) else None


def counted_from_zero(value: Moment) -> Decimal:
    return round(Decimal(to_excel(value)), TIME_DIGITS) if isinstance(value, ClockTime) else Decimal(int(to_excel(value)))


def moment_at(number: Decimal, unit_type: str) -> Moment:
    if unit_type == DATE.type:
        return from_excel(float(number)).date()
    return ClockTime(*divmod(round(number * MINUTES_IN_A_DAY) % MINUTES_IN_A_DAY, MINUTES_IN_AN_HOUR))
