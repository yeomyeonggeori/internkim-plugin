from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from schemas.expression import Scope, evaluate, referenced_paths
from sheet.declared.assumptions import Assumptions
from sheet.declared.source_tables import Column, SourceTable, exact_number
from sheet.declared.units import Unit, computed_decimals
from sheet.declared.vocabulary import AVERAGED, COUNTED, STATED, SUMMED


COMBINING = {
    SUMMED: lambda numbers: sum(numbers, Decimal(0)),
    AVERAGED: lambda numbers: sum(numbers, Decimal(0)) / len(numbers),
    "minimum": min,
    "maximum": max,
}


@dataclass(frozen=True)
class Measure:
    table: SourceTable
    column: Column
    assumptions: Assumptions
    combined_by: str | None = None

    @property
    def name(self) -> str:
        return self.column.name

    @property
    def combine(self) -> str:
        return self.combined_by or self.column.combine or (SUMMED if self.column.adds_up else AVERAGED)

    @property
    def ratio(self) -> object | None:
        return None if self.combined_by or self.column.combine else self.column.ratio

    @property
    def has_a_total(self) -> bool:
        return self.column.adds_up or self.ratio is not None

    @property
    def parts(self) -> dict[str, Measure]:
        names = dict.fromkeys(name for name in referenced_paths(self.ratio) if self.table.named(name))
        return {name: Measure(self.table, self.table.named(name), self.assumptions) for name in names}

    @property
    def unit(self) -> Unit:
        return Unit("quantity") if self.combine == COUNTED else self.column.unit

    @property
    def range(self) -> str:
        return self.table.range(self.name)

    @property
    def has_mixed_units(self) -> bool:
        return self.combine != COUNTED and self.table.has_mixed_units(self.column)

    @property
    def summed_parts(self) -> list[Measure]:
        return [leaf for part in self.parts.values() for leaf in (part.summed_parts if part.ratio is not None else [part])]

    def given(self, members: dict) -> list[int]:
        return self.given_among(self.table.rows_where(members))

    def given_among(self, positions: list[int]) -> list[int]:
        index = self.table.index(self.name)
        return [position for position in positions if self.table.rows[position][index] is not None]

    def unevenly_given_parts(self, members: dict) -> list[Measure]:
        positions = self.table.rows_where(members)
        return [part for part in self.summed_parts if len(part.given_among(positions)) < len(positions)]

    @property
    def is_nothing_without_records(self) -> bool:
        return self.table.blank_rows > 0 and self.ratio is None and self.combine in (SUMMED, COUNTED)

    def is_partial(self, members: dict) -> bool:
        return self.combine != COUNTED and self.table.is_partial_at(self.name, self.table.rows_where(members))

    def unit_of(self, members: dict) -> Unit | None:
        if self.combine == COUNTED:
            return self.unit
        units = {self.table.unit_at(position, self.column) for position in self.given(members)} or ({self.unit} if self.is_nothing_without_records else set())
        return next(iter(units)) if len(units) == 1 else None

    def value(self, members: dict) -> Decimal | None:
        return None if self.unit_of(members) is None else self.combined_over(self.table.rows_where(members))

    def combined_over(self, positions: list[int]) -> Decimal | None:
        if self.ratio is not None:
            return self.ratio_over(positions)
        given = self.given_among(positions)
        if not given:
            return Decimal(0) if self.is_nothing_without_records else None
        if self.combine == COUNTED:
            return Decimal(len(given))
        index = self.table.index(self.name)
        return COMBINING[self.combine]([exact_number(self.table.rows[position][index]) for position in given])

    def ratio_over(self, positions: list[int]) -> Decimal | None:
        parts = self.parts
        for part in self.summed_parts:
            positions = part.given_among(positions)
        return evaluate(self.ratio, Scope(value_of=lambda name: parts[name].combined_over(positions) if name in parts else self.assumptions.value(name)))

    def decimals(self, unit: Unit, values: list[Decimal]) -> int:
        if self.combine == COUNTED:
            return 0
        given = self.table.decimals(self.column, unit)
        return computed_decimals(unit, values, given) if self.combine == AVERAGED or self.ratio is not None else given

    def format(self, unit: Unit, decimals: int) -> str:
        return self.table.format(self.column, unit, decimals)

    def records_missing(self) -> tuple[str, ...]:
        return tuple(self.table.record_label(row) for position, row in enumerate(self.table.rows) if self.table.is_awaited(position, self.name))


class Attribute(Measure):
    @property
    def combine(self) -> str:
        return STATED

    @property
    def unit(self) -> Unit:
        return Unit(self.column.type)

    @property
    def has_a_total(self) -> bool:
        return False

    @property
    def has_mixed_units(self) -> bool:
        return False

    def stated(self, members: dict) -> object:
        return next((self.table.rows[position][self.table.index(self.name)] for position in self.given(members)), None)

    def key_among(self, dimensions: list[Column]) -> Column | None:
        return next((dimension for dimension in reversed(dimensions) if self.is_single_per(dimension)), None)

    def is_single_per(self, dimension: Column) -> bool:
        pairs = set(self.table.rows_by((dimension.name, self.name)))
        return len(pairs) == len(self.table.rows_by((dimension.name,)))
