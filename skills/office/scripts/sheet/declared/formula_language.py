from __future__ import annotations

from itertools import takewhile
import re

from core.office_schema import closest_name, guess_text
from schemas.expression import ANY_COUNT, COMPARISONS, Binary, Call, Parser, Path, Text
from sheet.declared.column_behavior import nodes_in
from sheet.declared.source_tables import invalid
from sheet.declared.vocabulary import EXTREMES, FOLLOWS, LATEST, LONGEST, MOST_PER_WEEK, PLACE_FROM
from sheet.formulas.functions import EXCEL_FUNCTIONS


ANY_ARGUMENTS = (1, ANY_COUNT)
SHEET_ARGUMENT_COUNTS = {
    "sum": (1, 1), "count": (1, 1), "average": (1, 1), "min": ANY_ARGUMENTS, "max": ANY_ARGUMENTS,
    "round": (1, 2), "floor": (1, 1), "if": (3, 3),
}
COLUMN_FUNCTIONS = SHEET_ARGUMENT_COUNTS | {"previous": (2, 3), LATEST: (2, 3), LONGEST: ANY_ARGUMENTS, FOLLOWS: ANY_ARGUMENTS, MOST_PER_WEEK: ANY_ARGUMENTS} | dict.fromkeys(PLACE_FROM.values(), (1, 1))
SENTENCE_FUNCTIONS = SHEET_ARGUMENT_COUNTS | dict.fromkeys(("total", "lowest", "highest", "last", "whereLowest", "whereHighest", "whereFirst", "which"), (1, 1)) | {"count": (0, 1)}
MARK_FUNCTIONS = dict.fromkeys(EXTREMES, (1, 1))
SAME_FUNCTION = {"COUNTA": "count"}
SAME_ARGUMENTS = ("round", "if")
POSITION_FUNCTIONS = frozenset(("INDIRECT", "OFFSET", "ADDRESS", "ROW", "ROWS", "COLUMN", "COLUMNS", "CELL", "INFO", "HYPERLINK", "RAND", "RANDBETWEEN", "RANDARRAY"))
CELL_ADDRESS = re.compile(r"[A-Z]{1,3}[0-9]+")
CELL_NOTATION = ("$", ":", "!")
NEVER_A_POSITION = "a formula names columns, inputs and rows, never a cell address, a sheet or a range"


class SheetParser(Parser):
    def __init__(self, text: str, location: str, names: tuple[str, ...], functions: dict[str, tuple[int, int]]):
        self.names = frozenset(names)
        self.functions = functions
        self.own_names = {name.casefold(): name for name in functions} | {written.casefold(): name for written, name in SAME_FUNCTION.items() if name in functions}
        super().__init__(text.strip().removeprefix("=").replace("`", ""), location, names)

    def fail(self, message: str):
        raise invalid(f"{self.location}: {message}, in {self.text!r}", self.location)

    def refuse_unreadable(self, rest: str):
        unread = rest.lstrip()
        self.fail(NEVER_A_POSITION if unread.startswith(CELL_NOTATION) else "write a power as POWER(base, exponent)" if unread.startswith("^") else f"cannot read {unread!r}")

    def parse(self, reads_condition: bool = False):
        if self.peek() is None:
            self.fail("there is nothing to compute")
        expression = self.condition() if reads_condition else self.sum()
        if self.peek() is not None and self.peek()[1] in COMPARISONS:
            self.fail("a comparison is true or false and no figure; write if(comparison, x, y)")
        if self.peek() is not None:
            self.fail(f"unexpected {self.peek()[1]!r}")
        return expression

    def sum(self):
        expression = super().sum()
        while self.peek() is not None and self.peek()[1] == "&":
            self.take()
            expression = Binary("&", expression, super().sum())
        return expression

    def factor(self):
        kind, text = self.peek() or (None, None)
        if kind == "literal":
            self.take()
            return Text(text[1:-1])
        if text == "(":
            self.take()
            expression = self.condition()
            self.take(")")
            return expression
        if kind == "name" and text not in self.names and not self.is_call():
            self.refuse_unknown_name()
        return super().factor()

    def is_call(self) -> bool:
        following = self.tokens[self.position + 1:self.position + 2]
        return bool(following) and following[0][1] == "("

    def refuse_unknown_name(self) -> None:
        written = " ".join(text for _, text in takewhile(lambda token: token[0] in ("name", "number"), self.tokens[self.position:]))
        if CELL_ADDRESS.fullmatch(written):
            self.fail(f"{written} is a cell address; name the column, input or row instead")
        self.fail(f"{written!r} is not a name this workbook declares{guess_text(closest_name(written, sorted(self.names)))}")

    def call(self, function: str) -> Call:
        self.take("(")
        arguments = []
        while self.peek() is not None and self.peek()[1] != ")":
            if arguments:
                self.take(",")
            arguments.append(self.condition())
        self.take(")")
        return Call(self.known_function(function, len(arguments)), tuple(arguments))

    def known_function(self, written: str, count: int) -> str:
        own, excel = self.own_names.get(written.casefold()), written.upper()
        fewest, most = self.functions.get(own, ANY_ARGUMENTS)
        if own is not None and fewest <= count <= most:
            return own
        if excel in POSITION_FUNCTIONS:
            self.fail(f"{excel}() works on cell positions or chance, which a declaration does not have")
        if excel in EXCEL_FUNCTIONS and own not in SAME_ARGUMENTS:
            return excel
        if own is not None:
            self.fail(f"{own}() takes {fewest if fewest == most else f'{fewest} to {most}'} arguments, not {count}")
        self.fail(f"{written!r} is neither one of {', '.join(self.functions)} nor an Excel function")


def parse_mark(text: str, location: str, names: tuple[str, ...]) -> Binary:
    parser = SheetParser(text, location, names, MARK_FUNCTIONS)
    comparison = parser.condition()
    if parser.peek() is not None or not isinstance(comparison, Binary) or comparison.operator not in COMPARISONS:
        parser.fail(f"a mark is one comparison with {' '.join(COMPARISONS)}, such as Actual > Budget")
    if any(isinstance(part, Call) and not is_extreme(part) for part in nodes_in(comparison)):
        parser.fail("a mark compares figures the view shows, or one with lowest() or highest() of a figure; give any other calculation a column of its own")
    return comparison


def is_extreme(call: Call) -> bool:
    return call.function in EXTREMES and isinstance(call.arguments[0], Path)


def parse_formula(text: str, location: str, names: tuple[str, ...], functions: dict[str, tuple[int, int]] = COLUMN_FUNCTIONS):
    return SheetParser(text, location, names, functions).parse()
