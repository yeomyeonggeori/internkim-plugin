from __future__ import annotations

from dataclasses import dataclass, field, replace

from openpyxl.utils import column_index_from_string

from schemas.expression import Binary, Call, Negate, Path, referenced_paths
from schemas.typed_values import NUMBER_TYPES
from sheet.declared.array_text import ArrayText
from sheet.declared.column_behavior import nodes_in
from sheet.declared.declared_names import DeclaredNames, lookup_keys, matching_keys
from sheet.declared.row_cells import cells_function, cells_text, is_cells, reads_cells
from sheet.declared.source_tables import Column, SourceTable, invalid
from sheet.declared.view_formulas import combined_text, criteria_text, criterion, denominators, excel_text, guarded
from sheet.declared.vocabulary import AVERAGED, CELLS, COUNTED, LATEST, LONGEST, PLACE_FROM, SUMMED
from sheet.formulas.functions import stored_function_name


AGGREGATES = {"sum": SUMMED, "average": AVERAGED, "min": "minimum", "max": "maximum", "count": COUNTED}
MOST_ARGUMENTS = 60
EVERY_ARGUMENT = frozenset(range(MOST_ARGUMENTS))
FALLBACK_FUNCTIONS = ("IFERROR", "IFNA")
FIRST_AND_CRITERIA = frozenset((0, *range(1, MOST_ARGUMENTS, 2)))
RANGE_ARGUMENTS = {
    **dict.fromkeys(("SUMIFS", "AVERAGEIFS", "MINIFS", "MAXIFS"), FIRST_AND_CRITERIA),
    "COUNTIFS": frozenset(range(0, MOST_ARGUMENTS, 2)),
    **dict.fromkeys(("SUMIF", "AVERAGEIF"), frozenset((0, 2))),
    **dict.fromkeys(("COUNTIF", "INDEX", "LARGE", "SMALL", "PERCENTILE", "PERCENTILE.INC", "PERCENTILE.EXC", "PERCENTRANK", "PERCENTRANK.INC", "QUARTILE", "QUARTILE.INC", "TRIMMEAN", "COUNTBLANK"), frozenset((0,))),
    **dict.fromkeys(("MATCH", "XMATCH", "RANK", "RANK.EQ", "RANK.AVG"), frozenset((1,))),
    **dict.fromkeys(("LOOKUP", "XLOOKUP"), frozenset((1, 2))),
    **dict.fromkeys(("SUMPRODUCT", "MEDIAN", "MODE", "MODE.SNGL", "STDEV", "STDEV.S", "STDEV.P", "VAR", "VAR.S", "VAR.P", "CORREL"), EVERY_ARGUMENT),
    "TEXTJOIN": EVERY_ARGUMENT - {0, 1},
    **dict.fromkeys(("WORKDAY", "NETWORKDAYS"), frozenset((2,))),
    **dict.fromkeys(("WORKDAY.INTL", "NETWORKDAYS.INTL"), frozenset((3,))),
    "NPV": EVERY_ARGUMENT - {0},
    "IRR": frozenset((0,)),
    "XIRR": frozenset((0, 1)),
    "XNPV": frozenset((1, 2)),
}


@dataclass(frozen=True)
class Gaps:
    open_columns: frozenset[tuple[str, str]] = frozenset()
    missed_lookups: frozenset[tuple[str, str]] = frozenset()
    unmatched_aggregates: frozenset[tuple[str, str]] = frozenset()


@dataclass(frozen=True)
class RowWriter:
    names: DeclaredNames
    table: SourceTable
    position: int
    location: str
    gaps: Gaps = field(default_factory=Gaps)
    reads_whole_columns: bool = False

    def formula(self, expression, tests_zero: bool) -> str:
        zero_cells = [self.written(denominator) for denominator in denominators(without_fallbacks(expression)) if not self.is_given_number(denominator)] if tests_zero else []
        cells, conditions = self.needs(per_row_parts(expression))
        cells = list(dict.fromkeys(cells))
        kind = ArrayText if any(isinstance(node, Call) and node.function == LONGEST for node in nodes_in(expression)) else str
        return kind(guarded(self.written(expression), zero_cells, [*self.untouched(cells), *([f"COUNT({','.join(cells)})<{len(cells)}"] if cells else []), *dict.fromkeys(conditions)]))

    @property
    def is_to_fill(self) -> bool:
        return self.position >= len(self.table.rows)

    def untouched(self, needed: list[str]) -> list[str]:
        typed = self.table.typed_cells(self.position) if self.is_to_fill else []
        return [f"COUNTA({joined_ranges(typed)})=0"] if typed and not set(typed) & set(needed) else []

    def written(self, expression) -> str:
        return excel_text(expression, self.call_text, self.cell_of)

    def is_single(self, name: str) -> bool:
        return self.table.named(name) is None and self.names.is_single(name)

    def is_given_number(self, expression) -> bool:
        return isinstance(expression, Path) and self.is_single(expression.name) and bool(self.names.assumptions.value(expression.name))

    def column(self, name: str) -> tuple[SourceTable, Column]:
        return self.names.column(name, self.table, self.location)

    def cell_of(self, name: str) -> str:
        if self.is_single(name):
            return self.names.address(name)
        other, column = self.column(name)
        if self.reads_whole_columns:
            return other.range(column.name)
        if other.name == self.table.name:
            return self.table.cell(column.name, self.position)
        looked_up = self.lookup(other, column)
        may_miss = column.type not in NUMBER_TYPES and (self.table.name, other.name) in self.gaps.missed_lookups
        return f'IFERROR({looked_up},"")' if may_miss else looked_up

    def lookup(self, other: SourceTable, column: Column) -> str:
        keys = lookup_keys(other, self.table, self.location)
        if not keys:
            return other.fixed_cell(column.name, 0)
        if len(keys) == 1:
            return f"INDEX({other.range(column.name)},MATCH({self.table.cell(keys[0], self.position)},{other.range(keys[0])},0))"
        if column.type not in NUMBER_TYPES:
            raise invalid(f"{self.location}: {other.name} is read by {len(keys)} columns, which finds a number and never the text {column.name!r}", self.location)
        return combined_text(other, column, self.criteria(other, keys), SUMMED)

    def criteria(self, other: SourceTable, keys: tuple[str, ...]) -> list[tuple[str, str]]:
        members = {key: self.table.value(self.position, key) for key in keys}
        return [(other.range(key), self.table.cell(key, self.position) if member is None else criterion(member, self.table.cell(key, self.position))) for key, member in members.items()]

    def call_text(self, call: Call) -> str | None:
        if call.function == "previous":
            return self.previous(call)
        if call.function == LATEST:
            return self.latest(call)
        if call.function in PLACE_FROM.values():
            return self.place_among_all(call)
        if is_cells(call):
            return cells_text(self, call)
        if reads_cells(call) and (written := cells_function(self, call)) is not None:
            return written
        if call.function in AGGREGATES and len(call.arguments) == 1:
            return self.aggregate(call)
        if call.function not in RANGE_ARGUMENTS:
            return None
        if call.function == "SUMPRODUCT":
            self.refuse_products_to_come(call)
        whole = replace(self, reads_whole_columns=True)
        arguments = [(whole if place in RANGE_ARGUMENTS[call.function] else self).written(argument) for place, argument in enumerate(call.arguments)]
        return f"{stored_function_name(call.function)}({','.join(arguments)})"

    def refuse_products_to_come(self, call: Call) -> None:
        read = [self.column(name) for name in referenced_paths(call) if not self.is_single(name)]
        computed = next((column.name for other, column in read if other.blank_rows and column.is_computed), None)
        if computed is not None:
            raise invalid(f"{self.location}: SUMPRODUCT cannot read {computed!r}, which is empty in the rows still to fill", self.location, "give the product a column of its own and take sum() of it")

    def previous(self, call: Call) -> str:
        earlier, first_value, *same = call.arguments
        if not all(isinstance(part, Path) and self.table.named(part.name) for part in (earlier, *same)):
            raise invalid(f"{self.location}: previous() takes a column of {self.table.name} and the value before the first row, such as previous(Balance, Opening balance), and for rows of several members the column that names them", self.location)
        position = self.earlier_position(call)
        if position is not None:
            return self.table.cell(earlier.name, position)
        return f"({self.written(first_value)})" if isinstance(first_value, Binary) else self.written(first_value)

    def earlier_position(self, call: Call) -> int | None:
        same = tuple(part.name for part in call.arguments[2:])
        if same and self.is_to_fill:
            raise invalid(f"{self.location}: previous() by {same[0]!r} cannot be written in rows whose {same[0]!r} is still to fill", self.location, "leave blankRows out, or keep one running figure for all rows")
        alike = self.table.rows_by(same)[self.table.members_at(self.position, same)] if same else range(self.position)
        return max((position for position in alike if position < self.position), default=None)

    def latest(self, call: Call) -> str:
        cells = [self.table.cell(call.arguments[0].name, position) for position in rows_named(self.table, self.position, call, self.location)]
        if cells:
            return cells[0] if len(cells) == 1 else f"MAX({','.join(cells)})"
        return f"({self.written(call.arguments[2])})" if len(call.arguments) == 3 else '""'

    def place_among_all(self, call: Call) -> str:
        name = call.arguments[0].name
        cell, every = self.table.cell(name, self.position), self.table.range(name)
        so_far = f"{self.table.fixed_cell(name, 0)}:{cell}"
        return f"IF(ISNUMBER({cell}),RANK({cell},{every},{int(call.function == PLACE_FROM['lowest'])})+COUNTIF({so_far},{cell})-1,COUNT({every})+ROWS({so_far})-COUNT({so_far}))"

    def aggregate(self, call: Call) -> str:
        other, column = self.aggregated_column(call)
        if other.name == self.table.name:
            return combined_text(other, column, [], AGGREGATES[call.function])
        return combined_text(other, column, self.criteria(other, matching_keys(other, self.table, self.location)), AGGREGATES[call.function])

    def aggregated_column(self, call: Call) -> tuple[SourceTable, Column]:
        if not isinstance(call.arguments[0], Path) or self.is_single(call.arguments[0].name):
            raise invalid(f"{self.location}: {call.function}() takes one column of a table; give what it adds up a column of its own first", self.location)
        return self.column(call.arguments[0].name)

    def needs(self, expression) -> tuple[list[str], list[str]]:
        if isinstance(expression, Path):
            return self.needs_of_name(expression.name)
        if isinstance(expression, Call) and expression.function in AGGREGATES and len(expression.arguments) == 1 and not reads_cells(expression):
            return self.needs_of_aggregate(expression)
        if isinstance(expression, Call) and expression.function == "previous" and self.earlier_position(expression) is not None:
            earlier = expression.arguments[0].name
            return ([self.table.cell(earlier, self.earlier_position(expression))] if (self.table.name, earlier) in self.gaps.open_columns else []), []
        if isinstance(expression, Call) and expression.function in PLACE_FROM.values():
            return [], []
        if isinstance(expression, Call) and expression.function == LATEST:
            return self.needs(expression.arguments[2]) if len(expression.arguments) == 3 and not rows_named(self.table, self.position, expression, self.location) else ([], [])
        parts = tuple(part for part in parts_of(expression) if not self.carries_on_without(part, expression))
        found = [self.needs(part) for part in (parts[1:] if isinstance(expression, Call) and expression.function == "previous" else parts)]
        return [cell for cells, _ in found for cell in cells], [condition for _, conditions in found for condition in conditions]

    def carries_on_without(self, part, expression) -> bool:
        is_running = self.is_to_fill and isinstance(expression, Binary) and expression.operator in ("+", "-") and any(isinstance(node, Call) and node.function == "previous" for node in nodes_in(expression))
        return is_running and isinstance(part, Path) and self.table.named(part.name) is not None and not self.table.named(part.name).is_computed

    def needs_of_name(self, name: str) -> tuple[list[str], list[str]]:
        if self.is_single(name):
            address = self.names.address(name)
            return ([], [f'{address}=""']) if self.names.is_open(name) else ([], [])
        other, column = self.column(name)
        is_own, is_missed = other.name == self.table.name, (self.table.name, other.name) in self.gaps.missed_lookups
        if column.type == "text" or (other.name, column.name) not in self.gaps.open_columns and not is_missed:
            return [], []
        if is_own or len(lookup_keys(other, self.table, self.location)) <= 1:
            return [self.cell_of(name)], []
        return [], [f"COUNTIFS({criteria_text(self.criteria(other, lookup_keys(other, self.table, self.location)))})=0"]

    def needs_of_aggregate(self, call: Call) -> tuple[list[str], list[str]]:
        other, _ = self.aggregated_column(call)
        if call.function in ("sum", "count") or other.name == self.table.name:
            return [], []
        keys = matching_keys(other, self.table, self.location)
        if (self.table.name, other.name) not in self.gaps.unmatched_aggregates:
            return [], []
        return [], [f"COUNTIFS({criteria_text(self.criteria(other, keys))})=0"]


def joined_ranges(cells: list[str]) -> str:
    columns = [column_index_from_string(cell.rstrip("0123456789")) for cell in cells]
    stands_together = columns == list(range(columns[0], columns[0] + len(columns))) and len(columns) > 1
    return f"{cells[0]}:{cells[-1]}" if stands_together else ",".join(cells)


def parts_of(expression) -> tuple:
    if isinstance(expression, Call):
        return expression.arguments
    if isinstance(expression, Binary):
        return expression.left, expression.right
    return (expression.operand,) if isinstance(expression, Negate) else ()


def rewritten(expression, change):
    changed = change(expression)
    if changed is not None:
        return changed
    if isinstance(expression, Call):
        return Call(expression.function, tuple(rewritten(argument, change) for argument in expression.arguments))
    if isinstance(expression, Binary):
        return Binary(expression.operator, rewritten(expression.left, change), rewritten(expression.right, change))
    return Negate(rewritten(expression.operand, change)) if isinstance(expression, Negate) else expression


def without_fallbacks(expression):
    return rewritten(expression, lambda part: without_fallbacks(part.arguments[-1]) if isinstance(part, Call) and part.function in FALLBACK_FUNCTIONS else None)


def rows_named(table: SourceTable, position: int, call: Call, location: str) -> list[int]:
    read, named = call.arguments[:2]
    if not all(isinstance(part, Path) and table.named(part.name) for part in (read, named)):
        raise invalid(f"{location}: {LATEST}() takes a column of {table.name} and the column that names the rows to read it in, such as {LATEST}(End, After)", location)
    written = table.value(position, named.name)
    members = [member.strip() for member in str(written).split(",")] if written is not None else []
    for column in table.typed_columns:
        places = {str(member).casefold(): at for at, member in enumerate(row[table.index(column.name)] for row in table.rows)}
        found = [places.get(member.casefold()) for member in members]
        if column.name != named.name and None not in found:
            return found
    raise invalid(f"{location}: row {position + 1} comes after {written!r}, and no column of {table.name} names it so", location, f"write the names or numbers of other rows, with commas between them, in {named.name}")


def without_ranges(expression):
    def change(part):
        if is_cells(part):
            return Call(CELLS, ())
        if not isinstance(part, Call) or part.function not in RANGE_ARGUMENTS:
            return None
        return Call(part.function, tuple(without_ranges(argument) for place, argument in enumerate(part.arguments) if place not in RANGE_ARGUMENTS[part.function]))

    return rewritten(expression, change)


def per_row_parts(expression):
    return without_ranges(without_fallbacks(expression))


def missed_rows(own: SourceTable, other: SourceTable, keys: tuple[str, ...]) -> list[int]:
    return [position for members, positions in own.rows_by(keys).items() for position in positions if not other.matched_rows(keys, members)]
