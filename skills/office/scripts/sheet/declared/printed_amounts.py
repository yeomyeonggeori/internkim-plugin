from __future__ import annotations

from decimal import Decimal

from core.currencies import minor_unit_digits
from schemas.expression import COMPARISONS, Binary, Call, Number
from sheet.declared.column_behavior import nodes_in
from sheet.declared.hierarchy import ROUNDING_FUNCTIONS
from sheet.declared.row_formulas import AGGREGATES, rewritten


GATHERING_FUNCTIONS = (*AGGREGATES, "SUMPRODUCT")
AVERAGING_FUNCTIONS = ("average", "AVERAGEIFS")


def rounded_as_printed(expression, currency: str):
    def rounded(part):
        if isinstance(part, Binary) and part.operator in COMPARISONS or isinstance(part, Call) and part.function in ROUNDING_FUNCTIONS:
            return part
        if makes_fractions(part):
            return Call("round", (part, Number(Decimal(minor_unit_digits(currency)))))
        return part if isinstance(part, Call) and part.function in GATHERING_FUNCTIONS else None

    return rewritten(expression, rounded)


def makes_fractions(expression) -> bool:
    if isinstance(expression, Call):
        return expression.function in AVERAGING_FUNCTIONS or expression.function in GATHERING_FUNCTIONS and any(makes_fractions(node) for node in nodes_in(expression.arguments[0]))
    return isinstance(expression, Binary) and expression.operator in ("*", "/")
