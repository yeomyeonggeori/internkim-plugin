from __future__ import annotations

GANADA = "가나다라마바사아자차카타파하"
ROMAN_NUMERALS = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))


def roman(value: int) -> str:
    result = ""
    for amount, numeral in ROMAN_NUMERALS:
        while value >= amount:
            result += numeral
            value -= amount
    return result
