from __future__ import annotations

import itertools
import re
import unicodedata


WORD_UNIT_PATTERN = re.compile(r"[A-Za-zÀ-ɏ]([A-Za-zÀ-ɏ]|\s)")
CURRENCY_SYMBOL = "Sc"


def currency_prefix(unit: str) -> str:
    return "".join(itertools.takewhile(lambda character: unicodedata.category(character) == CURRENCY_SYMBOL, unit.strip()))


def unit_after(unit: str) -> str:
    trimmed = unit.strip().removeprefix(currency_prefix(unit)).strip()
    return f" {trimmed}" if WORD_UNIT_PATTERN.match(trimmed) else trimmed


def with_unit(value: str, unit: str) -> str:
    return f"{currency_prefix(unit)}{value}{unit_after(unit)}"
