from __future__ import annotations

from collections.abc import Callable

from schemas.expression import COMPARISONS, PERIOD_FUNCTIONS, Binary, Call, Negate, Number, Path
from sheet.declared.source_tables import Column, SourceTable
from sheet.declared.units import Unit
from sheet.declared.vocabulary import COMBINED_BY, COUNTED


PRECEDENCE = {**dict.fromkeys(COMPARISONS, 0), "+": 1, "-": 1, "*": 2, "/": 2}
UNARY_PRECEDENCE = 3
SHEET_FUNCTIONS = {"floor": "ROUNDDOWN({0},0)", "round": "ROUND({0},{1})", "if": "IF({0},{1},{2})", "min": "MIN({all})", "max": "MAX({all})", "payment": "-PMT({all})"}


def criteria_text(criteria: list[tuple[str, str]]) -> str:
    return ",".join(f"{range_text},{value}" for range_text, value in criteria)


def records_count(table: SourceTable, criteria: list) -> str:
    return f"COUNTIFS({criteria_text(criteria)})" if criteria else f"ROWS({table.range(table.columns[0].name)})"


def values_count(measure_range: str, criteria: list) -> str:
    return f'COUNTIFS({measure_range},"<>",{criteria_text(criteria)})' if criteria else f"COUNTA({measure_range})"


def combined_formula(measure_range: str, criteria: list, combine: str) -> str:
    count = values_count(measure_range, criteria)
    if combine == COUNTED:
        return f'=IF({count}=0,"",{count})'
    whole, conditional = COMBINED_BY[combine]
    combined = f"{conditional}({measure_range},{criteria_text(criteria)})" if criteria else f"{whole}({measure_range})"
    return f'=IF({count}=0,"",{combined})'


def is_complete(table: SourceTable, column: Column, criteria: list) -> str:
    return f"{values_count(table.range(column.name), criteria)}={records_count(table, criteria)}"


def change_formula(function: str, current: str, previous: str, conditions: list[str]) -> str:
    computed = f'IF({previous}=0,"",{current}/{previous}-1)' if function == "percentChange" else f"{current}-{previous}"
    return f'=IF(AND({",".join([*conditions, f"ISNUMBER({current})", f"ISNUMBER({previous})"])}),{computed},"")'


def share_formula(part: str, whole: str) -> str:
    return f'=IF(AND(ISNUMBER({part}),ISNUMBER({whole})),IF({whole}=0,"",{part}/{whole}),"")'


def precedence(expression) -> int:
    if isinstance(expression, Binary):
        return PRECEDENCE[expression.operator]
    if isinstance(expression, Negate) or isinstance(expression, Call) and expression.function == "payment":
        return UNARY_PRECEDENCE
    return UNARY_PRECEDENCE + 1


def excel_text(expression, call_text: Callable[[Call], str | None], cell_of: Callable[[str], str]) -> str:
    def written(part) -> str:
        return excel_text(part, call_text, cell_of)

    def within(part, lowest: int) -> str:
        return f"({written(part)})" if precedence(part) < lowest else written(part)

    if isinstance(expression, Number):
        return format(expression.value, "f")
    if isinstance(expression, Path):
        return cell_of(expression.name)
    if isinstance(expression, Negate):
        return f"-{within(expression.operand, UNARY_PRECEDENCE + 1)}"
    if isinstance(expression, Binary):
        level = PRECEDENCE[expression.operator]
        return f"{within(expression.left, level)}{expression.operator}{within(expression.right, level + 1)}"
    own_text = call_text(expression)
    if own_text is not None:
        return own_text
    arguments = [written(argument) for argument in expression.arguments]
    return SHEET_FUNCTIONS[expression.function].format(*arguments, all=",".join(arguments))


def denominators(expression) -> list:
    if isinstance(expression, Binary):
        own = [expression.right] if expression.operator == "/" and not is_nonzero_number(expression.right) else []
        return own + denominators(expression.left) + denominators(expression.right)
    if isinstance(expression, Negate):
        return denominators(expression.operand)
    if isinstance(expression, Call):
        return [denominator for argument in expression.arguments for denominator in denominators(argument)]
    return []


def is_nonzero_number(expression) -> bool:
    return isinstance(expression, Number) and expression.value != 0


def guarded(body: str, zero_cells: list[str], blank_conditions: list[str]) -> str:
    checked = f'IF({any_of([f"{cell}=0" for cell in zero_cells])},"",{body})' if zero_cells else body
    return f'=IF({any_of(blank_conditions)},"",{checked})' if blank_conditions else f"={checked}"


def any_of(conditions: list[str]) -> str:
    return conditions[0] if len(conditions) == 1 else f"OR({','.join(conditions)})"


def result_unit(expression, unit_of: Callable[[str], Unit]) -> Unit | None:
    if isinstance(expression, Path):
        return unit_of(expression.name)
    if isinstance(expression, Negate):
        return result_unit(expression.operand, unit_of)
    if isinstance(expression, Binary):
        return combined_unit(expression.operator, result_unit(expression.left, unit_of), result_unit(expression.right, unit_of))
    if isinstance(expression, Call):
        return call_unit(expression, unit_of)
    return None


def call_unit(expression: Call, unit_of: Callable[[str], Unit]) -> Unit | None:
    if expression.function == "payment":
        return result_unit(expression.arguments[-1], unit_of)
    carrying = expression.arguments[1:] if expression.function in ("if", *PERIOD_FUNCTIONS) else expression.arguments[:1] if expression.function in ("round", "floor") else expression.arguments
    return next((unit for unit in (result_unit(argument, unit_of) for argument in carrying) if unit is not None), None)


def combined_unit(symbol: str, left: Unit | None, right: Unit | None) -> Unit | None:
    if symbol == "/":
        return ratio_unit(left, right)
    if left is None or right is None:
        return left or right
    if symbol == "*":
        return next((unit for unit in (left, right) if unit.type == "amount"), next((unit for unit in (left, right) if unit.type == "quantity"), left))
    return next((unit for unit in (left, right) if unit.type != "percent"), left)


def ratio_unit(left: Unit | None, right: Unit | None) -> Unit | None:
    if right is None or left is None:
        return left or Unit("quantity")
    if left == right:
        return Unit("percent")
    return left if left.type != "quantity" and left.type != right.type or right.type == "percent" else Unit("quantity")

