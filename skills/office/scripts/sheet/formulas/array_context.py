from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Callable

from openpyxl.formula.tokenizer import Token
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries

from core.excel_limits import MAXIMUM_COLUMN, MAXIMUM_ROW
from sheet.formulas.functions import DYNAMIC_ARRAY_FUNCTIONS
from sheet.formulas.parameters import ARRAY, REFERENCE, VALUE, parameter_class
from sheet.formulas.references import is_bare_name, parse_end, quote_sheet_name, reference_parts, unquote_sheet_name
from sheet.formulas.tree import Call, Group, Node, NotComputable, meaningful, render
from sheet.formulas.written_names import WrittenNames


SPREAD_SHEET = "InternKimSpread"
# elements one workbook may spread; a whole column is beyond it, and its formula keeps the value it has
MOST_SPREAD_ELEMENTS = 100_000
REFERENCE_OPERATORS = (",", ":", " ")
# in an array these give one value for each value of every argument, a reference argument included
CHOICES = frozenset(("IF", "CHOOSE", "N", "T"))
# IronCalc 0.8.3 runs these over an array by itself
NUMBERED = ("ROW", "COLUMN")
SPREAD_BY_THE_ENGINE = frozenset(("IF", "IFERROR"))
SHAPE_UNKNOWN_BEFORE_IT_RUNS = DYNAMIC_ARRAY_FUNCTIONS | {"OFFSET", "INDIRECT", "LET", "LAMBDA", "LINEST", "LOGEST", "TREND", "GROWTH", "MODE.MULT", "REDUCE", "XLOOKUP"}
PLACEHOLDER = "\N{SYMBOL FOR UNIT SEPARATOR}"


@dataclass(frozen=True)
class Area:
    sheet: str
    min_row: int
    min_column: int
    max_row: int
    max_column: int

    @property
    def shape(self) -> tuple[int, int]:
        return self.max_row - self.min_row + 1, self.max_column - self.min_column + 1

    @property
    def is_one_cell(self) -> bool:
        return self.shape == (1, 1)

    @property
    def reference(self) -> str:
        return self.range.partition(":")[0] if self.is_one_cell else self.range

    @property
    def range(self) -> str:
        first, last = (f"${get_column_letter(column)}${row}" for column, row in ((self.min_column, self.min_row), (self.max_column, self.max_row)))
        return f"{quote_sheet_name(self.sheet)}!{first}:{last}"

    def cell(self, row: int, column: int) -> str:
        return f"{quote_sheet_name(self.sheet)}!{get_column_letter(column)}{row}"

    def element(self, down: int, across: int) -> str:
        rows, columns = self.shape
        down, across = 0 if rows == 1 else down, 0 if columns == 1 else across
        return self.cell(self.min_row + down, self.min_column + across) if down < rows and across < columns else "#N/A"

    def crossed_by(self, row: int, column: int) -> str:
        rows, columns = self.shape
        row, column = self.min_row if rows == 1 else row, self.min_column if columns == 1 else column
        is_inside = self.min_row <= row <= self.max_row and self.min_column <= column <= self.max_column
        return self.cell(row, column) if is_inside else "#VALUE!"


@dataclass(frozen=True)
class Constants:
    rows: tuple[tuple[str, ...], ...]

    @property
    def shape(self) -> tuple[int, int]:
        return len(self.rows), max(map(len, self.rows))

    def element(self, down: int, across: int) -> str:
        rows, columns = self.shape
        down, across = 0 if rows == 1 else down, 0 if columns == 1 else across
        return self.rows[down][across] if down < rows and across < len(self.rows[down]) else "#N/A"


@dataclass(frozen=True)
class RowNumbers:
    area: Area
    counts_columns: bool

    @property
    def shape(self) -> tuple[int, int]:
        rows, columns = self.area.shape
        return (1, columns) if self.counts_columns else (rows, 1)

    def element(self, down: int, across: int) -> str:
        return str(self.area.min_column + across if self.counts_columns else self.area.min_row + down)


@dataclass(frozen=True)
class Frequencies:
    data: Area
    bins: Area
    count: int

    def element(self, down: int, across: int) -> str:
        data, bins = self.data.range, self.bins.range
        if down == self.count:
            return f'COUNT({data})-IF(COUNT({bins})=0,0,COUNTIF({data},"<="&MAX({bins})))'
        bound = self.bins.cell(self.bins.min_row + down // self.bins.shape[1], self.bins.min_column + down % self.bins.shape[1])
        above = f'IF(COUNTIF({bins},"<"&{bound})=0,0,COUNTIF({data},"<="&MAXIFS({bins},{bins},"<"&{bound})))'
        return f'IF(ISNUMBER({bound}),COUNTIF({data},"<="&{bound})-{above},0)'


@dataclass(frozen=True)
class Spread:
    owner: tuple[str, str]
    reference: str
    first_row: int
    shape: tuple[int, int]
    written: str
    leaves: tuple


class ArrayContexts:
    def __init__(self, workbook, write: Callable[[list[Node]], str]):
        self.write = write
        self.names = WrittenNames(workbook)
        self.tables = {table.name.casefold(): (sheet.title, table) for sheet in workbook.worksheets for table in sheet.tables.values()}
        self.spreads: list[Spread] = []
        self.rows_used = 0

    def area(self, text: str, sheet: str) -> Area | None:
        if text.startswith("#") or text.endswith("#REF!"):
            return None
        if "[" in text:
            return self.table_area(text)
        return None if is_bare_name(text) else written_area(text, sheet)

    def table_area(self, text: str) -> Area | None:
        name, _, specifier = text.partition("[")
        found = self.tables.get(name.casefold())
        if found is None:
            return None
        sheet, table = found
        min_column, min_row, max_column, max_row = range_boundaries(table.ref)
        column = next((position for position, item in enumerate(table.tableColumns) if item.name.casefold() == specifier[:-1].casefold()), None)
        if column is None:
            return None
        return Area(sheet, min_row + (table.headerRowCount or 0), min_column + column, max_row - (table.totalsRowCount or 0), min_column + column)

    def spread(self, owner: tuple[str, str], nodes: list[Node], shape: tuple[int, int], leaves: list) -> str:
        return self.lay_out(owner, self.write(nodes), shape, tuple(leaves))

    def lay_out(self, owner: tuple[str, str], written: str, shape: tuple[int, int], leaves: tuple) -> str:
        rows, columns = shape
        if sum(spread.shape[0] * spread.shape[1] for spread in self.spreads) + rows * columns > MOST_SPREAD_ELEMENTS:
            raise NotComputable
        first_row = self.rows_used + 1
        self.rows_used += rows
        reference = f"{SPREAD_SHEET}!$A${first_row}:${get_column_letter(columns)}${self.rows_used}"
        self.spreads.append(Spread(owner, reference, first_row, shape, written, leaves))
        return reference


@dataclass(frozen=True)
class FormulaContext:
    contexts: ArrayContexts
    cell: tuple[str, str]
    row: int
    column: int
    is_array: bool

    @property
    def sheet(self) -> str:
        return self.cell[0]

    def written_out(self, nodes: list[Node]) -> list[Node]:
        return self.contexts.names.written_out(nodes, self.sheet)

    def settled(self, nodes: list[Node]) -> list[Node]:
        return self.gathered(self.crossed(nodes, ARRAY if self.is_array else VALUE), is_root=True)

    def crossed(self, nodes: list[Node], taken_as: str) -> list[Node]:
        within = VALUE if taken_as == REFERENCE and has_operator(nodes) else taken_as
        return [self.crossed_node(node, within) for node in nodes]

    def crossed_node(self, node: Node, taken_as: str) -> Node:
        if isinstance(node, Call) and node.function in NUMBERED and taken_as != ARRAY:
            return self.first_number(node)
        if isinstance(node, Call):
            return Call(node.name, [self.crossed(argument, self.taken_by(node, position, taken_as)) for position, argument in enumerate(node.arguments)])
        if isinstance(node, Group):
            return node if node.opening == "{" else Group(node.opening, self.crossed(node.nodes, taken_as), node.closing)
        area = self.area_of(node) if taken_as == VALUE else None
        return node if area is None or area.is_one_cell else reference_token(area.crossed_by(self.row, self.column))

    def first_number(self, call: Call) -> Node:
        try:
            return Token(self.numbers_of(call).element(0, 0), Token.OPERAND, Token.NUMBER)
        except NotComputable:
            return call

    def taken_by(self, call: Call, position: int, taken_as: str) -> str:
        wanted = parameter_class(call, position)
        if ARRAY in (taken_as, wanted):
            return ARRAY
        return taken_as if call.function in CHOICES and wanted == REFERENCE and call.function not in ("N", "T") else wanted

    def area_of(self, node: Node) -> Area | None:
        is_reference_token = isinstance(node, Token) and node.type == Token.OPERAND and node.subtype == Token.RANGE
        return self.contexts.area(node.value, self.sheet) if is_reference_token else None

    def gathered(self, nodes: list[Node], is_root: bool) -> list[Node]:
        if self.is_spread(nodes):
            shape = self.shape(nodes)
            leaves: list = []
            template = self.template(deepcopy(nodes), leaves)
            shown = (1, 1) if is_root and not self.is_array else shape
            return [reference_token(self.contexts.spread(self.cell, template, shown, leaves))]
        return [self.gathered_node(node) for node in nodes]

    def gathered_node(self, node: Node) -> Node:
        if isinstance(node, Call) and node.function in ("MAX", "SUM") and any(map(is_frequency, node.arguments)):
            return Call(node.name, [[self.frequencies(meaningful(argument)[0])] if is_frequency(argument) else self.gathered(argument, is_root=False) for argument in node.arguments])
        if isinstance(node, Call):
            return Call(node.name, [self.gathered(argument, is_root=False) for argument in node.arguments])
        if isinstance(node, Group) and node.opening != "{":
            return Group(node.opening, self.gathered(node.nodes, is_root=False), node.closing)
        return node

    def frequencies(self, call: Call) -> Node:
        data, bins = (self.laid_out(argument) for argument in call.arguments)
        count = bins.shape[0] * bins.shape[1]
        written = f"={PLACEHOLDER}0{PLACEHOLDER}"
        return reference_token(self.contexts.lay_out(self.cell, written, (count + 1, 1), (Frequencies(data, bins, count),)))

    def laid_out(self, argument: list[Node]) -> Area:
        inner = meaningful(argument)
        area = self.area_of(inner[0]) if len(inner) == 1 else None
        if area is not None:
            return area
        leaves: list = []
        template = self.template(deepcopy(argument), leaves)
        return written_area(self.contexts.spread(self.cell, template, self.shape(argument), leaves), self.sheet)

    def is_spread(self, nodes: list[Node]) -> bool:
        return any(self.node_is_spread(node) for node in nodes)

    def node_is_spread(self, node: Node) -> bool:
        if isinstance(node, Group):
            return node.opening != "{" and self.is_spread(node.nodes)
        if not isinstance(node, Call):
            return False
        if node.function in NUMBERED:
            return self.call_shape(node) != (1, 1)
        lifted = [argument for position, argument in enumerate(node.arguments) if self.gives_one_for_each(node, position)]
        if node.function not in SPREAD_BY_THE_ENGINE and any(self.shape(argument) != (1, 1) for argument in lifted):
            return True
        return any(self.is_spread(argument) for argument in lifted)

    def gives_one_for_each(self, call: Call, position: int) -> bool:
        return call.function in CHOICES or parameter_class(call, position) == VALUE

    def shape(self, nodes: list[Node]) -> tuple[int, int]:
        shapes = [self.node_shape(node) for node in meaningful(nodes)]
        return max((rows for rows, _ in shapes), default=1), max((columns for _, columns in shapes), default=1)

    def node_shape(self, node: Node) -> tuple[int, int]:
        if isinstance(node, Group):
            return constants_of(node).shape if node.opening == "{" else self.shape(node.nodes)
        if isinstance(node, Call):
            return self.call_shape(node)
        if isinstance(node, Token) and node.value.casefold().startswith("_xlpm."):
            raise NotComputable
        area = self.area_of(node)
        return (1, 1) if area is None else area.shape

    def call_shape(self, call: Call) -> tuple[int, int]:
        numbers = self.numbers_of(call)
        if numbers is not None:
            return numbers.shape
        if call.function in SHAPE_UNKNOWN_BEFORE_IT_RUNS or call.function == "INDEX" and picks_a_line(call):
            raise NotComputable
        shapes = [self.shape(argument) for position, argument in enumerate(call.arguments) if self.gives_one_for_each(call, position)]
        return max((rows for rows, _ in shapes), default=1), max((columns for _, columns in shapes), default=1)

    def numbers_of(self, call: Call) -> RowNumbers | None:
        if call.function not in NUMBERED:
            return None
        if not call.arguments:
            return RowNumbers(Area(self.sheet, self.row, self.column, self.row, self.column), call.function == "COLUMN")
        area = self.area_of(meaningful(call.arguments[0])[0]) if len(meaningful(call.arguments[0])) == 1 else None
        if area is None:
            raise NotComputable
        return RowNumbers(area, call.function == "COLUMN")

    def may_be_a_range(self, nodes: list[Node]) -> bool:
        return not self.is_array and not has_operator(nodes) and any(map(self.node_may_be_a_range, nodes))

    def node_may_be_a_range(self, node: Node) -> bool:
        if isinstance(node, Group):
            return node.opening != "{" and self.may_be_a_range(node.nodes)
        if not isinstance(node, Call):
            return False
        if node.function in CHOICES:
            return any(map(self.may_be_a_range, node.arguments[1:]))
        if node.function == "XLOOKUP" and len(node.arguments) > 2:
            return 1 not in self.shape(node.arguments[2])
        return node.function in ("OFFSET", "INDIRECT", "XLOOKUP") or node.function == "INDEX" and picks_a_line(node)

    def template(self, nodes: list[Node], leaves: list) -> list[Node]:
        return [self.template_node(node, leaves) for node in nodes]

    def template_node(self, node: Node, leaves: list) -> Node:
        if isinstance(node, Group):
            return placed_leaf(constants_of(node), leaves) if node.opening == "{" else Group(node.opening, self.template(node.nodes, leaves), node.closing)
        if not isinstance(node, Call):
            area = self.area_of(node)
            return node if area is None else placed_leaf(area, leaves)
        numbers = self.numbers_of(node)
        if numbers is not None:
            return placed_leaf(numbers, leaves)
        return Call(node.name, [self.template(argument, leaves) if self.gives_one_for_each(node, position) else self.whole(argument) for position, argument in enumerate(node.arguments)])

    def whole(self, nodes: list[Node]) -> list[Node]:
        return [self.with_sheet(node) for node in self.gathered(nodes, is_root=False)]

    def with_sheet(self, node: Node) -> Node:
        if isinstance(node, Call):
            return Call(node.name, [[self.with_sheet(inner) for inner in argument] for argument in node.arguments])
        if isinstance(node, Group):
            return Group(node.opening, [self.with_sheet(inner) for inner in node.nodes], node.closing)
        area = self.area_of(node)
        return node if area is None else reference_token(area.reference)


def is_frequency(nodes: list[Node]) -> bool:
    inner = meaningful(nodes)
    return len(inner) == 1 and isinstance(inner[0], Call) and inner[0].function == "FREQUENCY" and len(inner[0].arguments) == 2


def placed_leaf(leaf, leaves: list) -> Token:
    leaves.append(leaf)
    return reference_token(f"{PLACEHOLDER}{len(leaves) - 1}{PLACEHOLDER}")


def reference_token(text: str) -> Token:
    return Token(text, Token.OPERAND, Token.RANGE)


def has_operator(nodes: list[Node]) -> bool:
    return any(isinstance(node, Token) and node.type in (Token.OP_IN, Token.OP_PRE, Token.OP_POST) and node.value not in REFERENCE_OPERATORS for node in nodes)


def picks_a_line(call: Call) -> bool:
    return len(call.arguments) < 2 or any(render(meaningful(argument)) in ("", "0") for argument in call.arguments[1:3])


def written_area(text: str, sheet: str) -> Area | None:
    parts = reference_parts(text)
    if parts is None or len(parts) > 2:
        return None
    ends = [parse_end(part.rest) for part in parts]
    if any(end is None for end in ends) or len(parts) == 1 and (ends[0].column is None or ends[0].row is None):
        return None
    first, last = ends[0], ends[-1]
    rows = sorted((first.row or 1, last.row or MAXIMUM_ROW))
    columns = sorted((first.column or 1, last.column or MAXIMUM_COLUMN))
    return Area(unquote_sheet_name(parts[0].prefix) if parts[0].prefix is not None else sheet, rows[0], columns[0], rows[1], columns[1])


def constants_of(group: Group) -> Constants:
    rows: list[list[str]] = [[""]]
    for node in group.nodes:
        if isinstance(node, Token) and node.type == Token.SEP and node.subtype == Token.ROW:
            rows.append([""])
        elif isinstance(node, Token) and node.type == Token.SEP:
            rows[-1].append("")
        else:
            rows[-1][-1] += render([node])
    return Constants(tuple(tuple(row) for row in rows))


def element_formulas(spread: Spread):
    pieces = spread.written.split(PLACEHOLDER)
    rows, columns = spread.shape
    for down in range(rows):
        for across in range(columns):
            text = "".join(spread.leaves[int(piece)].element(down, across) if index % 2 else piece for index, piece in enumerate(pieces))
            yield spread.first_row + down, across + 1, text
