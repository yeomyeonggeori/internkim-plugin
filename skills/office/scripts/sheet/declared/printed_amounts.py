from __future__ import annotations

from decimal import Decimal

from core.currencies import minor_unit_digits
from schemas.expression import Binary, Call, Negate, Number
from sheet.declared.hierarchy import ROUNDING_FUNCTIONS


AVERAGING_FUNCTIONS = ("average", "AVERAGEIFS")
DIVIDING_OPERATORS, ADDING_OPERATORS = ("*", "/"), ("+", "-")


def rounded_as_printed(expression, currency: str):
    return Call("round", (expression, Number(Decimal(minor_unit_digits(currency))))) if makes_fractions(expression) else expression


def makes_fractions(expression) -> bool:
    if isinstance(expression, Call):
        return expression.function in AVERAGING_FUNCTIONS or expression.function not in ROUNDING_FUNCTIONS and any(map(makes_fractions, expression.arguments))
    if isinstance(expression, Negate):
        return makes_fractions(expression.operand)
    if not isinstance(expression, Binary):
        return False
    return expression.operator in DIVIDING_OPERATORS or expression.operator in ADDING_OPERATORS and (makes_fractions(expression.left) or makes_fractions(expression.right))
