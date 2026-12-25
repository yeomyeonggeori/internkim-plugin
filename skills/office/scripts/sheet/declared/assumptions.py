from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from schemas.typed_values import parse_number
from sheet.declared.source_tables import FIRST_ROW, invalid, quoted
from sheet.declared.units import Unit, declared_unit, given_decimals, labelled_format, written_number


ASSUMPTION_WORDS = {
    "ko": {"sheet": "가정", "name": "항목", "value": "값", "note": "비고"},
    "en": {"sheet": "Assumptions", "name": "Assumption", "value": "Value", "note": "Note"},
}


@dataclass(frozen=True)
class Assumption:
    name: str
    value: Decimal | None
    unit: Unit
    note: str | None
    row: int


@dataclass(frozen=True)
class Assumptions:
    language: str
    entries: dict[str, Assumption] = field(default_factory=dict)

    @property
    def words(self) -> dict[str, str]:
        return ASSUMPTION_WORDS[self.language]

    @property
    def sheet(self) -> str:
        return self.words["sheet"]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(self.entries)

    @property
    def has_notes(self) -> bool:
        return any(entry.note for entry in self.entries.values())

    @property
    def blanks(self) -> list[dict]:
        return [{"field": f"{self.sheet}!B{entry.row}", "label": entry.name} for entry in self.entries.values() if entry.value is None]

    def unit(self, name: str) -> Unit:
        return self.entries[name].unit

    def value(self, name: str) -> Decimal | None:
        return self.entries[name].value

    def address(self, name: str) -> str:
        return f"{quoted(self.sheet)}!$B${self.entries[name].row}"

    def number_format(self, name: str) -> str:
        entry = self.entries[name]
        return labelled_format(entry.unit, given_decimals(entry.unit, [entry.value]) if entry.value is not None else 0, self.language)


def compiled_assumption(entry: dict, row: int, location: str) -> Assumption:
    written = written_number(entry["value"]) if isinstance(entry.get("value"), str) else None
    value, own_unit = written if written is not None else (None if entry.get("value") is None else parse_number(entry["value"], f"{location}.value"), None)
    declared = declared_unit(entry.get("type") or "quantity", entry.get("unit") or "")
    return Assumption(entry["name"], value, own_unit or declared, entry.get("note"), row)


def compiled_assumptions(entries: list[dict], language: str, location: str) -> Assumptions:
    compiled = {}
    for index, entry in enumerate(entries):
        if entry["name"] in compiled:
            raise invalid(f"{location}[{index}].name: {entry['name']!r} is declared twice", f"{location}[{index}].name", "give each assumption a name of its own")
        compiled[entry["name"]] = compiled_assumption(entry, FIRST_ROW + index, f"{location}[{index}]")
    return Assumptions(language, compiled)
