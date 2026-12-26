from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Context, Decimal
import re

from charts.numbers import UNICODE_MINUS
from core.currencies import CURRENCY_SYMBOLS, MINOR_UNIT_DIGITS, SYMBOL_LOCALES, WON_SUFFIX, WRITTEN_CURRENCIES, currency_code, minor_unit_digits
from schemas.typed_values import NUMBER_TYPES, parse_number, with_unit
from sheet.declared.vocabulary import MOMENT_TYPES
from sheet.workbook.cell_values import DISPLAYED_NUMBER, MAXIMUM_SIGNIFICANT_DIGITS


MAXIMUM_DECIMALS = 6
FINEST_DECIMALS = 10
COMPUTED_DECIMALS = 1
MOST_EXACT_DECIMALS = 2
UNNOTICED_ROUNDING = Decimal("0.01")
NOTHING_DUE = "–"
OWN_DECIMALS = "[>=1000]#,##0;General"
SMALLEST_GROUPED = 1000
NAMED_CURRENCIES = frozenset((*CURRENCY_SYMBOLS, *MINOR_UNIT_DIGITS))
WON = "KRW"
LOCALE_SYMBOL = re.compile(r"\[\$([^\]-]+)-[^\]]*\]")
LEADING_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
RATE_UNIT = re.compile(r"(?P<paid>\S+?)\s*(?:/|\bper\b)\s*(?P<each>\S.*)")
MOST_TELLING_DECIMALS = 4
TELLING_DIGITS = 2
SIGNIFICANT_DIGITS = 3


@dataclass(frozen=True)
class Unit:
    type: str
    name: str = ""

    @property
    def is_number(self) -> bool:
        return self.type in NUMBER_TYPES

    @property
    def money(self) -> str | None:
        code = currency_code(self.name.partition("/")[0])
        return code if self.type == "amount" or code in NAMED_CURRENCIES else None

    @property
    def currency(self) -> str | None:
        return self.money if self.type == "amount" else None

    @property
    def each(self) -> str:
        return self.name.partition("/")[2] if self.currency else ""

    @property
    def without_rate(self) -> Unit:
        return Unit(self.type, self.currency) if self.each else self


TEXT, DATE, TIME = map(Unit, ("text", *MOMENT_TYPES))


@dataclass(frozen=True)
class NumberFormat:
    digits: str
    symbol: str = ""
    suffix: str = ""
    nothing: str = ""
    mark: str = ""
    is_signed: bool = True
    keeps_own_decimals: bool = False

    @property
    def code(self) -> str:
        if not self.is_signed:
            return self.digits
        if self.keeps_own_decimals and not self.mark:
            return OWN_DECIMALS
        shown = f"{self.symbol}{self.digits}{self.suffix}{self.mark}"
        return ";".join(section for section in (shown, f'"{UNICODE_MINUS}"{shown}', self.nothing) if section)

    @property
    def decimals(self) -> int:
        return len(self.digits.partition(".")[2])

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


def declared_unit(value_type: str, name: str) -> Unit:
    paid, each = rate_parts(name.strip())
    unit = Unit(value_type, paid)
    return Unit(value_type, "/".join(part for part in (unit.currency, each) if part)) if unit.currency else Unit(value_type, name.strip())


def rate_parts(name: str) -> tuple[str, str]:
    rate = RATE_UNIT.fullmatch(name)
    return (rate["paid"], rate["each"]) if rate else (name, "")


def written_number(text: str) -> tuple[Decimal, Unit | None] | None:
    match = DISPLAYED_NUMBER.fullmatch(text.strip())
    if match is not None:
        return displayed_value(match), displayed_unit(match)
    leading = LEADING_NUMBER.match(text.strip())
    name = text.strip()[leading.end():].strip() if leading else ""
    if leading is None or any(character.isdigit() for character in name):
        return None
    return parse_number(leading.group(), text), trailing_unit(name)


def figures_in(text: str) -> set[tuple[Decimal, Unit | None]]:
    return {(abs(displayed_value(match)), displayed_unit(match)) for match in DISPLAYED_NUMBER.finditer(text)}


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
    paid, _ = rate_parts(name)
    is_currency = paid in WRITTEN_CURRENCIES or paid in CURRENCY_SYMBOLS or paid == WON
    return declared_unit("amount" if is_currency else "quantity", name)


def fraction_digits(value: Decimal) -> int:
    return max(0, -round(value, FINEST_DECIMALS).normalize(Context(prec=MAXIMUM_SIGNIFICANT_DIGITS)).as_tuple().exponent)


def given_decimals(unit: Unit, values: list[Decimal]) -> int:
    scale = 100 if unit.type == "percent" else 1
    needed = min(max((fraction_digits(value * scale) for value in values), default=0), MAXIMUM_DECIMALS)
    return max(needed, minor_unit_digits(unit.currency)) if needed and unit.currency else needed


def computed_decimals(unit: Unit, values: list[Decimal], given: int = 0) -> int:
    if unit.type == "percent":
        return max(COMPUTED_DECIMALS, given)
    smallest = minor_unit_digits(unit.money) if unit.money else exact_decimals(values)
    telling = max(telling_decimals(values), 0 if unit.money else decimals_apart(values))
    is_whole = all(round(value, smallest) == round(value) for value in values) and not telling
    return given if is_whole else max(given, smallest, telling)


def decimals_apart(values: list[Decimal]) -> int:
    different = set(values)
    if len(different) < 2:
        return 0
    finest = min(max(TELLING_DIGITS - 1 - (max(different) - min(different)).adjusted(), 0), MAXIMUM_DECIMALS)
    return next((decimals for decimals in range(finest) if len({round(value, decimals) for value in different}) == len(different)), finest)


def telling_decimals(values: list[Decimal]) -> int:
    sizes = [abs(value) for value in values if value]
    if not sizes or max(sizes) >= 1:
        return 0
    return min(TELLING_DIGITS - 1 - min(sizes).adjusted(), MOST_TELLING_DECIMALS, max(map(fraction_digits, sizes)))


def exact_decimals(values: list[Decimal]) -> int:
    digits = max(map(fraction_digits, values), default=0)
    if digits <= MOST_EXACT_DECIMALS:
        return digits
    return min(max(SIGNIFICANT_DIGITS - 1 - max(map(abs, values)).adjusted(), COMPUTED_DECIMALS), digits)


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


def shows_own_decimals(unit: Unit, values: list[Decimal]) -> bool:
    are_counts = unit.type == "quantity" and not unit.name
    places = [fraction_digits(value) for value in values]
    are_measured_alike = 2 * places.count(max(places, default=0)) > len(places)
    return are_counts and any(places) and 0 in places and not are_measured_alike and all(abs(value) < SMALLEST_GROUPED for value in values if value % 1)


def labelled_format(unit: Unit, decimals: int, language: str) -> NumberFormat:
    digits = number_format(unit, decimals)
    if not unit.name or unit.type == "percent":
        return digits
    each = f'"/{unit.each}"' if unit.each else ""
    if unit.currency in CURRENCY_SYMBOLS:
        return replace(digits, suffix=each)
    if unit.currency and unit_label(unit.without_rate, language) == unit.currency:
        return replace(digits, symbol=f'"{unit.currency} "', suffix=each)
    return replace(digits, suffix='"' + with_unit("", unit_label(unit, language)).replace('"', "") + '"')


def unit_label(unit: Unit, language: str) -> str:
    _, per, each = unit.name.partition("/")
    return f"{WON_SUFFIX}{per}{each}" if language == "ko" and unit.money == WON else unit.name


def shared_unit(units: Iterable[Unit], runs_down: bool) -> Unit | None:
    counted = [unit for unit in units if unit.is_number and unit.type != "percent"]
    named = Counter(unit for unit in counted if unit.name)
    leading = max(named, key=lambda unit: (named[unit], unit.type == "amount"), default=None)
    is_true_of_the_rest = all(unit.name for unit in counted) if runs_down else len(set(counted)) == 1
    return leading if leading is None or leading.currency in CURRENCY_SYMBOLS or is_true_of_the_rest else None


def caption_unit(unit: Unit | None, units: Iterable[tuple[str, Unit]], language: str) -> str:
    if unit is None or unit.currency in CURRENCY_SYMBOLS or all(names_unit(name, unit_label(unit, language)) for name, other in units if other == unit):
        return ""
    return unit_label(unit, language)


def names_unit(name: str, label: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(label)}(?!\w)", name, re.IGNORECASE) is not None


def header_with_unit(name: str, unit: Unit, language: str) -> str:
    label = unit_label(unit.without_rate if unit.each and names_unit(name, unit.each) else unit, language)
    if unit.type == "percent" or not label or names_unit(name, label):
        return name
    return f"{name} ({label})"
