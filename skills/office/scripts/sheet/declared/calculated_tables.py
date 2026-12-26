from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from functools import cached_property, partial
import os
import tempfile

from openpyxl import Workbook
from openpyxl.utils.datetime import from_excel

from schemas.expression import Binary, Call, Number, Path, Text, referenced_paths
from schemas.typed_values import NUMBER_TYPES
from sheet.declared.assumptions import Assumptions
from sheet.declared.column_behavior import behavior_of, multiplied_names, nodes_in
from sheet.declared.declared_names import DeclaredNames, lookup_keys, matching_keys
from sheet.declared.formula_language import parse_formula
from sheet.declared.printed_amounts import rounded_as_printed
from sheet.declared.row_formulas import AGGREGATES, FALLBACK_FUNCTIONS, Gaps, RowWriter, missed_rows, per_row_parts, rewritten, without_fallbacks
from sheet.declared.source_tables import Column, SourceTable, invalid, plain_number
from sheet.declared.units import DATE, TEXT, Unit, declared_unit
from sheet.declared.view_formulas import denominators, result_unit
from sheet.declared.vocabulary import FIXED, RATIO, STANDS_ALONE
from sheet.formulas.evaluation import BOOLEAN, ERROR, NUMBER, TEXT as TEXT_CELL, CachedValue, evaluate_workbook


@dataclass(frozen=True)
class ComputedColumn:
    table: str
    name: str
    location: str
    expression: object

    @property
    def key(self) -> tuple[str, str]:
        return self.table, self.name


@dataclass(frozen=True)
class CalculatedTables:
    tables: list[SourceTable]
    read_columns: frozenset[tuple[str, str]]
    singles_behind: dict[tuple[str, str], frozenset[str]]


class Calculation:
    def __init__(self, tables: list[SourceTable], assumptions: Assumptions):
        self.tables = {table.name: table for table in tables}
        self.assumptions = assumptions
        self.computed = [
            ComputedColumn(table.name, column.name, location, parse_formula(column.formula, location, self.names.every))
            for table in tables for column in table.columns if column.is_computed
            for location in [f"{table.location_of(column.name)}.formula"]
        ]

    @property
    def names(self) -> DeclaredNames:
        return DeclaredNames(tuple(self.tables.values()), self.assumptions)

    def work_out_assumptions(self) -> None:
        entries = self.assumptions.entries
        if all(entry.expression is None for entry in entries.values()):
            return
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = self.assumptions.sheet
        for entry in entries.values():
            sheet[f"{entry.letter}{entry.row}"] = self.assumptions.content(entry.name)
        values = evaluated(workbook)
        for entry in [entry for entry in entries.values() if entry.expression is not None]:
            value = values.get((entry.sheet, f"{entry.letter}{entry.row}"))
            if value is None or value.cell_type not in (NUMBER, TEXT_CELL):
                raise invalid(f"{entry.location}: {entry.name!r} cannot be worked out from the other inputs{f', which gives {value.text}' if value else ''}", entry.location)
            entries[entry.name] = replace(entry, value=Decimal(value.text) if value.cell_type == NUMBER else None)

    def calculated(self) -> CalculatedTables:
        self.work_out_assumptions()
        if self.computed:
            self.computed = self.in_reading_order()
            self.settle_units()
            self.settle_behaviors()
            self.round_printed_amounts()
            self.write_formulas(self.possible_gaps(), tests_zero=lambda column: True)
            self.fill_values(self.evaluated_values())
            self.mark_partial_values()
        return CalculatedTables(list(self.tables.values()), frozenset(self.read_columns), self.singles_behind())

    def write_placed_formulas(self) -> None:
        actual = self.actual_gaps()
        self.write_formulas(actual, tests_zero=lambda column: column.key in actual.open_columns)
        self.write_rows_to_fill(actual)

    def write_rows_to_fill(self, actual: Gaps) -> None:
        names = self.names
        for column in self.computed:
            table = self.tables[column.table]
            if not table.blank_rows:
                continue
            own = {(table.name, other.name) for other in table.columns}
            others = frozenset((table.name, other) for other in self.tables)
            gaps = Gaps(actual.open_columns | own, others, others)
            table.formulas.update({(position, column.name): RowWriter(names, table, position, column.location, gaps).formula(column.expression, True) for position in range(len(table.rows), table.row_count)})

    @cached_property
    def listings(self) -> dict[tuple[str, str], str]:
        found = {(table.name, column.name): other.name for table in self.tables.values() for column in table.columns if column.type == "text" for other in self.tables.values() if other is not table and other.is_list_of(column.name)}
        for column in self.computed:
            own = self.tables[column.table]
            read = [((own.name, keys), other) for other, _ in self.lookups_in(column) if len(keys := lookup_keys(self.tables[other], own, column.location)) == 1]
            added = [((other, keys), own.name) for other in self.tables_added_by(column) if len(keys := matching_keys(self.tables[other], own, column.location)) == 1]
            found |= {(table, keys[0]): listing for (table, keys), listing in [*added, *read]}
        return found

    def tables_added_by(self, column: ComputedColumn) -> set[str]:
        named = [node.arguments[0].name for node in nodes_in(column.expression) if is_aggregate(node) and isinstance(node.arguments[0], Path) and not self.names.is_single(node.arguments[0].name)]
        return {self.names.column(name, self.tables[column.table], column.location)[0].name for name in named} - {column.table}

    def singles_behind(self) -> dict[tuple[str, str], frozenset[str]]:
        behind: dict[tuple[str, str], frozenset[str]] = {}
        for column in self.computed:
            table = self.tables[column.table]
            own = {name for name in referenced_paths(column.expression) if table.named(name) is None and self.names.is_single(name)}
            behind[column.key] = frozenset(own.union(*(behind.get(key, frozenset()) for key in self.columns_read_by(column, column.expression))))
        return behind

    @cached_property
    def read_columns(self) -> set[tuple[str, str]]:
        return {key for column in self.computed for key in self.columns_read_by(column, column.expression)}

    def columns_read_by(self, column: ComputedColumn, expression) -> set[tuple[str, str]]:
        table = self.tables[column.table]
        names = [name for name in referenced_paths(expression) if table.named(name) or not self.names.is_single(name)]
        read = [self.names.column(name, table, column.location) for name in names]
        return {(other.name, found.name) for other, found in read}

    def in_reading_order(self) -> list[ComputedColumn]:
        by_key, ordered = {column.key: column for column in self.computed}, {}

        def visit(column: ComputedColumn, waiting: tuple) -> None:
            if column.key in ordered:
                return
            if column in waiting:
                circle = ", which reads ".join(other.name for other in (*waiting[waiting.index(column):], column))
                raise invalid(f"{column.location}: {circle.replace(', which reads ', ' reads ', 1)}", column.location, "read the row above with previous(column, first value) in one of them")
            for key in sorted(self.columns_read_by(column, without_earlier_rows(column.expression)) & set(by_key)):
                visit(by_key[key], (*waiting, column))
            ordered[column.key] = column

        for column in self.computed:
            visit(column, ())
        return list(ordered.values())

    def replace_column(self, key: tuple[str, str], **changes) -> None:
        table = self.tables[key[0]]
        columns = [replace(column, **changes) if column.name == key[1] else column for column in table.columns]
        self.tables[key[0]] = replace(table, columns=columns)

    def settle_units(self) -> None:
        for column in self.computed:
            table = self.tables[column.table]
            unit = self.settled_unit(column, table.named(column.name))
            self.replace_column(column.key, unit=unit, type=unit.type, role=self.settled_role(table.named(column.name), unit))

    def settled_unit(self, column: ComputedColumn, declared: Column) -> Unit:
        inferred = result_unit(column.expression, partial(self.unit_of_name, column)) or Unit("quantity")
        if declared.type is None:
            return declared_unit(inferred.type, declared.unit.name or inferred.name)
        name = declared.unit.name or (inferred.name if inferred.type == declared.type else self.first_currency_read(column) if declared.type == "amount" else "")
        return declared_unit(declared.type, name)

    def settled_role(self, declared: Column, unit: Unit) -> str:
        return declared.role or ("measure" if unit.type in NUMBER_TYPES or declared.combine else "dimension")

    def first_currency_read(self, column: ComputedColumn) -> str:
        units = [self.unit_of_name(column, name) for name in referenced_paths(column.expression)]
        return next((unit.name for unit in units if unit.type == "amount"), "")

    def unit_of_name(self, column: ComputedColumn, name: str) -> Unit:
        table = self.tables[column.table]
        if table.named(name) is None and self.names.is_single(name):
            return self.names.unit(name)
        found = self.names.column(name, table, column.location)[1]
        return found.unit if found.type in NUMBER_TYPES else DATE if found.type == "date" else TEXT

    def settle_behaviors(self) -> None:
        per_unit = self.columns_per_unit()
        for key in per_unit:
            self.replace_column(key, behavior=STANDS_ALONE)
        for column in self.computed:
            expression = without_fallback(column.expression)
            behavior = STANDS_ALONE if column.key in per_unit else behavior_of(expression, partial(self.behavior_of_name, column), lambda name: self.tables[column.table].named(name) is not None)
            self.replace_column(column.key, behavior=behavior, expression=expression)

    def round_printed_amounts(self) -> None:
        per_unit = self.columns_per_unit()
        self.computed = [replace(column, expression=rounded_as_printed(column.expression, self.unit_of(column).currency)) if self.is_printed_amount(column) and column.key not in per_unit else column for column in self.computed]

    def unit_of(self, column: ComputedColumn) -> Unit:
        return self.tables[column.table].named(column.name).unit

    def is_printed_amount(self, column: ComputedColumn) -> bool:
        table, unit = self.tables[column.table], self.unit_of(column)
        is_a_line_of_money = table.document is not None or not table.has_one_row and table.named(column.name).adds_up
        return is_a_line_of_money and unit.currency is not None and not unit.each

    def columns_per_unit(self) -> set[tuple[str, str]]:
        found = set()
        for column in self.computed:
            table = self.tables[column.table]
            for names in multiplied_names(column.expression):
                counts_units = any(table.named(name) and table.named(name).type == "quantity" for name in names)
                columns = self.columns_read_by(column, tuple_of_paths(names)) if counts_units else set()
                found |= {(owner, name) for owner, name in columns if self.tables[owner].named(name).type == "amount"}
        return found

    def behavior_of_name(self, column: ComputedColumn, name: str) -> str:
        table = self.tables[column.table]
        own = table.named(name)
        if own is None and self.names.is_single(name):
            return FIXED
        if own is None:
            other, own = self.names.column(name, table, column.location)
            if other.has_one_row:
                return FIXED
            if len(table.rows_by(lookup_keys(other, table, column.location))) < len(table.rows):
                return STANDS_ALONE
        return own.behavior if own.type in ("amount", "quantity") or own.behavior == RATIO else STANDS_ALONE

    def possible_gaps(self) -> Gaps:
        gaps = Gaps(frozenset(self.open_typed_columns()), frozenset(self.missed_lookups()), frozenset(self.unmatched_aggregates()))
        while True:
            opened = {column.key for column in self.computed if self.may_stay_blank(column, gaps)}
            if opened <= gaps.open_columns:
                return gaps
            gaps = replace(gaps, open_columns=gaps.open_columns | opened)

    def open_typed_columns(self) -> set[tuple[str, str]]:
        return {(table.name, column.name) for table in self.tables.values() for index, column in enumerate(table.columns) if not column.is_computed and any(row[index] is None for row in table.rows)}

    def missed_lookups(self) -> set[tuple[str, str]]:
        return {(column.table, other) for column in self.computed for other, _ in self.lookups_in(column) if self.missed_by(column, other)}

    def unmatched_aggregates(self) -> set[tuple[str, str]]:
        return {(column.table, other) for column in self.computed for other in self.tables_added_by(column) if missed_rows(self.tables[column.table], self.tables[other], matching_keys(self.tables[other], self.tables[column.table], column.location))}

    @property
    def gathering_tables(self) -> set[str]:
        typed = {table.name for table in self.tables.values() if any(column.holds_numbers for column in table.typed_columns)}
        aggregates = {(column.table, owner) for column in self.computed for node in nodes_in(column.expression) if is_aggregate(node) for owner, _ in self.columns_read_by(column, node)}
        read = {owner for column in self.computed for owner, _ in self.columns_read_by(column, column.expression) if owner != column.table}
        return {table for table, owner in aggregates if owner != table} - typed - read

    def missed_by(self, column: ComputedColumn, other: str) -> list[int]:
        own = self.tables[column.table]
        return missed_rows(own, self.tables[other], lookup_keys(self.tables[other], own, column.location))

    def tallies_in(self, table: str) -> set[str]:
        found: set[str] = set()
        for column in (column for column in self.computed if column.table == table):
            found |= {column.name} if is_tally(column.expression, found) else set()
        return found

    def lookups_in(self, column: ComputedColumn) -> set[tuple[str, str]]:
        read = self.columns_read_by(column, without_aggregates(per_row_parts(column.expression)))
        return {(owner, name) for owner, name in read if owner != column.table}

    def may_stay_blank(self, column: ComputedColumn, gaps: Gaps) -> bool:
        table = self.tables[column.table]
        divides = any(not isinstance(denominator, Path) or not self.names.is_single(denominator.name) for denominator in denominators(without_fallbacks(column.expression)))
        names = self.names
        writers = [RowWriter(names, table, position, column.location, gaps) for position in {0, len(table.rows) - 1} if table.rows]
        return divides or any(any(writer.needs(per_row_parts(column.expression))) for writer in writers)

    def write_formulas(self, gaps: Gaps, tests_zero) -> None:
        names = self.names
        for column in self.computed:
            table = self.tables[column.table]
            table.formulas.update({(position, column.name): RowWriter(names, table, position, column.location, gaps).formula(column.expression, tests_zero(column)) for position in range(len(table.rows))})

    def evaluated_values(self) -> dict[tuple[str, str], CachedValue]:
        workbook = Workbook()
        workbook.remove(workbook.active)
        for table in self.tables.values():
            sheet = workbook.create_sheet(table.sheet)
            for column in table.columns:
                for position, row in enumerate(table.rows):
                    sheet[table.cell(column.name, position)] = table.content(position, column)
        if self.assumptions.entries:
            sheet = workbook.create_sheet(self.assumptions.sheet)
            for entry in self.assumptions.entries.values():
                sheet.cell(entry.row, 2, entry.cell_value)
        return evaluated(workbook)

    def fill_values(self, values: dict[tuple[str, str], CachedValue]) -> None:
        for column in self.computed:
            table = self.tables[column.table]
            declared, index = table.named(column.name), table.index(column.name)
            found = [self.value_of(column, position, values.get((table.sheet, table.cell(column.name, position)))) for position in range(len(table.rows))]
            for row, value in zip(table.rows, found):
                row[index] = value
            self.settle_text(column, declared, found)
        self.tables = {name: replace(table) for name, table in self.tables.items()}

    def value_of(self, column: ComputedColumn, position: int, value: CachedValue | None):
        table = self.tables[column.table]
        record = f"{column.location}: {table.record_label(table.rows[position]) or f'row {position + 1}'}"
        if value is None:
            raise invalid(f"{record}: {table.named(column.name).formula!r} uses a function office cannot compute, so its cells would open empty", column.location, "write it with + - * / and the common functions")
        if value.cell_type == ERROR:
            raise invalid(f"{record}: {table.named(column.name).formula!r} gives {value.text}", column.location, "give the rows it reads the values it needs, or write IFERROR(..., value) for a row that has none")
        if value.cell_type == BOOLEAN:
            raise invalid(f"{record}: {table.named(column.name).formula!r} is true or false and no figure; write if(comparison, x, y)", column.location)
        if value.cell_type != NUMBER:
            return value.text or None
        number = Decimal(value.text)
        return from_excel(float(number)).date() if table.named(column.name).type == "date" else plain_number(number)

    def settle_text(self, column: ComputedColumn, declared: Column, found: list) -> None:
        if declared.type in NUMBER_TYPES and any(isinstance(value, str) for value in found):
            self.replace_column(column.key, type="text", unit=TEXT, role="dimension", behavior=STANDS_ALONE)

    def actual_gaps(self) -> Gaps:
        blank = {column.key for column in self.computed if any(row[self.tables[column.table].index(column.name)] is None for row in self.tables[column.table].rows)}
        return Gaps(frozenset(self.open_typed_columns() | blank), frozenset(self.missed_lookups()), frozenset(self.unmatched_aggregates()))

    def mark_partial_values(self) -> None:
        for column in self.computed:
            table = self.tables[column.table]
            for position in range(len(table.rows)):
                is_given = table.rows[position][table.index(column.name)] is not None
                if is_given and any(self.tables[owner].is_partial_at(name, rows) for owner, name, rows in self.rows_read(column, position)):
                    table.partial.add((position, column.name))

    def rows_read(self, column: ComputedColumn, position: int):
        table = self.tables[column.table]
        for node in nodes_in(per_row_parts(column.expression)):
            if is_aggregate(node):
                other, found = self.names.column(node.arguments[0].name, table, column.location)
                keys = () if other.name == table.name else matching_keys(other, table, column.location)
                yield other.name, found.name, self.matched_rows(table, position, other, keys)
        for owner, name in self.columns_read_by(column, without_aggregates(without_earlier_rows(per_row_parts(column.expression)))):
            other = self.tables[owner]
            yield owner, name, [position] if owner == table.name else self.matched_rows(table, position, other, lookup_keys(other, table, column.location))

    def matched_rows(self, own: SourceTable, position: int, other: SourceTable, keys: tuple[str, ...]) -> list[int]:
        if not keys:
            return list(range(len(other.rows)))
        return other.matched_rows(keys, own.members_at(position, keys))

    def missed_values(self) -> list[dict]:
        missed = {}
        for column in self.computed:
            own = self.tables[column.table]
            for other in sorted({owner for owner, _ in self.lookups_in(column)}):
                keys = lookup_keys(self.tables[other], own, column.location)
                for position in self.missed_by(column, other):
                    wanted = " ".join(map(str, own.members_at(position, keys)))
                    missed.setdefault((other, wanted), {"field": f"{own.sheet}!{own.cell(keys[0], position)}", "label": f"{other} has no row for {wanted!r}"})
        return list(missed.values())


def evaluated(workbook: Workbook) -> dict[tuple[str, str], CachedValue]:
    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "tables.xlsx")
        workbook.save(path)
        return evaluate_workbook(path).values


def tuple_of_paths(names: set[str]):
    return Call("paths", tuple(Path(name) for name in sorted(names)))


def is_tally(expression, tallies: set[str]) -> bool:
    if isinstance(expression, Number):
        return expression.value in (0, 1)
    if isinstance(expression, Path):
        return expression.name in tallies
    if isinstance(expression, Binary):
        return expression.operator in ("+", "-", "*", "/") and is_tally(expression.left, tallies) and is_tally(expression.right, tallies)
    if not isinstance(expression, Call) or expression.function not in ("if", *FALLBACK_FUNCTIONS):
        return False
    return all(is_tally(result, tallies) for result in expression.arguments[int(expression.function == "if"):])


def without_fallback(expression):
    if not isinstance(expression, Call):
        return expression
    if expression.function in FALLBACK_FUNCTIONS:
        return expression.arguments[0]
    return guarded_division(expression) or expression


def guarded_division(call: Call) -> object | None:
    if call.function.casefold() != "if" or len(call.arguments) != 3:
        return None
    comparison, *results = call.arguments
    is_zero_test = isinstance(comparison, Binary) and comparison.right == Number(Decimal(0))
    return next((result for result, other in (results, reversed(results)) if is_zero_test and comparison.left in denominators(result) and isinstance(other, (Number, Text))), None)


def without_earlier_rows(expression):
    return rewritten(expression, lambda part: without_earlier_rows(part.arguments[1]) if isinstance(part, Call) and part.function == "previous" else None)


def is_aggregate(expression) -> bool:
    return isinstance(expression, Call) and expression.function in AGGREGATES and len(expression.arguments) == 1


def without_aggregates(expression):
    return rewritten(expression, lambda part: Call("read", ()) if is_aggregate(part) else None)
