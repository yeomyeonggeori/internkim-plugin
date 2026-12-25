from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Context, Decimal
import re

from charts.numbers import UNICODE_MINUS
from core.currencies import CURRENCY_SYMBOLS, SYMBOL_LOCALES, WRITTEN_CURRENCIES, currency_code, minor_unit_digits
from schemas.typed_values import NUMBER_TYPES, parse_number, with_unit
from sheet.workbook.cell_values import DISPLAYED_NUMBER, MAXIMUM_SIGNIFICANT_DIGITS


MAXIMUM_DECIMALS = 6
COMPUTED_DECIMALS = 1
MOST_EXACT_DECIMALS = 2
UNNOTICED_ROUNDING = Decimal("0.01")
NOTHING_DUE = "–"
WON = "KRW"
WON_SUFFIX = "원"
LOCALE_SYMBOL = re.compile(r"\[\$([^\]-]+)-[^\]]*\]")
LEADING_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


@dataclass(frozen=True)
class Unit:
    type: str
    name: str = ""

    @property
    def is_number(self) -> bool:
        return self.type in NUMBER_TYPES

    @property
    def currency(self) -> str | None:
        return currency_code(self.name) if self.type == "amount" else None


TEXT, DATE = Unit("text"), Unit("date")


@dataclass(frozen=True)
class NumberFormat:
    digits: str
    symbol: str = ""
    suffix: str = ""
    nothing: str = ""
    mark: str = ""
    is_signed: bool = True

    @property
    def code(self) -> str:
        if not self.is_signed:
            return self.digits
        shown = f"{self.symbol}{self.digits}{self.suffix}{self.mark}"
        return ";".join(section for section in (shown, f'"{UNICODE_MINUS}"{shown}', self.nothing) if section)

    @property
    def spoken(self) -> str:
        literal = LOCALE_SYMBOL.sub(lambda symbol: f'"{symbol.group(1)}"', self.symbol)
        return replace(self, symbol=literal).code.replace('""', "")

    @property
    def bare(self) -> NumberFormat:
        return replace(self, symbol="")

    def marked(self, mark: str) -> NumberFormat:
        return replace(self, mark=f'"{mark}"')

    @property
    def unmarked(self) -> NumberFormat:
        return replace(self, mark="")


DAY_FORMAT = NumberFormat("yyyy-mm-dd", is_signed=False)


def declared_unit(value_type: str, name: str) -> Unit:
    unit = Unit(value_type, name.strip())
    return Unit(value_type, unit.currency) if unit.currency else unit


def written_number(text: str) -> tuple[Decimal, Unit | None] | None:
    match = DISPLAYED_NUMBER.fullmatch(text.strip())
    if match is not None:
        return displayed_value(match), displayed_unit(match)
    leading = LEADING_NUMBER.match(text.strip())
    name = text.strip()[leading.end():].strip() if leading else ""
    if leading is None or any(character.isdigit() for character in name):
        return None
    return parse_number(leading.group(), text), trailing_unit(name)


def displayed_value(match) -> Decimal:
    value = Decimal(match["digits"].replace(",", "") + (match["fraction"] or ""))
    signed = -value if match["open"] or match["sign"] else value
    return signed / 100 if match["percent"] else signed


def displayed_unit(match) -> Unit | None:
    if match["percent"]:
        return Unit("percent")
    written = match["currency"] or match["unit"]
    return Unit("amount", WRITTEN_CURRENCIES[written]) if written else None


def trailing_unit(name: str) -> Unit:
    is_currency = name in WRITTEN_CURRENCIES or name in CURRENCY_SYMBOLS or name == WON
    return declared_unit("amount" if is_currency else "quantity", name)


def fraction_digits(value: Decimal) -> int:
    return max(0, -value.normalize(Context(prec=MAXIMUM_SIGNIFICANT_DIGITS)).as_tuple().exponent)


def given_decimals(unit: Unit, values: list[Decimal]) -> int:
    scale = 100 if unit.type == "percent" else 1
    needed = min(max((fraction_digits(value * scale) for value in values), default=0), MAXIMUM_DECIMALS)
    return max(needed, minor_unit_digits(unit.currency)) if needed and unit.currency else needed


def computed_decimals(unit: Unit, values: list[Decimal], given: int = 0) -> int:
    if unit.type == "percent":
        return max(COMPUTED_DECIMALS, given)
    smallest = minor_unit_digits(unit.currency) if unit.currency else exact_decimals(values)
    is_whole = all(round(value, smallest) == round(value) for value in values)
    return given if is_whole else max(given, smallest)


def exact_decimals(values: list[Decimal]) -> int:
    digits = max(map(fraction_digits, values), default=0)
    return digits if digits <= MOST_EXACT_DECIMALS else COMPUTED_DECIMALS


def projected_decimals(unit: Unit, values: list[Decimal], given: int) -> int:
    is_unnoticed = all(abs(value - round(value, given)) <= abs(value) * UNNOTICED_ROUNDING for value in values)
    return given if is_unnoticed else computed_decimals(unit, values, given)


def projected_amount_format(unit: Unit, decimals: int) -> NumberFormat:
    return replace(number_format(unit, decimals), nothing=f'"{NOTHING_DUE}"')


def number_format(unit: Unit, decimals: int) -> NumberFormat:
    places = "." + "0" * decimals if decimals else ""
    if unit.type == "percent":
        return NumberFormat(f"0{places}%")
    symbol = f"[${CURRENCY_SYMBOLS[unit.currency]}-{SYMBOL_LOCALES[unit.currency]}]" if unit.currency in CURRENCY_SYMBOLS else ""
    return NumberFormat(f"#,##0{places}", symbol)


def labelled_format(unit: Unit, decimals: int, language: str) -> NumberFormat:
    digits = number_format(unit, decimals)
    if not unit.name or unit.type == "percent" or unit.currency in CURRENCY_SYMBOLS:
        return digits
    if unit.currency and unit_label(unit, language) == unit.currency:
        return replace(digits, symbol=f'"{unit.currency} "')
    return replace(digits, suffix='"' + with_unit("", unit_label(unit, language)).replace('"', "") + '"')


def unit_label(unit: Unit, language: str) -> str:
    return WON_SUFFIX if unit.currency == WON and language == "ko" else unit.name


def shared_unit(units: Iterable[Unit]) -> Unit | None:
    named = Counter(unit for unit in units if unit.name and unit.type != "percent")
    return max(named, key=lambda unit: (named[unit], unit.type == "amount"), default=None)


def caption_unit(unit: Unit | None, units: Iterable[tuple[str, Unit]], language: str) -> str:
    if unit is None or unit.currency in CURRENCY_SYMBOLS or all(names_unit(name, unit_label(unit, language)) for name, other in units if other == unit):
        return ""
    return unit_label(unit, language)


def names_unit(name: str, label: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(label)}(?!\w)", name, re.IGNORECASE) is not None


def header_with_unit(name: str, unit: Unit, language: str) -> str:
    label = unit_label(unit, language)
    if unit.type == "percent" or not label or names_unit(name, label):
        return name
    return f"{name} ({label})"
