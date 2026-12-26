from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

from core.currencies import WRITTEN_CURRENCIES


CURRENCY = rf"(?:[A-Z]{{0,3}}(?:{'|'.join(map(re.escape, WRITTEN_CURRENCIES))}))?"
DIGITS = r"\d+(?:,\d+)*(?:\.\d+)?"
SINGLE_NUMBER = rf"[-+−±]?\s*{CURRENCY}\s*{DIGITS}"
CONTINUED_NUMBER = rf"(?:\s?[조억만천]\s?{DIGITS}|\s?[:~–/-]\s?{DIGITS})*"
NUMBER = re.compile(rf"{SINGLE_NUMBER}{CONTINUED_NUMBER}")
PHRASE = re.compile(rf"(?:(?P<qualifier>[^\W\d_]\D*?)\s+)?(?P<number>{NUMBER.pattern})(?P<unit>\D*(?:\([^()]*\))?)")
AMOUNT = re.compile(rf"(?P<sign>[-+−]?)\s*{CURRENCY}\s*(?P<digits>{DIGITS})")
MINUS_SIGNS = ("-", "−")


@dataclass(frozen=True)
class FigurePhrase:
    qualifier: str
    number: str
    unit: str

    @property
    def text(self) -> str:
        return f"{self.lead_in}{self.number}{self.unit}"

    @property
    def lead_in(self) -> str:
        return f"{self.qualifier} " if self.qualifier else ""

    @property
    def amount(self) -> Decimal | None:
        match = AMOUNT.fullmatch(self.number)
        if match is None:
            return None
        amount = Decimal(match["digits"].replace(",", ""))
        return -amount if match["sign"] in MINUS_SIGNS else amount


def figure_phrase(text: str) -> FigurePhrase:
    match = PHRASE.fullmatch(text.strip())
    return FigurePhrase(match["qualifier"] or "", match["number"], match["unit"]) if match else FigurePhrase("", text.strip(), "")


def holds_a_number(text: str) -> bool:
    return any(character.isdigit() for character in text)


def numbers_in(text: str) -> set[str]:
    return {written_value(number) for number in re.findall(DIGITS, text)}


def written_value(number: str) -> str:
    digits = number.replace(",", "").strip().lstrip("0") or "0"
    return digits.rstrip("0").rstrip(".") if "." in digits else digits
