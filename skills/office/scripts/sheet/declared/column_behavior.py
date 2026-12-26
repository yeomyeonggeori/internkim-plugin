from __future__ import annotations

from collections.abc import Callable, Iterator

from schemas.expression import Binary, Call, Negate, Path
from sheet.declared.hierarchy import CARRYING_FUNCTIONS, added_terms
from sheet.declared.vocabulary import ADDS_UP, CELLS, FIXED, LATEST, RATIO, STANDS_ALONE


ADDED_FUNCTIONS = ("sum", "count", "SUMIFS", "SUMIF", "COUNTIFS", "COUNTIF", "SUMPRODUCT")
FIRST_CRITERION = {"SUMIFS": 2, "COUNTIFS": 1, "SUMIF": 1, "COUNTIF": 1}

BehaviorOf = Callable[[str], str]


def nodes_in(expression) -> Iterator:
    yield expression
    parts = expression.arguments if isinstance(expression, Call) else (expression.left, expression.right) if isinstance(expression, Binary) else (expression.operand,) if isinstance(expression, Negate) else ()
    for part in parts:
        yield from nodes_in(part)


def behavior_of(expression, behavior_of_name: BehaviorOf, is_own: Callable[[str], bool]) -> str:
    if any(isinstance(node, Call) and node.function in ("previous", LATEST) for node in nodes_in(expression)):
        return STANDS_ALONE
    behavior = combined_behavior(expression, behavior_of_name, is_own)
    if behavior == RATIO and not is_ratio_of_totals(expression, behavior_of_name):
        return STANDS_ALONE
    return ADDS_UP if behavior == FIXED else behavior


def combined_behavior(expression, behavior_of_name: BehaviorOf, is_own: Callable[[str], bool]) -> str:
    def inner(part) -> str:
        return combined_behavior(part, behavior_of_name, is_own)

    if isinstance(expression, Path):
        return behavior_of_name(expression.name)
    if isinstance(expression, Negate):
        return inner(expression.operand)
    if isinstance(expression, Call):
        return behavior_of_call(expression, inner, is_own)
    if not isinstance(expression, Binary):
        return FIXED
    return behavior_of_operation(expression.operator, inner(expression.left), inner(expression.right))


def behavior_of_operation(symbol: str, left: str, right: str) -> str:
    both = {left, right}
    if both == {FIXED}:
        return FIXED
    if symbol == "/":
        return RATIO if both == {ADDS_UP} or left == RATIO and right == FIXED else ADDS_UP if left == ADDS_UP else STANDS_ALONE
    if symbol in ("+", "-", "*") and ADDS_UP in both:
        return ADDS_UP
    is_kept = symbol in ("+", "-") and both <= {RATIO, FIXED} or symbol == "*" and both == {RATIO, FIXED}
    return RATIO if is_kept else STANDS_ALONE


def reads_own(expression, is_own: Callable[[str], bool]) -> bool:
    return any(isinstance(node, Path) and is_own(node.name) for node in nodes_in(expression))


def behavior_of_call(call: Call, inner: Callable, is_own: Callable[[str], bool]) -> str:
    if any(isinstance(argument, Call) and argument.function == CELLS for argument in call.arguments):
        return ADDS_UP if call.function in ("sum", "count", "COUNT", "COUNTA", *ADDED_FUNCTIONS) else STANDS_ALONE
    if call.function in ADDED_FUNCTIONS:
        if not reads_own(call.arguments[0], is_own):
            return ADDS_UP
        criteria = call.arguments[FIRST_CRITERION[call.function]::2] if call.function in FIRST_CRITERION else ()
        is_same_in_every_row = call.function != "SUMPRODUCT" and not any(reads_own(criterion, is_own) for criterion in criteria)
        return FIXED if is_same_in_every_row else STANDS_ALONE
    if call.function not in CARRYING_FUNCTIONS or call.function in ("min", "max") and len(call.arguments) == 1:
        return STANDS_ALONE
    carried = {inner(argument) for argument in call.arguments[CARRYING_FUNCTIONS[call.function]:]}
    return ADDS_UP if ADDS_UP in carried else FIXED if carried == {FIXED} else STANDS_ALONE


def is_ratio_of_totals(expression, behavior_of_name: BehaviorOf) -> bool:
    if is_fixed(expression, behavior_of_name):
        return True
    if isinstance(expression, Path):
        return behavior_of_name(expression.name) == RATIO
    if isinstance(expression, Negate):
        return is_ratio_of_totals(expression.operand, behavior_of_name)
    if not isinstance(expression, Binary):
        return False
    if expression.operator == "/" and is_sum_of_columns(expression.left, behavior_of_name) and is_sum_of_columns(expression.right, behavior_of_name):
        return True
    return is_ratio_of_totals(expression.left, behavior_of_name) and is_ratio_of_totals(expression.right, behavior_of_name)


def is_sum_of_columns(expression, behavior_of_name: BehaviorOf) -> bool:
    if isinstance(expression, Path):
        return behavior_of_name(expression.name) == ADDS_UP
    if isinstance(expression, Negate):
        return is_sum_of_columns(expression.operand, behavior_of_name)
    if not isinstance(expression, Binary):
        return False
    left, right = (is_sum_of_columns(part, behavior_of_name) for part in (expression.left, expression.right))
    if expression.operator in ("+", "-"):
        return left and right
    is_scaled = left and is_fixed(expression.right, behavior_of_name)
    return is_scaled or expression.operator == "*" and right and is_fixed(expression.left, behavior_of_name)


def is_fixed(expression, behavior_of_name: BehaviorOf) -> bool:
    nodes = list(nodes_in(expression))
    return not any(isinstance(node, Call) for node in nodes) and all(behavior_of_name(node.name) == FIXED for node in nodes if isinstance(node, Path))


def multiplied_names(expression) -> Iterator[set[str]]:
    products = [node for node in nodes_in(expression) if isinstance(node, Binary) and node.operator == "*"]
    for product in products:
        yield {term.name for factor in factors(product) for _, term in added_terms(factor) if isinstance(term, Path)}


def factors(expression) -> list:
    if isinstance(expression, Binary) and expression.operator == "*":
        return factors(expression.left) + factors(expression.right)
    return [expression]
