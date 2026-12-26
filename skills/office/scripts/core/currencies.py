from __future__ import annotations

import re


CURRENCY_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}
WON_SUFFIX = "원"
WRITTEN_CURRENCIES = {symbol: code for code, symbol in CURRENCY_SYMBOLS.items()} | {"₩": "KRW", WON_SUFFIX: "KRW"}
# [MS-LCID] language codes, and 2 for the euro of no one country, as Excel writes it in [$€-2]
SYMBOL_LOCALES = {"USD": "409", "EUR": "2", "GBP": "809", "JPY": "411"}
CURRENCY_CODE = re.compile(r"[A-Za-z]{3}")
DEFAULT_MINOR_UNIT_DIGITS = 2
# ISO 4217 list one, the minor unit column
MINOR_UNIT_DIGITS = {
    **dict.fromkeys(("BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF"), 0),
    **dict.fromkeys(("BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"), 3),
}


def currency_code(unit: str) -> str | None:
    written = unit.strip()
    if written in WRITTEN_CURRENCIES:
        return WRITTEN_CURRENCIES[written]
    return written.upper() if CURRENCY_CODE.fullmatch(written) else None


def written_unit(unit: str, language: str) -> str:
    return WON_SUFFIX if language == "ko" and unit == "KRW" else CURRENCY_SYMBOLS.get(unit, unit)


def minor_unit_digits(code: str) -> int:
    return MINOR_UNIT_DIGITS.get(code, DEFAULT_MINOR_UNIT_DIGITS)
