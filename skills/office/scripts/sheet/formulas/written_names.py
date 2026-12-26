from __future__ import annotations

from copy import deepcopy

from openpyxl.formula.tokenizer import Token
from openpyxl.utils.cell import absolute_coordinate, range_boundaries
from openpyxl.utils import get_column_letter

from sheet.formulas.references import REFERENCE_ERROR, is_bare_name, parse_end, quote_sheet_name, reference_parts, three_dimensional_parts
from sheet.formulas.functions import PARAMETER_PREFIX
from sheet.formulas.tree import Call, Group, Node, NotComputable, meaningful, parse_formula, tokens_in


DEEPEST_NAME = 8


class WrittenNames:
    def __init__(self, workbook):
        self.sheet_titles = workbook.sheetnames
        self.names = {name.casefold(): defined.attr_text or "" for name, defined in workbook.defined_names.items()}
        self.names |= {(sheet.title, name.casefold()): defined.attr_text or "" for sheet in workbook.worksheets for name, defined in sheet.defined_names.items()}
        self.tables = {table.name.casefold(): data_range(sheet, table) for sheet in workbook.worksheets for table in sheet.tables.values()}

    def written_out(self, nodes: list[Node], sheet: str, depth: int = 0) -> list[Node]:
        written = [self.written_node(node, sheet, depth) for node in nodes]
        return [part for parts in written for part in (parts if len(parts) == 1 or len(nodes) == 1 else [Group("(", parts, ")")])]

    def written_node(self, node: Node, sheet: str, depth: int) -> list[Node]:
        if isinstance(node, Call):
            if self.text_of(node.name, sheet) is not None:
                raise NotComputable
            return [Call(node.name, [part for argument in node.arguments for part in self.written_argument(argument, sheet, depth)])]
        if isinstance(node, Group):
            return [Group(node.opening, self.written_out(node.nodes, sheet, depth), node.closing)]
        if node.type != Token.OPERAND or node.subtype != Token.RANGE:
            return [node]
        if node.value.endswith(REFERENCE_ERROR):
            # IronCalc 0.8.3 cannot parse Sheet!#REF!, the form Excel writes for a deleted reference into another sheet
            return [Token(REFERENCE_ERROR, Token.OPERAND, Token.ERROR)]
        if three_dimensional_parts(node.value) is not None:
            raise NotComputable
        return self.written_name(node, sheet, depth)

    def written_argument(self, argument: list[Node], sheet: str, depth: int) -> list[list[Node]]:
        spanned = self.spanned_sheets(argument)
        if spanned is None:
            return [self.written_out(argument, sheet, depth)]
        titles, cells = spanned
        return [[Token(f"{quote_sheet_name(title)}!{cells}", Token.OPERAND, Token.RANGE)] for title in titles]

    def spanned_sheets(self, argument: list[Node]) -> tuple[list[str], str] | None:
        nodes = meaningful(argument)
        parts = three_dimensional_parts(nodes[0].value) if len(nodes) == 1 and isinstance(nodes[0], Token) else None
        if parts is None or any(title not in self.sheet_titles for title in parts[:2]):
            return None
        first, last = sorted(map(self.sheet_titles.index, parts[:2]))
        return self.sheet_titles[first:last + 1], parts[2]

    def text_of(self, name: str, sheet: str) -> str | None:
        return self.names.get((sheet, name.casefold()), self.names.get(name.casefold()))

    def written_name(self, node: Token, sheet: str, depth: int) -> list[Node]:
        if not is_bare_name(node.value):
            return [node]
        table = self.tables.get(node.value.casefold())
        if table is not None:
            return [Token(table, Token.OPERAND, Token.RANGE)]
        text = self.text_of(node.value, sheet)
        if text is None:
            return [node]
        nodes = parse_formula("=" + text.strip())
        if nodes is None or depth >= DEEPEST_NAME or moves_with_its_reader(nodes):
            raise NotComputable
        return self.written_out(deepcopy(nodes), sheet, depth + 1)


def has_unknown_name(nodes: list[Node]) -> bool:
    return any(token.type == Token.OPERAND and token.subtype == Token.RANGE and is_bare_name(token.value) and not token.value.casefold().startswith(PARAMETER_PREFIX) for token in tokens_in(nodes))


def moves_with_its_reader(nodes: list[Node]) -> bool:
    return any(moves(token.value) for token in references_in(nodes))


def references_in(nodes: list[Node]) -> list[Token]:
    inner = [found for node in nodes for argument in (node.arguments if isinstance(node, Call) else [node.nodes] if isinstance(node, Group) else []) for found in references_in(argument)]
    return inner + [node for node in nodes if isinstance(node, Token) and node.type == Token.OPERAND and node.subtype == Token.RANGE and not is_bare_name(node.value) and "[" not in node.value]


def moves(reference: str) -> bool:
    ends = [parse_end(part.rest) for part in reference_parts(reference) or []]
    return any(end is not None and (end.row is not None and not end.row_absolute or end.column is not None and not end.column_absolute) for end in ends)


def data_range(sheet, table) -> str:
    min_column, min_row, max_column, max_row = range_boundaries(table.ref)
    first_row, last_row = min_row + (table.headerRowCount if table.headerRowCount is not None else 1), max_row - (table.totalsRowCount or 0)
    return f"{quote_sheet_name(sheet.title)}!{absolute_coordinate(f'{get_column_letter(min_column)}{first_row}:{get_column_letter(max_column)}{last_row}')}"
