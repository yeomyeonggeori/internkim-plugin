from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re

from core.numerals import GANADA, roman


SECTIONS_NUMBERED_MINIMUM = 3
ROMAN_MAXIMUM = 20
MARK = r"(?:[.)]\s+|\s*[—–:]\s+|\s+-\s+)"
DECIMAL = r"\d{1,2}(?:[.-]\d{1,2})*"
SYMBOLS = {chr(start + offset): offset + 1 for start, count in ((0x2160, 12), (0x2460, 20)) for offset in range(count)}
ROMANS = {roman(value): value for value in range(1, ROMAN_MAXIMUM + 1)}
WRITTEN = re.compile(rf"\(?(?P<count>{DECIMAL}|[A-Z]{{1,5}}|[{GANADA}])(?:(?P<mark>{MARK})|\s+)(?P<text>\S.*)", re.DOTALL)
SYMBOL_WRITTEN = re.compile(rf"(?P<count>[{''.join(SYMBOLS)}])(?P<mark>[.)]?\s*)(?P<text>\S.*)", re.DOTALL)
LABELLED = re.compile(rf"[^\W\d_]+\s+(?P<count>{DECIMAL}|[A-Z]{{1,5}})(?:{MARK}.*|[.:]?)", re.DOTALL)
DIGITS = re.compile(r"\d+")
ORDINAL_ENDING = re.compile(r"(?<=\d)(?:st|nd|rd|th)\b")
DECIMALS, ROMAN, LETTERS, SYLLABLES = "decimal", "roman", "letter", "syllable"


@dataclass(frozen=True)
class WrittenNumber:
    count: str
    value: tuple[int, ...]
    text: str
    is_marked: bool


def section_numbers(headings: list[str]) -> list[tuple[str, str]]:
    written = [readings(heading) for heading in headings]
    series = [[numbers.get(alphabet) for numbers in written] for alphabet in (DECIMALS, ROMAN, LETTERS, SYLLABLES)]
    own = max((numbers for numbers in series if is_a_series([number for number in numbers if number])), key=lambda numbers: len(numbers) - numbers.count(None), default=None)
    if own:
        return [(number.count, number.text) if number else ("", heading) for number, heading in zip(own, headings)]
    marked = [numbers for numbers in written if any(number.is_marked for number in numbers.values())]
    if len(headings) < SECTIONS_NUMBERED_MINIMUM or len(marked) > 1 or any(DECIMALS in numbers for numbers in marked) or count_in_their_words(headings):
        return [("", heading) for heading in headings]
    counts = iter(range(1, len(headings) + 1))
    return [("" if is_labelled(heading) else str(next(counts)), heading) for heading in headings]


def without_its_number(heading: str) -> str:
    number = readings(heading).get(DECIMALS)
    return number.text if number and number.is_marked else heading


def readings(heading: str) -> dict[str, WrittenNumber]:
    found = SYMBOL_WRITTEN.fullmatch(heading) or WRITTEN.fullmatch(heading)
    if not found:
        return {}
    is_marked = found["mark"] is not None
    values = {alphabet: value for alphabet, value in counted(found["count"]).items() if is_marked or alphabet == DECIMALS}
    return {alphabet: WrittenNumber(found["count"], value, found["text"], is_marked) for alphabet, value in values.items()}


def counted(count: str) -> dict[str, tuple[int, ...]]:
    if count in SYMBOLS:
        return {DECIMALS: (SYMBOLS[count],)}
    if count[0].isdigit():
        return {DECIMALS: tuple(map(int, DIGITS.findall(count)))}
    if count in GANADA:
        return {SYLLABLES: (GANADA.index(count) + 1,)}
    as_roman = {ROMAN: (ROMANS[count],)} if count in ROMANS else {}
    return as_roman | ({LETTERS: (ord(count) - ord("A") + 1,)} if len(count) == 1 else {})


def is_a_series(numbers: list[WrittenNumber]) -> bool:
    values = [number.value for number in numbers]
    if not values or len(set(values)) < len(values):
        return False
    if all(number.is_marked for number in numbers):
        return min(values)[0] <= 1 and (len(values) > 1 or DIGITS.match(numbers[0].count) is not None or numbers[0].count in SYMBOLS)
    return len(values) > 1 and (sorted(values) == [(count,) for count in range(1, len(values) + 1)] or min(values)[0] <= 1 and min(map(len, values)) > 1)


def is_labelled(heading: str) -> bool:
    label = LABELLED.fullmatch(heading)
    return label is not None and bool(counted(label["count"]))


def count_in_their_words(headings: list[str]) -> bool:
    counts: dict[tuple[str, str], set[int]] = defaultdict(set)
    for heading in headings:
        first, second = (*heading.split(), "", "")[:2]
        for before, word in (("", first), (first, second)):
            count = word_count(word, stands_after_a_word=bool(before))
            if count:
                counts[(before, count[0])].add(count[1])
    return any(len(found) > 1 and max(found) - min(found) == len(found) - 1 for found in counts.values())


def word_count(word: str, stands_after_a_word: bool) -> tuple[str, int] | None:
    name = word.split("(")[0].rstrip(".:,")
    digits = DIGITS.search(name)
    if digits:
        shape = DIGITS.sub("#", ORDINAL_ENDING.sub("th", name))
        return (shape, int(digits[0])) if stands_after_a_word or shape != "#" else None
    value = counted(name) if stands_after_a_word and name.isupper() and name.isascii() else {}
    return ("#", next(iter(value.values()))[0]) if value else None
