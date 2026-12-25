from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from schemas.typed_values import parse_number
from sheet.column_fit import FittedCell
from sheet.declared.periods import period_labels
from sheet.declared.source_tables import invalid, quoted
from sheet.declared.units import Unit, declared_unit, given_decimals, labelled_format, written_number
from sheet.declared.vocabulary import PERIOD


PERIOD_FORMATS = {date: "yyyy-mm-dd", int: "0"}
TEXT_FORMAT = "@"
INPUT_WORDS = {"ko": {"name": "항목", "value": "값", "note": "비고"}, "en": {"name": "Input", "value": "Value", "note": "Note"}}


@dataclass(frozen=True)
class Assumption:
    name: str
    value: Decimal | str | int | date | None
    unit: Unit
    note: str | None
    row: int

    @property
    def is_period(self) -> bool:
        return self.unit.type == PERIOD

    @property
    def cell_value(self) -> float | str | int | date | None:
        if self.value is None or self.is_period:
            return self.value
        return float(self.value) if self.value % 1 else int(self.value)


@dataclass(frozen=True)
class Assumptions:
    language: str
    sheet: str
    entries: dict[str, Assumption] = field(default_factory=dict)

    @property
    def words(self) -> dict[str, str]:
        return INPUT_WORDS[self.language]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(name for name, entry in self.entries.items() if not entry.is_period)

    @property
    def period_names(self) -> tuple[str, ...]:
        return tuple(name for name, entry in self.entries.items() if entry.is_period)

    @property
    def has_notes(self) -> bool:
        return any(entry.note for entry in self.entries.values())

    @property
    def blanks(self) -> list[dict]:
        return [{"field": f"{self.sheet}!B{entry.row}", "label": entry.name} for entry in self.entries.values() if entry.value is None]

    def unit(self, name: str) -> Unit:
        return self.entries[name].unit

    def value(self, name: str) -> Decimal | str | int | date | None:
        return self.entries[name].value

    def address(self, name: str) -> str:
        return f"{quoted(self.sheet)}!$B${self.entries[name].row}"

    @property
    def fitted_cells(self) -> list[FittedCell]:
        return [cell for entry in self.entries.values() for cell in (FittedCell(entry.row, 1, entry.name, None, None), FittedCell(entry.row, 2, entry.cell_value, None, self.number_format(entry.name)))]

    def number_format(self, name: str) -> str:
        entry = self.entries[name]
        if entry.is_period:
            return PERIOD_FORMATS.get(type(entry.value), TEXT_FORMAT)
        return labelled_format(entry.unit, given_decimals(entry.unit, [entry.value]) if entry.value is not None else 0, self.language).code


def compiled_assumption(entry: dict, row: int, location: str) -> Assumption:
    if entry.get("type") == PERIOD:
        label = None if entry.get("value") is None else period_labels(entry["value"], 1, f"{location}.value")[0]
        return Assumption(entry["name"], label, Unit(PERIOD), entry.get("note"), row)
    written = written_number(entry["value"]) if isinstance(entry.get("value"), str) else None
    value, own_unit = written if written is not None else (None if entry.get("value") is None else parse_number(entry["value"], f"{location}.value"), None)
    declared = declared_unit(entry.get("type") or "quantity", entry.get("unit") or "")
    return Assumption(entry["name"], value, own_unit or declared, entry.get("note"), row)


def compiled_assumptions(entries: list[dict], language: str, location: str, sheet: str, first_row: int) -> Assumptions:
    compiled = {}
    for index, entry in enumerate(entries):
        if entry["name"] in compiled:
            raise invalid(f"{location}[{index}].name: {entry['name']!r} is declared twice", f"{location}[{index}].name", "give each assumption a name of its own")
        compiled[entry["name"]] = compiled_assumption(entry, first_row + index, f"{location}[{index}]")
    return Assumptions(language, sheet, compiled)
