from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
import operator
import re
from typing import Callable

from core.office_result import INVALID_VALUE, OfficeFailure


IDENTIFIER = r"[^\W\d]\w*"
TOKEN = re.compile(rf"\s*(?:(?P<number>\d+(?:\.\d+)?%?)|(?P<quoted>`[^`]+`)|(?P<literal>\"[^\"]*\")|(?P<name>{IDENTIFIER}(?:\.{IDENTIFIER})*)|(?P<symbol><=|>=|<>|[-+*/(),<>=&]))")
COMPARISONS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "=": operator.eq,
    "<>": operator.ne,
}
ROW_FUNCTIONS = ("floor", "round", "if", "min", "max", "words", "money", "addDays")
LIST_FUNCTIONS = ("sum", "count")
VIEW_FUNCTIONS = ("change", "percentChange", "share")
PERIOD_FUNCTIONS = ("in", "from")
SCHEDULE_FUNCTIONS = ("previous", "payment", "first", *PERIOD_FUNCTIONS)
FUNCTIONS = ROW_FUNCTIONS + LIST_FUNCTIONS + VIEW_FUNCTIONS + SCHEDULE_FUNCTIONS
ANY_COUNT = 99
ARGUMENT_COUNTS = {
    "if": (3, 3), "min": (2, ANY_COUNT), "max": (2, ANY_COUNT), "round": (1, 2), "addDays": (2, 2),
    **dict.fromkeys(VIEW_FUNCTIONS, (2, 2)), "previous": (1, 2), "payment": (3, 3), "first": (2, 2), **dict.fromkeys(PERIOD_FUNCTIONS, (2, 2)),
}
ONE_ARGUMENT = (1, 1)
NUMBER_TEXT = re.compile(r"[\d.,%\s]+")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def is_identifier(name: str) -> bool:
    return re.fullmatch(IDENTIFIER, name) is not None


def identifier_for(label: str) -> str:
    joined = re.sub(r"\W+", "_", re.sub(r"\s+", "", label)).strip("_")
    return re.sub(r"^[\d_]+", "", joined) or "field"


@dataclass(frozen=True)
class Number:
    value: Decimal


@dataclass(frozen=True)
class Text:
    value: str


@dataclass(frozen=True)
class Path:
    name: str


@dataclass(frozen=True)
class Call:
    function: str
    arguments: tuple


@dataclass(frozen=True)
class Binary:
    operator: str
    left: object
    right: object


@dataclass(frozen=True)
class Negate:
    operand: object


def known_name_at(text: str, position: int, names: list[str]) -> str | None:
    return next((name for name in names if text.startswith(name, position) and not runs_on(text, position + len(name))), None)


def runs_on(text: str, end: int) -> bool:
    return text[end - 1:end].isalnum() and (text[end:end + 1].isalnum() or text[end:end + 1] == "_") or text[end:].lstrip().startswith("(")


def tokens(text: str, refuse: Callable[[str], None], names: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    longest_first = sorted((name for name in names if not NUMBER_TEXT.fullmatch(name)), key=len, reverse=True)
    found, position = [], 0
    while position < len(text.rstrip()):
        start = position + len(text[position:]) - len(text[position:].lstrip())
        known_name = known_name_at(text, start, longest_first)
        if known_name is not None:
            found.append(("name", known_name))
            position = start + len(known_name)
            continue
        match = TOKEN.match(text, position)
        if match is None:
            refuse(text[position:])
        kind = match.lastgroup
        text_found = match.group(kind)
        found.append(("name", text_found[1:-1]) if kind == "quoted" else (kind, text_found))
        position = match.end()
    return found


class Parser:
    def __init__(self, text: str, location: str, names: tuple[str, ...] = ()):
        self.text = text
        self.location = location
        self.tokens = tokens(text, self.refuse_unreadable, names)
        self.position = 0

    def fail(self, message: str):
        raise OfficeFailure(INVALID_VALUE.issue(f"{self.location}: {message} in {self.text!r}", self.location))

    def refuse_unreadable(self, rest: str):
        self.fail(f"cannot read {rest!r}")

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.position] if self.position < len(self.tokens) else None

    def take(self, symbol: str | None = None) -> tuple[str, str]:
        token = self.peek()
        if token is None or symbol is not None and token[1] != symbol:
            self.fail(f"expected {symbol or 'more'}")
        self.position += 1
        return token

    def parse(self, reads_condition: bool = False):
        expression = self.condition() if reads_condition else self.sum()
        if self.peek() is not None:
            self.fail(f"unexpected {self.peek()[1]!r}")
        return expression

    def condition(self):
        expression = self.sum()
        if self.peek() and self.peek()[1] in COMPARISONS:
            comparison = self.take()[1]
            return Binary(comparison, expression, self.sum())
        return expression

    def sum(self):
        expression = self.product()
        while self.peek() and self.peek()[1] in "+-":
            operator = self.take()[1]
            expression = Binary(operator, expression, self.product())
        return expression

    def product(self):
        expression = self.factor()
        while self.peek() and self.peek()[1] in "*/":
            operator = self.take()[1]
            expression = Binary(operator, expression, self.factor())
        return expression

    def factor(self):
        token = self.take()
        if token[1] == "-":
            return Negate(self.factor())
        if token[1] == "(":
            expression = self.sum()
            self.take(")")
            return expression
        if token[0] == "number":
            return Number(Decimal(token[1][:-1]) / 100 if token[1].endswith("%") else Decimal(token[1]))
        if token[0] != "name":
            self.fail(f"unexpected {token[1]!r}")
        if self.peek() and self.peek()[1] == "(":
            return self.call(token[1])
        return Path(token[1])

    def call(self, function: str):
        if function not in FUNCTIONS:
            self.fail(f"{function!r} is not one of {', '.join(FUNCTIONS)}")
        self.take("(")
        arguments = [self.condition() if function == "if" else self.sum()]
        while self.peek() and self.peek()[1] == ",":
            self.take(",")
            arguments.append(self.sum())
        self.take(")")
        fewest, most = ARGUMENT_COUNTS.get(function, ONE_ARGUMENT)
        if not fewest <= len(arguments) <= most:
            self.fail(f"{function} takes {fewest if fewest == most else f'{fewest} or more' if most == ANY_COUNT else f'{fewest} or {most}'} arguments, not {len(arguments)}")
        return Call(function, tuple(arguments))


def parse_expression(text: str, location: str, names: tuple[str, ...] = ()):
    return Parser(text, location, names).parse()


def parse_comparison(text: str, location: str, names: tuple[str, ...] = ()) -> Binary:
    parser = Parser(text, location, names)
    comparison = parser.parse(reads_condition=True)
    if not isinstance(comparison, Binary) or comparison.operator not in COMPARISONS:
        parser.fail(f"expected one of {' '.join(COMPARISONS)}")
    return comparison


def referenced_paths(expression) -> list[str]:
    if isinstance(expression, Path):
        return [expression.name]
    if isinstance(expression, Binary):
        return referenced_paths(expression.left) + referenced_paths(expression.right)
    if isinstance(expression, Negate):
        return referenced_paths(expression.operand)
    if isinstance(expression, Call):
        read = expression.arguments[1:] if expression.function in PERIOD_FUNCTIONS else expression.arguments
        return [path for argument in read for path in referenced_paths(argument)]
    return []


def no_list(name: str) -> None:
    return None


@dataclass(frozen=True)
class Scope:
    value_of: Callable[[str], object]
    list_of: Callable[[str], list | None] = no_list
    rounded: Callable[[Decimal], Decimal] = Decimal
    words: Callable[[Decimal], str] = str
    previous_of: Callable[[str], object] | None = None
    is_reached: Callable[[str, str], bool | None] | None = None


def evaluate(expression, scope: Scope):
    if isinstance(expression, (Number, Text)):
        return expression.value
    if isinstance(expression, Path):
        return as_number_or_value(scope.value_of(expression.name))
    if isinstance(expression, Negate):
        operand = evaluate(expression.operand, scope)
        return None if operand is None else -operand
    if isinstance(expression, Binary):
        return arithmetic(expression.operator, evaluate(expression.left, scope), evaluate(expression.right, scope))
    return call(expression, scope)


def as_number_or_value(value: object):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, str) and ISO_DATE.fullmatch(value):
        return date.fromisoformat(value)
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    return value


def arithmetic(symbol: str, left, right):
    if left is None or right is None:
        return None
    if symbol in COMPARISONS:
        return COMPARISONS[symbol](left, right)
    if symbol == "+":
        return left + right
    if symbol == "-":
        return left - right
    if symbol == "*":
        return left * right
    return None if right == 0 else left / right


def level_payment(rate: Decimal, periods: Decimal, principal: Decimal) -> Decimal | None:
    if periods == 0:
        return None
    if rate == 0:
        return principal / periods
    return principal * rate / (1 - (1 + rate) ** -periods)


def call(expression: Call, scope: Scope):
    function, arguments = expression.function, expression.arguments
    if function in LIST_FUNCTIONS:
        values = scope.list_of(arguments[0].name) if isinstance(arguments[0], Path) else None
        if values is None:
            return None
        if function == "count":
            return Decimal(len(values))
        numbers = [as_number_or_value(value) for value in values]
        return None if any(number is None for number in numbers) else sum(numbers, Decimal(0))
    if function == "if":
        condition = evaluate(arguments[0], scope)
        return evaluate(arguments[1] if condition else arguments[2], scope)
    if function == "previous":
        return previous_value(arguments, scope)
    if function in PERIOD_FUNCTIONS and scope.is_reached is not None:
        amount, is_reached = evaluate(arguments[1], scope), scope.is_reached(function, arguments[0].name)
        return None if amount is None or is_reached is None else amount if is_reached else Decimal(0)
    if function in ("min", "max", "payment"):
        numbers = [evaluate(argument, scope) for argument in arguments]
        if any(number is None for number in numbers):
            return None
        return level_payment(*numbers) if function == "payment" else min(numbers) if function == "min" else max(numbers)
    value = evaluate(arguments[0], scope)
    if value is None:
        return None
    if function == "floor":
        return value.quantize(Decimal(1), rounding=ROUND_DOWN)
    if function == "round":
        digits = int(evaluate(arguments[1], scope)) if len(arguments) > 1 else 0
        return value.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    if function == "money":
        return scope.rounded(value)
    if function == "words":
        return scope.words(value)
    if function == "addDays":
        days = evaluate(arguments[1], scope)
        return None if days is None else value + timedelta(days=int(days))
    raise OfficeFailure(INVALID_VALUE.issue(f"{function}() belongs in a workbook view, where it compares cells", function))


def previous_value(arguments: tuple, scope: Scope):
    if scope.previous_of is not None:
        return as_number_or_value(scope.previous_of(arguments[0].name))
    return evaluate(arguments[1], scope) if len(arguments) > 1 else None
