from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sheet.declared.source_tables import Column, SourceTable, exact_number
from sheet.declared.units import Unit, computed_decimals
from sheet.declared.vocabulary import AVERAGED, COUNTED, SUMMED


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

    @property
    def name(self) -> str:
        return self.column.name

    @property
    def combine(self) -> str:
        return self.column.combine or (AVERAGED if self.column.unit.type == "percent" else SUMMED)

    @property
    def unit(self) -> Unit:
        return Unit("quantity") if self.combine == COUNTED else self.column.unit

    @property
    def range(self) -> str:
        return self.table.range(self.name)

    @property
    def has_mixed_units(self) -> bool:
        return self.combine != COUNTED and self.table.has_mixed_units(self.column)

    def given(self, members: dict) -> list[int]:
        index = self.table.index(self.name)
        return [position for position in self.table.rows_where(members) if self.table.rows[position][index] is not None]

    def is_partial(self, members: dict) -> bool:
        return self.combine != COUNTED and 0 < len(self.given(members)) < len(self.table.rows_where(members))

    def unit_of(self, members: dict) -> Unit | None:
        if self.combine == COUNTED:
            return self.unit
        units = {self.table.unit_at(position, self.column) for position in self.given(members)}
        return next(iter(units)) if len(units) == 1 else None

    def value(self, members: dict) -> Decimal | None:
        given = self.given(members)
        if not given or self.unit_of(members) is None:
            return None
        if self.combine == COUNTED:
            return Decimal(len(given))
        index = self.table.index(self.name)
        return COMBINING[self.combine]([exact_number(self.table.rows[position][index]) for position in given])

    def decimals(self, unit: Unit, values: list[Decimal]) -> int:
        if self.combine == COUNTED:
            return 0
        given = self.table.decimals(self.column, unit)
        return computed_decimals(unit, values, given) if self.combine == AVERAGED else given

    def format(self, unit: Unit, decimals: int) -> str:
        return self.table.format(self.column, unit, decimals)

    def missing_labels(self) -> list[str]:
        index = self.table.index(self.name)
        return [self.table.record_label(row, self.column) for row in self.table.rows if row[index] is None]
