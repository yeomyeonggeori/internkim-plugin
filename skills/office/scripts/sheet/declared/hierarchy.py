from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from schemas.expression import Binary, Call, Negate, Path
from sheet.declared.units import Unit


FEWEST_RANKED_LINES = 3
FEWEST_ADDED_LINES = 2
ROUNDING_FUNCTIONS = ("round", "floor", "ROUNDUP", "ROUNDDOWN", "CEILING", "FLOOR", "MROUND", "INT")


@dataclass(frozen=True)
class LineLevel:
    name: str
    indent: int = 0


DETAIL = LineLevel("detail", indent=1)
LINE = LineLevel("line")
SUBTOTAL = LineLevel("subtotal")
RESULT = LineLevel("result")
TOTAL = LineLevel("total")


def added_terms(expression, is_added: bool = True) -> list[tuple[bool, object]]:
    if isinstance(expression, Binary) and expression.operator in ("+", "-"):
        return added_terms(expression.left, is_added) + added_terms(expression.right, is_added == (expression.operator == "+"))
    if isinstance(expression, Negate):
        return added_terms(expression.operand, not is_added)
    return [(is_added, expression)]


def lines_added_up(name: str, expressions: Mapping[str, object], units: Mapping[str, Unit]) -> list[tuple[bool, str]]:
    terms = [(is_added, term.name) for is_added, term in added_terms(expressions[name]) if isinstance(term, Path)]
    return [(is_added, other) for is_added, other in terms if other in expressions and units[other] == units[name]]


def line_levels(expressions: Mapping[str, object], units: Mapping[str, Unit], read_in: Mapping[str, set[str]]) -> dict[str, LineLevel]:
    if len(expressions) < FEWEST_RANKED_LINES:
        return dict.fromkeys(expressions, LINE)
    added = {name: lines_added_up(name, expressions, units) for name in expressions}
    sums = {name for name, terms in added.items() if len(terms) >= FEWEST_ADDED_LINES}
    results = [name for name in expressions if units[name].type != "percent" and read_in[name] and not is_shared_out(expressions[name]) and not any(name in read_in[other] for other in expressions if units[other].type != "percent")]
    levels = dict.fromkeys(expressions, LINE) | dict.fromkeys(lines_added_together(added, sums.union(results)), DETAIL)
    return levels | dict.fromkeys(sums, SUBTOTAL) | dict.fromkeys(results, RESULT) | dict.fromkeys(results[-1:], TOTAL)


def list_levels(expressions: Mapping[str, object], units: Mapping[str, Unit], read_in: Mapping[str, set[str]]) -> dict[str, LineLevel]:
    *_, last = units
    levels = line_levels(expressions, units, read_in)
    gathered = {name: LINE if level in (RESULT, TOTAL) and len(read_in[name]) < FEWEST_ADDED_LINES else level for name, level in levels.items()}
    return {name: RESULT if level == TOTAL and name != last else level for name, level in gathered.items()}


def is_shared_out(expression) -> bool:
    if isinstance(expression, Call) and expression.function in ROUNDING_FUNCTIONS:
        return is_shared_out(expression.arguments[0])
    return isinstance(expression, Binary) and expression.operator == "/"


def lines_added_together(added: Mapping[str, list[tuple[bool, str]]], sums: set[str]) -> set[str]:
    together = set()
    for terms in added.values():
        for sign in (True, False):
            lines = {name for is_added, name in terms if is_added == sign and name not in sums}
            together |= lines if len(lines) >= FEWEST_ADDED_LINES else set()
    return together
