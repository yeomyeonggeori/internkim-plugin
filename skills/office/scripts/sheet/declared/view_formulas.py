from __future__ import annotations

from collections.abc import Callable

from schemas.expression import COMPARISONS, PERIOD_FUNCTIONS, Binary, Call, Negate, Number, Path, Text, referenced_paths
from schemas.typed_values import NUMBER_TYPES
from sheet.declared.source_tables import Column, SourceTable
from sheet.declared.units import DATE, TEXT, TIME, Unit
from sheet.declared.vocabulary import COMBINED_BY, COUNTED, FOLLOWS, LATEST, LONGEST, MOST_PER_WEEK, PLACE_FROM
from sheet.formulas.functions import stored_function_name


PRECEDENCE = {**dict.fromkeys(COMPARISONS, 0), "&": 1, "+": 2, "-": 2, "*": 3, "/": 3}
UNARY_PRECEDENCE = 4
RESULT_ARGUMENTS = {"if": (1, 2), "round": (0,), "floor": (0,), "previous": (1,), LATEST: (2,), "payment": (2,), **dict.fromkeys(PERIOD_FUNCTIONS, (1,)), "LOOKUP": (2,), "XLOOKUP": (2,), "INDEX": (0,), "SUMIFS": (0,), "AVERAGEIFS": (0,), "MINIFS": (0,), "MAXIFS": (0,), "SUMIF": (2,), "AVERAGEIF": (2,), "CHOOSE": tuple(range(1, 30)), "IFS": tuple(range(1, 60, 2)), "SWITCH": tuple(range(2, 60))}
COUNTING_FUNCTIONS = frozenset((LONGEST, FOLLOWS, MOST_PER_WEEK, *PLACE_FROM.values(), "count", "COUNT", "COUNTA", "COUNTIF", "COUNTIFS", "COUNTBLANK", "MATCH", "XMATCH", "RANK", "RANK.EQ", "RANK.AVG", "YEAR", "MONTH", "DAY", "WEEKDAY", "WEEKNUM", "ISOWEEKNUM", "HOUR", "MINUTE", "SECOND", "DATEDIF", "DAYS", "NETWORKDAYS", "YEARFRAC", "LEN", "FIND", "SEARCH", "VALUE"))
DATE_FUNCTIONS = frozenset(("DATE", "TODAY", "NOW", "EDATE", "EOMONTH", "WORKDAY", "DATEVALUE"))
TIME_FUNCTIONS = frozenset(("TIME", "TIMEVALUE"))
TEXT_FUNCTIONS = frozenset(("CONCAT", "CONCATENATE", "TEXTJOIN", "TEXT", "LEFT", "RIGHT", "MID", "TRIM", "UPPER", "LOWER", "PROPER", "SUBSTITUTE", "REPLACE", "REPT", "CHAR"))
CRITERIA_OPERATORS = ("=", "<", ">")
ANY_VALUE, ANY_NUMBER, ANY_TEXT = '"<>"', '"<9E+99"', '"?*"'
# ECMA-376 Part 1, 18.17.7.316 SUBTOTAL: these codes leave out cells that hold a SUBTOTAL of their own
SUBTOTAL_CODES = {"AVERAGE": 1, "COUNT": 2, "COUNTA": 3, "MAX": 4, "MIN": 5, "SUM": 9}
CRITERIA_WILDCARDS = str.maketrans({"~": "~~", "*": "~*", "?": "~?"})
SHEET_FUNCTIONS = {"floor": "ROUNDDOWN({0},0)", "round": "ROUND({0},{1})", "if": "IF({0},{1},{2})", "min": "MIN({all})", "max": "MAX({all})", "payment": "-PMT({all})"}


def criterion(member: object, cell: str) -> str:
    if member is None:
        return '"="'
    if not isinstance(member, str):
        return cell
    escaped = member.translate(CRITERIA_WILDCARDS)
    if escaped != member:
        return '"=' + escaped.replace('"', '""') + '"'
    return f'"="&{cell}' if member.startswith(CRITERIA_OPERATORS) else cell


def criteria_text(criteria: list[tuple[str, str]]) -> str:
    return ",".join(f"{range_text},{value}" for range_text, value in criteria)


def records_count(table: SourceTable, criteria: list) -> str:
    if criteria:
        return f"COUNTIFS({criteria_text(criteria)})"
    if table.blank_rows:
        return f"COUNTA({table.range(table.identifying_dimensions[0])})"
    return str(len(table.rows)) if table.place.has_subtotals else f"ROWS({table.range(table.columns[0].name)})"


def values_count(table: SourceTable, column: Column, criteria: list) -> str:
    measured, given = table.range(column.name), given_criterion(column)
    if any(measured == range_text for range_text, _ in criteria):
        return f"COUNTIFS({criteria_text(criteria)})"
    if criteria:
        return f"COUNTIFS({measured},{given},{criteria_text(criteria)})"
    if given == ANY_TEXT:
        return f"COUNTIF({measured},{given})"
    return whole_column_text(table, column, "COUNT" if given == ANY_NUMBER else "COUNTA")


def combined_formula(table: SourceTable, column: Column, criteria: list, combine: str) -> str:
    return f'=IF({values_count(table, column, criteria)}=0,"",{combined_text(table, column, criteria, combine)})'


def combined_text(table: SourceTable, column: Column, criteria: list, combine: str) -> str:
    if combine == COUNTED:
        return values_count(table, column, criteria)
    whole, conditional = COMBINED_BY[combine]
    return f"{conditional}({table.range(column.name)},{criteria_text(criteria)})" if criteria else whole_column_text(table, column, whole)


def whole_column_text(table: SourceTable, column: Column, function: str) -> str:
    measured = table.range(column.name)
    return f"SUBTOTAL({SUBTOTAL_CODES[function]},{measured})" if table.place.has_subtotals else f"{function}({measured})"


def given_criterion(column: Column) -> str:
    if not column.is_computed:
        return ANY_VALUE
    return ANY_NUMBER if column.type in NUMBER_TYPES else ANY_TEXT


def is_complete(table: SourceTable, column: Column, criteria: list) -> str:
    return f"{values_count(table, column, criteria)}={records_count(table, criteria)}"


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
    if isinstance(expression, Text):
        return '"' + expression.value.replace('"', '""') + '"'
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
    if expression.function not in SHEET_FUNCTIONS:
        return f"{stored_function_name(expression.function)}({','.join(arguments)})"
    arguments += ["0"] if expression.function == "round" and len(arguments) == 1 else []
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
    if isinstance(expression, Text):
        return TEXT
    if isinstance(expression, Path):
        return unit_of(expression.name)
    if isinstance(expression, Negate):
        return result_unit(expression.operand, unit_of)
    if isinstance(expression, Binary):
        return combined_unit(expression.operator, result_unit(expression.left, unit_of), result_unit(expression.right, unit_of))
    if isinstance(expression, Call):
        return call_unit(expression, unit_of)
    return None


def carried_names(expression, is_whole: Callable[[str], bool]) -> set[str]:
    if isinstance(expression, Path):
        return {expression.name}
    if isinstance(expression, Negate):
        return carried_names(expression.operand, is_whole)
    if isinstance(expression, Binary):
        is_shared_out = expression.operator == "/" and all(map(is_whole, referenced_paths(expression.right)))
        parts = (expression.left, expression.right) if expression.operator in ("+", "-") else (expression.left,) if is_shared_out else ()
        return set().union(*(carried_names(part, is_whole) for part in parts))
    if not isinstance(expression, Call) or expression.function in COUNTING_FUNCTIONS:
        return set()
    places = RESULT_ARGUMENTS.get(expression.function, range(len(expression.arguments)))
    return set().union(*(carried_names(argument, is_whole) for place, argument in enumerate(expression.arguments) if place in places))


def call_unit(expression: Call, unit_of: Callable[[str], Unit]) -> Unit | None:
    for functions, unit in ((COUNTING_FUNCTIONS, Unit("quantity")), (DATE_FUNCTIONS, DATE), (TIME_FUNCTIONS, TIME), (TEXT_FUNCTIONS, TEXT)):
        if expression.function in functions:
            return unit
    places = RESULT_ARGUMENTS.get(expression.function, range(len(expression.arguments)))
    units = [result_unit(argument, unit_of) for place, argument in enumerate(expression.arguments) if place in places]
    numbers = [unit for unit in units if unit is not None and unit.type in NUMBER_TYPES]
    return next(iter(numbers), None if None in units else next(iter(units), None))


def combined_unit(symbol: str, left: Unit | None, right: Unit | None) -> Unit | None:
    if symbol == "&":
        return TEXT
    moment = next((unit for unit in (left, right) if unit in (DATE, TIME)), None)
    if moment is not None and symbol in ("+", "-"):
        return Unit("quantity") if left == right else moment
    if symbol == "/":
        return ratio_unit(left, right)
    if left is None or right is None:
        return left or right
    if symbol == "*":
        counts = any(unit.type == "quantity" for unit in (left, right))
        amount = next((unit for unit in (left, right) if unit.type == "amount"), None)
        if amount is not None:
            return amount.without_rate if counts else amount
        return next((unit for unit in (left, right) if unit.type == "quantity"), left)
    return next((unit for unit in (left, right) if unit.type != "percent"), left)


def ratio_unit(left: Unit | None, right: Unit | None) -> Unit | None:
    if right is None or left is None:
        return left or Unit("quantity")
    if left == right:
        return Unit("percent")
    return left if left.type != "quantity" and left.type != right.type or right.type == "percent" else Unit("quantity")

