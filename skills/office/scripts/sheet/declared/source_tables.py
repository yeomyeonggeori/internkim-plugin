from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
import datetime
from functools import cached_property
import io
import re

from openpyxl.utils import get_column_letter

from core.excel_limits import fitting_sheet_name
from core.office_inputs import read_text_input
from core.office_result import OfficeFailure
from schemas.typed_values import NUMBER_TYPES, parse_number
from sheet.declared.units import NumberFormat, Unit, declared_unit, given_decimals, header_with_unit, labelled_format, number_format, written_number
from sheet.declared.vocabulary import COUNTED
from sheet.workbook.cell_values import ISO_DATE, MAXIMUM_SIGNIFICANT_DIGITS, count_significant_digits, typed_date
from sheet.workbook_declaration import DECLARATION_INVALID


HEADER_ROW = 2
FIRST_ROW = HEADER_ROW + 1
WHOLE_NUMBER = re.compile(r"-?(0|[1-9][0-9]*)")


def invalid(message: str, location: str, suggestion: str | None = None) -> OfficeFailure:
    return OfficeFailure(DECLARATION_INVALID.issue(message, location, suggestion))


def quoted(sheet_name: str) -> str:
    return "'" + sheet_name.replace("'", "''") + "'"


def distinct(values) -> list:
    return list(dict.fromkeys(values))


def plain_number(number: Decimal) -> int | float:
    return int(number) if number == number.to_integral_value() else float(number)


def exact_number(value: int | float) -> Decimal:
    return Decimal(str(value))


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    role: str
    unit: Unit
    combine: str | None
    keeps_order: bool
    letter: str

    @property
    def holds_numbers(self) -> bool:
        return self.role == "measure" and self.type in NUMBER_TYPES

    @property
    def adds_up(self) -> bool:
        return self.combine is not None or self.unit.type != "percent"


@dataclass
class SourceTable:
    name: str
    columns: list[Column]
    rows: list[list]
    language: str
    cell_units: dict = field(default_factory=dict)
    note_row: int | None = None

    @property
    def sheet(self) -> str:
        return fitting_sheet_name(self.name)

    @property
    def last_row(self) -> int:
        return max(FIRST_ROW, FIRST_ROW + len(self.rows) - 1)

    @property
    def dimensions(self) -> list[Column]:
        return [column for column in self.columns if column.role == "dimension"]

    def named(self, name: str) -> Column | None:
        return next((column for column in self.columns if column.name == name), None)

    def range(self, name: str) -> str:
        letter = self.named(name).letter
        return f"{quoted(self.sheet)}!${letter}${FIRST_ROW}:${letter}${self.last_row}"

    def blanks_in(self, column_names: set[str]) -> set[tuple[int, str]]:
        return {(position, column.name) for index, column in enumerate(self.columns) if column.name in column_names for position, row in enumerate(self.rows) if row[index] is None}

    def record_label(self, row: list) -> str:
        members = [row[self.index(name)] for name in self.identifying_dimensions]
        return " ".join(str(member) for member in members if member is not None)

    @cached_property
    def identifying_dimensions(self) -> tuple[str, ...]:
        names = tuple(dimension.name for dimension in self.dimensions)
        leading = (names[:count] for count in range(1, len(names) + 1))
        return next((chosen for chosen in leading if len(self.rows_by(chosen)) == len(self.rows)), names)

    def index(self, name: str) -> int:
        return next(index for index, column in enumerate(self.columns) if column.name == name)

    def members(self, dimension: str) -> list:
        return distinct(row[self.index(dimension)] for row in self.rows)

    def combinations(self, dimensions: tuple[str, ...]) -> list[tuple]:
        return list(self.rows_by(dimensions))

    def rows_by(self, dimensions: tuple[str, ...]) -> dict[tuple, list[int]]:
        if dimensions not in self.grouped_rows:
            indexes = [self.index(name) for name in dimensions]
            groups = defaultdict(list)
            for position, row in enumerate(self.rows):
                groups[tuple(row[index] for index in indexes)].append(position)
            self.grouped_rows[dimensions] = dict(groups)
        return self.grouped_rows[dimensions]

    @cached_property
    def grouped_rows(self) -> dict:
        return {}

    def rows_where(self, members: dict) -> list[int]:
        return self.rows_by(tuple(members)).get(tuple(members.values()), []) if members else list(range(len(self.rows)))

    def unit_at(self, position: int, column: Column) -> Unit:
        return self.cell_units.get((position, column.name), column.unit)

    def units(self, column: Column) -> set[Unit]:
        return self.units_by_column[column.name]

    @cached_property
    def units_by_column(self) -> dict[str, set[Unit]]:
        return {column.name: {self.unit_at(position, column) for position, row in enumerate(self.rows) if row[index] is not None} for index, column in enumerate(self.columns)}

    def has_mixed_units(self, column: Column) -> bool:
        return len(self.units(column)) > 1

    def decimals(self, column: Column, unit: Unit) -> int:
        if unit.type not in NUMBER_TYPES:
            return 0
        sharing = [other for other in self.columns if other.holds_numbers] if unit.currency else [column]
        return given_decimals(unit, [value for other in sharing for value in self.numbers_in(other, unit)])

    def numbers_in(self, column: Column, unit: Unit) -> list[Decimal]:
        index = self.index(column.name)
        return [exact_number(row[index]) for position, row in enumerate(self.rows) if row[index] is not None and self.unit_at(position, column) == unit]

    def cell_format(self, position: int, column: Column) -> NumberFormat:
        unit = self.unit_at(position, column)
        return self.format(column, unit, self.decimals_by_unit.get((column.name, unit), 0))

    @cached_property
    def decimals_by_unit(self) -> dict[tuple[str, Unit], int]:
        return {(column.name, unit): self.decimals(column, unit) for column in self.columns if column.holds_numbers for unit in self.units(column)}

    def format(self, column: Column, unit: Unit, decimals: int) -> NumberFormat:
        return labelled_format(unit, decimals, self.language) if self.has_mixed_units(column) else number_format(unit, decimals)

    def header(self, column: Column) -> str:
        if column.type not in NUMBER_TYPES or column.combine == COUNTED or self.has_mixed_units(column):
            return column.name
        return header_with_unit(column.name, column.unit, self.language)


def declared_column(entry: dict, index: int) -> Column:
    column_type = entry.get("type") or "text"
    combine = entry.get("combine")
    role = entry.get("role") or ("measure" if column_type in NUMBER_TYPES or combine else "dimension")
    return Column(entry["name"], column_type, role, declared_unit(column_type, entry.get("unit") or ""), combine, bool(entry.get("ordered")), get_column_letter(index + 1))


def typed_cell(column: Column, value: object, location: str) -> tuple[object, Unit | None]:
    if value is None or isinstance(value, str) and not value.strip():
        return None, None
    if column.type in NUMBER_TYPES:
        return typed_number_cell(value, location)
    return typed_label(value.strip()) if isinstance(value, str) else value, None


def typed_number_cell(value: object, location: str) -> tuple[int | float, Unit | None]:
    written = written_number(value) if isinstance(value, str) else None
    number, unit = written if written is not None else (parse_number(value, location), None)
    return plain_number(number), unit


def typed_label(text: str) -> int | str | datetime.date:
    if ISO_DATE.fullmatch(text):
        return typed_date(text)
    if WHOLE_NUMBER.fullmatch(text) and count_significant_digits(text) <= MAXIMUM_SIGNIFICANT_DIGITS:
        return int(text)
    return text


def delimited_records(csv_path: str) -> list[list[str]]:
    text = read_text_input(csv_path)
    first_line = text.split("\n", 1)[0]
    delimiter = "\t" if csv_path.lower().endswith(".tsv") or "\t" in first_line and "," not in first_line else ","
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))[1:]


def source_table(entry: dict, location: str, language: str) -> SourceTable:
    columns = [declared_column(column, index) for index, column in enumerate(entry["columns"])]
    records = delimited_records(entry["csvPath"]) if entry.get("csvPath") else entry.get("rows") or []
    rows, cell_units = [], {}
    for position, record in enumerate(records):
        row_location = f"{location}.rows[{position}]"
        if len(record) != len(columns):
            raise invalid(f"{row_location}: {len(record)} cells for {len(columns)} columns", row_location)
        cells = [typed_cell(column, value, f"{row_location}[{index}]") for index, (column, value) in enumerate(zip(columns, record))]
        rows.append([value for value, _ in cells])
        cell_units.update({(position, column.name): unit for column, (_, unit) in zip(columns, cells) if unit is not None})
    return with_settled_units(SourceTable(entry["name"], columns, rows, language, cell_units))


def with_settled_units(table: SourceTable) -> SourceTable:
    columns = [with_unit_of_cells(table, column) for column in table.columns]
    declared = {column.name: column.unit for column in columns}
    cell_units = {place: unit for place, unit in table.cell_units.items() if unit != declared[place[1]]}
    return SourceTable(table.name, columns, table.rows, table.language, cell_units)


def with_unit_of_cells(table: SourceTable, column: Column) -> Column:
    units = table.units(column) if column.type in NUMBER_TYPES else set()
    unit = next(iter(units)) if len(units) == 1 else column.unit
    return Column(column.name, unit.type if column.type in NUMBER_TYPES else column.type, column.role, unit, column.combine, column.keeps_order, column.letter)
