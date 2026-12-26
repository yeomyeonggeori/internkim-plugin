from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
import re

from core.currencies import WRITTEN_CURRENCIES
from core.figure_phrase import DIGITS, figure_phrase


MINUS = "−"
SQUARED_AND_CUBED = {"2": "²", "3": "³"}
AREA_OR_VOLUME = re.compile(r"(?<=\d)(?P<space>\s?)(?P<length>km|cm|mm|m)(?P<power>[23])(?![\w²³])")
LEADING_MINUS = re.compile(r"^-(?=\s*\D?\s*\d)")
LONG_NUMBER = re.compile(r"\d{5,}")
UNGROUPED = re.compile(r"(?<![\d.,])\d{4,}(?![\d,])")
KOREAN_UNITS = ("원", "명", "개", "건", "곳", "회", "대", "권", "석", "점", "장", "채", "평", "층", "시간", "분", "초", "주", "개월")
LATIN_UNITS = ("km²", "m²", "cm²", "km³", "m³", "cm³", "km", "kg", "cm", "mm", "m", "g", "t", "L", "ml", "kWh", "MWh", "°C")
MEASURED = re.compile(
    rf"(?<![\d.,조억만천])(?<![조억만천]\s)(?P<currency>(?:{'|'.join(map(re.escape, WRITTEN_CURRENCIES))})?)(?P<number>{DIGITS})"
    rf"(?P<unit>\s?(?:[조억만천]\s?)?(?:{'|'.join(sorted(KOREAN_UNITS, key=len, reverse=True))})|\s?(?:{'|'.join(LATIN_UNITS)})(?![\w²³])|\s?%)?"
)
MEASURE = re.compile(rf"[조억만천]?\s?(?:{'|'.join(KOREAN_UNITS)})|{'|'.join(LATIN_UNITS)}|[조억만천]|[KMBkmb]")
SPACES = re.compile(r"\s+")
AMOUNT_CHARACTERS = re.compile(rf"[\d.,\s+±{MINUS}조억만천-]")
NO_VALUE = ("", "–", "-", "—")
SHOWN_NO_VALUE = "–"
UNITS_KEPT_IN_CELLS = ("%",)


@dataclass(frozen=True)
class NumericColumn:
    unit: str
    cells: tuple[str, ...]


def grouped(digits: str) -> str:
    whole, point, fraction = digits.replace(",", "").partition(".")
    return f"{int(whole):,}{point}{fraction}"


def grouped_size(size: str) -> str:
    return UNGROUPED.sub(lambda match: grouped(match.group()), size)


def tidied(text: str) -> str:
    raised = AREA_OR_VOLUME.sub(lambda match: f"{match['space'] or ' '}{match['length']}{SQUARED_AND_CUBED[match['power']]}", text)
    return LEADING_MINUS.sub(MINUS, raised)


def grouped_value(value: str) -> str:
    phrase = figure_phrase(tidied(value))
    if phrase.amount is None:
        return tidied(value)
    return replace(phrase, number=LONG_NUMBER.sub(lambda match: grouped(match.group()), phrase.number)).text


def measured_key(match: re.Match[str]) -> tuple[str, str] | None:
    unit = SPACES.sub("", match["currency"] + (match["unit"] or ""))
    return (match["number"].replace(",", ""), unit) if unit else None


def best_writings(texts: list[str]) -> dict[tuple[str, str], str]:
    writings: dict[tuple[str, str], str] = {}
    for text in texts:
        for match in MEASURED.finditer(text):
            key = measured_key(match)
            if key and (key not in writings or "," in match.group() and "," not in writings[key]):
                writings[key] = match.group()
    return writings


def in_one_writing(texts: list[str]) -> Callable[[str], str]:
    writings = best_writings(texts)

    def rewritten(text: str) -> str:
        return MEASURED.sub(lambda match: writings.get(measured_key(match), match.group()), text)

    return rewritten


def without_amount(cell: str) -> str:
    return AMOUNT_CHARACTERS.sub("", tidied(cell))


def is_measure(unit: str) -> bool:
    return not unit.strip() or unit.startswith(" ") or unit in UNITS_KEPT_IN_CELLS or MEASURE.fullmatch(unit) is not None


def can_follow_each_number(unit: str) -> bool:
    return len(unit.split()) == 1 or MEASURE.fullmatch(unit.strip()) is not None


def as_written(cells: tuple[str, ...]) -> NumericColumn:
    return NumericColumn("", tuple(SHOWN_NO_VALUE if cell in NO_VALUE and cell else cell for cell in cells))


def numeric_column(cells: tuple[str, ...]) -> NumericColumn | None:
    phrases = {cell: figure_phrase(tidied(cell)) for cell in cells if cell not in NO_VALUE}
    if not phrases or not all(phrase.number and phrase.number[-1].isdigit() for phrase in phrases.values()):
        return None
    amounts = {cell: MEASURED.fullmatch(phrase.number.lstrip(f"+-±{MINUS} ")) for cell, phrase in phrases.items()}
    units = {(amounts[cell]["currency"] if amounts[cell] else "", phrase.unit.rstrip()) for cell, phrase in phrases.items()}
    if len(units) != 1 or None in amounts.values():
        return as_written(cells) if len({without_amount(cell) for cell in phrases}) == 1 else None
    currency, unit = units.pop()
    if not is_measure(unit):
        return as_written(cells)
    has_groups = any("," in cell or LONG_NUMBER.search(cell) for cell in phrases)
    kept = unit.strip() if unit.strip() in UNITS_KEPT_IN_CELLS else ""

    def shown(cell: str) -> str:
        if cell in NO_VALUE:
            return SHOWN_NO_VALUE if cell else ""
        sign = tidied(phrases[cell].number)[0] if tidied(phrases[cell].number)[0] in f"+±{MINUS}" else ""
        digits = amounts[cell]["number"]
        return f"{phrases[cell].lead_in}{sign}{grouped(digits) if has_groups else digits}{kept}"

    return NumericColumn("" if kept else f"{currency}{unit}".strip(), tuple(map(shown, cells)))
