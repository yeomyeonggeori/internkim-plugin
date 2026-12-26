from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal

from core.number_format import displayed
from schemas.expression import referenced_paths
from schemas.typed_values import parse_number
from sheet.column_fit import FittedCell
from sheet.declared.formula_language import parse_formula
from sheet.declared.moments import Moment, is_moment, moment_format, written_moment
from sheet.declared.periods import period_labels
from sheet.declared.source_tables import distinct, invalid, quoted
from sheet.declared.units import Unit, declared_unit, given_decimals, labelled_format, written_number
from sheet.declared.view_formulas import excel_text
from sheet.declared.vocabulary import PERIOD


YEAR_FORMAT = "0"
TEXT_FORMAT = "@"
INPUT_WORDS = {"ko": {"name": "항목", "value": "값", "note": "비고"}, "en": {"name": "Input", "value": "Value", "note": "Note"}}


@dataclass(frozen=True)
class Assumption:
    name: str
    value: Decimal | str | int | Moment | None
    unit: Unit
    note: str | None
    sheet: str
    row: int
    letter: str = "B"
    location: str = ""
    expression: object = None

    @property
    def address(self) -> str:
        return f"{quoted(self.sheet)}!${self.letter}${self.row}"

    @property
    def is_period(self) -> bool:
        return self.unit.type == PERIOD

    @property
    def cell_value(self) -> float | str | int | Moment | None:
        if self.value is None or self.is_period:
            return self.value
        return float(self.value) if self.value % 1 else int(self.value)


@dataclass
class Assumptions:
    language: str
    sheet: str
    entries: dict[str, Assumption] = field(default_factory=dict)
    on_a_page: set[str] = field(default_factory=set)
    left_out: set[str] = field(default_factory=set)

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
        return any(entry.note for entry in self.listed)

    @property
    def blanks(self) -> list[dict]:
        return [{"field": f"{entry.sheet}!{entry.letter}{entry.row}", "label": entry.name} for entry in self.entries.values() if entry.value is None and entry.expression is None]

    def unit(self, name: str) -> Unit:
        return self.entries[name].unit

    def value(self, name: str) -> Decimal | str | int | Moment | None:
        return self.entries[name].value

    def address(self, name: str) -> str:
        return self.entries[name].address

    def content(self, name: str) -> object:
        entry = self.entries[name]
        if entry.expression is None:
            return entry.cell_value
        formula, blank = excel_text(entry.expression, lambda call: None, self.address), [self.address(read) for read in distinct(referenced_paths(entry.expression)) if self.value(read) is None]
        return f'=IF(COUNT({",".join(blank)})<{len(blank)},"",{formula})' if blank else f"={formula}"

    def names_following(self, name: str) -> set[str]:
        following = {entry.name for entry in self.entries.values() if entry.expression is not None and name in referenced_paths(entry.expression)}
        return {name}.union(*(self.names_following(other) for other in following - {name}))

    @property
    def listed(self) -> list[Assumption]:
        return [entry for entry in self.entries.values() if entry.name not in self.on_a_page | self.left_out]

    def leave_out(self, names: list[str]) -> None:
        self.left_out |= {*names}

    def stand_on_a_page(self, name: str, sheet: str, letter: str, row: int) -> None:
        if name not in self.on_a_page:
            self.on_a_page.add(name)
            self.entries[name] = replace(self.entries[name], sheet=sheet, letter=letter, row=row)

    def list_from(self, sheet: str, first_row: int, letter: str = "B") -> None:
        self.sheet = sheet
        for row, entry in enumerate(self.listed, start=first_row):
            self.entries[entry.name] = replace(entry, sheet=sheet, row=row, letter=letter)

    def shown(self, name: str) -> str:
        return "" if self.value(name) is None else displayed(self.entries[name].cell_value, self.number_format(name)).text

    @property
    def fitted_cells(self) -> list[FittedCell]:
        return [cell for entry in self.listed for cell in (FittedCell(entry.row, 1, entry.name, None, None), FittedCell(entry.row, 2, entry.cell_value, None, self.number_format(entry.name)))]

    def number_format(self, name: str) -> str:
        entry = self.entries[name]
        if entry.is_period:
            shown_as = moment_format(entry.value)
            return shown_as.code if shown_as else YEAR_FORMAT if isinstance(entry.value, int) else TEXT_FORMAT
        return labelled_format(entry.unit, given_decimals(entry.unit, [entry.value]) if entry.value is not None else 0, self.language).code


def compiled_assumption(entry: dict, sheet: str, row: int, location: str, names: tuple[str, ...]) -> Assumption:
    if entry.get("formula"):
        given = declared_assumption(entry, sheet, row, location)
        return replace(given, value=None, expression=parse_formula(entry["formula"], entry["formulaAt"], names))
    return declared_assumption(entry, sheet, row, location)


def declared_assumption(entry: dict, sheet: str, row: int, location: str) -> Assumption:
    if entry.get("type") == PERIOD or is_moment(written_label(entry)):
        label = None if entry.get("value") is None else period_labels(entry["value"], 1, f"{location}.value")[0]
        return Assumption(entry["name"], label, Unit(PERIOD), entry.get("note"), sheet, row, location=location)
    written = written_number(entry["value"]) if isinstance(entry.get("value"), str) else None
    value, own_unit = written if written is not None else (None if entry.get("value") is None else parse_number(entry["value"], f"{location}.value"), None)
    declared = declared_unit(entry.get("type") or "quantity", entry.get("unit") or "")
    return Assumption(entry["name"], value, own_unit or declared, entry.get("note"), sheet, row, location=location)


def written_label(entry: dict) -> object:
    return written_moment(entry["value"].strip()) if isinstance(entry.get("value"), str) else None


def compiled_assumptions(entries: list[dict], language: str, location: str, sheet: str, first_row: int) -> Assumptions:
    compiled, names = {}, tuple(entry["name"] for entry in entries)
    for index, entry in enumerate(entries):
        if entry["name"] in compiled:
            raise invalid(f"{location}[{index}].name: {entry['name']!r} is declared twice", f"{location}[{index}].name", "give each assumption a name of its own")
        compiled[entry["name"]] = compiled_assumption(entry, sheet, first_row + index, f"{location}[{entry.get('at', index)}]", names)
    return Assumptions(language, sheet, compiled)
