from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property

from sheet.declared.assumptions import Assumptions
from sheet.declared.source_tables import Column, SourceTable, invalid
from sheet.declared.moments import is_moment, moment_unit
from sheet.declared.units import TEXT, Unit


@dataclass(frozen=True)
class DeclaredNames:
    tables: tuple[SourceTable, ...]
    assumptions: Assumptions

    @cached_property
    def of_other_tables(self) -> dict[str, tuple[SourceTable, Column]]:
        return {f"{table.name}.{column.name}": (table, column) for table in self.tables for column in table.columns}

    @cached_property
    def single_figures(self) -> dict[str, list[tuple[SourceTable, Column]]]:
        found: dict[str, list[tuple[SourceTable, Column]]] = {}
        for table in self.tables:
            for column in table.columns if table.holds_single_figures else ():
                found.setdefault(column.name, []).append((table, column))
        return found

    def single_figure(self, name: str, document: str | None, location: str) -> tuple[SourceTable, Column] | None:
        candidates = self.single_figures.get(name, [])
        beside = [found for found in candidates if found[0].document == document] or candidates
        if len(beside) > 1:
            raise invalid(f"{location}: {name!r} stands in {' and in '.join(table.name for table, _ in beside)}", location, f"write {beside[0][0].name}.{name}")
        return beside[0] if beside else None

    @cached_property
    def every(self) -> tuple[str, ...]:
        spreads = [name for table in self.tables if table.spread is not None for name in (table.spread.name, f"{table.name}.{table.spread.name}")]
        return (*self.assumptions.entries, *(column.name for table in self.tables for column in table.columns), *self.of_other_tables, *spreads)

    def is_single(self, name: str) -> bool:
        return name in self.assumptions.entries

    def address(self, name: str) -> str:
        return self.assumptions.address(name)

    def value(self, name: str):
        return self.assumptions.value(name)

    def is_open(self, name: str) -> bool:
        return self.assumptions.value(name) is None

    def unit(self, name: str) -> Unit:
        unit = self.assumptions.unit(name)
        if not self.assumptions.entries[name].is_period:
            return unit
        value = self.assumptions.value(name)
        return moment_unit(value) if is_moment(value) else TEXT

    def is_bare_factor(self, name: str) -> bool:
        value = self.assumptions.value(name)
        return isinstance(value, Decimal) and value % 1 != 0 and self.assumptions.unit(name) == Unit("quantity")

    def column(self, name: str, table: SourceTable, location: str) -> tuple[SourceTable, Column]:
        if table.named(name):
            return table, table.named(name)
        if name in self.of_other_tables:
            return self.of_other_tables[name]
        single = self.single_figure(name, table.document, location)
        if single is not None:
            return single
        owners = [f"{other.name}.{name}" for other in self.tables if other.named(name)]
        raise invalid(f"{location}: {name!r} is a column of another table; write {' or '.join(owners)}", location)


def lookup_keys(other: SourceTable, own: SourceTable, location: str) -> tuple[str, ...]:
    keys = other.identifying_dimensions
    missing = [key for key in keys if own.named(key) is None]
    if missing and other.has_one_row:
        return ()
    if missing:
        raise invalid(f"{location}: {other.name} is read by {' and '.join(map(repr, keys))}, and {own.name} has no column {missing[0]!r}", location, f"give both tables the column they share under one name, or write sum(), count(), average(), min() or max() of a column of {other.name}")
    if len(other.rows_by(keys)) < len(other.rows):
        repeated = next(members for members, positions in other.rows_by(keys).items() if len(positions) > 1)
        raise invalid(f"{location}: {other.name} has two rows for {' '.join(map(str, repeated))!r}; a table read by name has one row per name", location)
    return keys


def matching_keys(other: SourceTable, own: SourceTable, location: str) -> tuple[str, ...]:
    keys = tuple(key for key in own.identifying_dimensions if other.named(key))
    if not keys and not own.has_one_row and own.under != other.name:
        raise invalid(f"{location}: {own.name} and {other.name} share no column to match rows by: {own.identifying_dimensions[0]!r}, which names the rows of {own.name}, must also be a column of {other.name}", location, f"give both that column; or, to add up different columns of {other.name}, use a table of one row with a formula column for each figure, such as sum({other.name}.{other.columns[-1].name})")
    return keys
