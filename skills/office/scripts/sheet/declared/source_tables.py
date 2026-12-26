from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field, replace
import datetime
from decimal import Decimal
from functools import cached_property
import io
import itertools
import re

from openpyxl.utils import get_column_letter

from core.excel_limits import fitting_sheet_name
from core.office_inputs import read_text_input
from core.office_result import OfficeFailure
from schemas.typed_values import NUMBER_TYPES, parse_number
from sheet.declared.moments import FORMATS, Moment, are_times_of_day, in_time_order, moment_format, written_moment, written_time
from sheet.declared.places import ListPlace, Place
from sheet.declared.units import TIME, NumberFormat, Unit, computed_decimals, declared_unit, given_decimals, header_with_unit, labelled_format, minor_unit_digits, number_format, shows_own_decimals, written_number
from sheet.declared.vocabulary import ADDS_UP, COUNTED, RATIO
from sheet.workbook.cell_values import ISO_DATE, MAXIMUM_SIGNIFICANT_DIGITS, count_significant_digits, typed_date
from sheet.workbook_declaration import DECLARATION_INVALID


ROWS_BEFORE_NOTES = 2
FEWEST_TURNS = 3
FEWEST_ROWS_LEFT_TO_FILL = 8
WHOLE_NUMBER = re.compile(r"-?(0|[1-9][0-9]*)")


def invalid(message: str, location: str, suggestion: str | None = None) -> OfficeFailure:
    return OfficeFailure(DECLARATION_INVALID.issue(message, location, suggestion))


def quoted(sheet_name: str) -> str:
    return "'" + sheet_name.replace("'", "''") + "'"


def distinct(values) -> list:
    return list(dict.fromkeys(values))


def matched_key(members: tuple) -> tuple:
    return tuple(member.casefold() if isinstance(member, str) else member for member in members)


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
    formula: str | None = None
    case: str = ""
    base: str = ""
    at: int | None = None
    behavior: str = ADDS_UP
    expression: object = None
    decimals_read: int = 0
    codes: tuple[str, ...] = ()

    @property
    def is_computed(self) -> bool:
        return self.formula is not None

    @property
    def ratio(self) -> object | None:
        return self.expression if self.behavior == RATIO else None

    @property
    def holds_numbers(self) -> bool:
        return self.role == "measure" and self.type in NUMBER_TYPES

    @property
    def adds_up(self) -> bool:
        return self.combine is not None or self.behavior == ADDS_UP and self.unit.type != "percent"


@dataclass
class SourceTable:
    name: str
    columns: list[Column]
    rows: list[list]
    language: str
    place: Place
    cell_units: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    location: str = ""
    columns_field: str = "columns"
    heading_column: str | None = None
    document: str | None = None
    is_attached: bool = False
    blank_rows: int = 0
    formulas: dict[tuple[int, str], str] = field(default_factory=dict)
    partial: set[tuple[int, str]] = field(default_factory=set)
    left_empty: set[tuple[int, str]] = field(default_factory=set)
    working: frozenset[str] = frozenset()
    spread: object = None
    under: str | None = None

    @property
    def stands_alone(self) -> bool:
        return self.document is None and self.under is None

    @property
    def shown_columns(self) -> list[Column]:
        return self.columns[:len(self.columns) - len(self.working)]

    def set_working_columns_last(self, names: frozenset[str]) -> None:
        order = sorted(range(len(self.columns)), key=lambda index: self.columns[index].name in names)
        located = [column if column.at is not None else replace(column, at=index) for index, column in enumerate(self.columns)]
        self.columns, self.rows, self.working = [located[index] for index in order], [[row[index] for index in order] for row in self.rows], names
        self.place = replace(self.place, letters=letters_of(self.columns))

    @property
    def sheet(self) -> str:
        return self.place.sheet

    @property
    def row_count(self) -> int:
        return len(self.rows) + self.blank_rows

    @property
    def last_row(self) -> int:
        return self.first_row + max(self.row_count - 1, 0)

    @property
    def first_row(self) -> int:
        return self.place.first_row

    @property
    def header_row(self) -> int:
        return self.first_row - 1

    @property
    def last_record_row(self) -> int:
        return self.header_row + len(self.rows)

    @property
    def has_one_row(self) -> bool:
        return self.row_count == 1 and bool(self.rows)

    @property
    def holds_single_figures(self) -> bool:
        typed = self.typed_columns
        return self.has_one_row and len({column.type == "text" for column in typed}) < 2

    def columns_hold_numbers(self, names: tuple[str, ...]) -> bool:
        return any(self.named(name).holds_numbers for name in names)

    def location_of(self, name: str) -> str:
        declared_at = self.named(name).at
        return f"{self.location}.{self.columns_field}[{self.index(name) if declared_at is None else declared_at}]"

    @property
    def typed_columns(self) -> list[Column]:
        return [column for column in self.columns if not column.is_computed]

    def cell(self, name: str, position: int) -> str:
        letter, row = self.place.address(name, position)
        return f"{letter}{row}"

    def fixed_cell(self, name: str, position: int) -> str:
        letter, row = self.place.address(name, position)
        return f"{quoted(self.sheet)}!${letter}${row}"

    def content(self, position: int, column: Column) -> object:
        return self.formulas.get((position, column.name)) if column.is_computed else self.value(position, column.name)

    def value(self, position: int, name: str) -> object:
        return self.rows[position][self.index(name)] if position < len(self.rows) else None

    def is_list_of(self, name: str) -> bool:
        return [column.name for column in self.typed_columns] == [name] and len(self.rows_by((name,))) == len(self.rows) > 0

    def moment_format(self, column: Column) -> NumberFormat | None:
        return FORMATS.get(column.type) or next((found for row in self.rows if (found := moment_format(row[self.index(column.name)])) is not None), None)

    def typed_cells(self, position: int) -> list[str]:
        return [self.cell(column.name, position) for column in self.typed_columns if column.name != self.heading_column]

    @property
    def computed_values(self) -> dict[tuple[int, int], object]:
        computed = [(index, column) for index, column in enumerate(self.columns, start=1) if column.is_computed]
        return {(self.first_row + position, index): row[index - 1] for index, _ in computed for position, row in enumerate(self.rows)}

    @cached_property
    def one_sided(self) -> frozenset[str]:
        across = self.spread.columns if self.spread is not None else ()
        numbers = [column for column in self.typed_columns if column.holds_numbers and column.name not in across]
        return frozenset(column.name for pair in itertools.combinations(numbers, 2) if pair[0].unit == pair[1].unit and self.take_turns(*pair) for column in pair)

    def take_turns(self, first: Column, second: Column) -> bool:
        given = [(row[self.index(first.name)] is not None, row[self.index(second.name)] is not None) for row in self.rows]
        on_one_side = given.count((True, False)) + given.count((False, True))
        return (True, True) not in given and (True, False) in given and (False, True) in given and on_one_side >= max(FEWEST_TURNS, given.count((False, False)) + 1)

    def is_awaited(self, position: int, name: str) -> bool:
        return self.value(position, name) is None and name not in self.one_sided

    def is_partial_at(self, name: str, positions: list[int]) -> bool:
        given = [not self.is_awaited(position, name) for position in positions]
        return any(given) and not all(given) or any((position, name) in self.partial for position in positions)

    @property
    def last_printed_row(self) -> int:
        return max(self.last_row, *self.note_rows) if self.notes else self.last_row

    @property
    def note_rows(self) -> range:
        first = self.last_row + ROWS_BEFORE_NOTES
        return range(first, first + len(self.notes))

    @property
    def dimensions(self) -> list[Column]:
        return [column for column in self.columns if column.role == "dimension"]

    def named(self, name: str) -> Column | None:
        return next((column for column in self.columns if column.name == name), None)

    def range(self, name: str) -> str:
        if name == self.heading_column and self.place.has_subtotals:
            raise invalid(f"{self.location}: {name!r} heads the groups of {self.name}, so it has no cell beside each line to be read by", self.location, "read the lines by another column, or leave groupBy out")
        (first_letter, first), (last_letter, last) = (self.place.address(name, position) for position in (0, max(self.row_count - 1, 0)))
        return f"{quoted(self.sheet)}!${first_letter}${first}:${last_letter}${last}"

    @property
    def cells_without_a_value(self) -> list[dict]:
        asked = [] if self.is_attached else [column.name for column in self.typed_columns if not self.is_seldom_given(column)]
        return [blank for name in asked for blank in self.blanks_of(name, [position for position in range(len(self.rows)) if self.is_awaited(position, name) and (position, name) not in self.left_empty])]

    def blanks_of(self, name: str, positions: list[int]) -> list[dict]:
        if len(positions) == len(self.rows) >= FEWEST_ROWS_LEFT_TO_FILL:
            return [{"field": f"{self.sheet}!{self.cell(name, 0)}:{self.cell(name, len(self.rows) - 1)}", "label": f"{name} ({self.name})"}]
        return [{"field": f"{self.sheet}!{self.cell(name, position)}", "label": f"{self.record_label(self.rows[position])} {name}".strip()} for position in positions]

    def is_seldom_given(self, column: Column) -> bool:
        index = self.index(column.name)
        return column.type == "text" and sum(row[index] is None for row in self.rows) * 2 > len(self.rows) > 1

    def blanks_in(self, column_names: set[str]) -> set[tuple[int, str]]:
        return {(position, column.name) for column in self.columns if column.name in column_names and not column.is_computed for position in range(len(self.rows)) if self.is_awaited(position, column.name)}

    def record_label(self, row: list) -> str:
        members = [row[self.index(name)] for name in self.identifying_dimensions]
        return " ".join(str(member) for member in members if member is not None)

    @cached_property
    def identifying_dimensions(self) -> tuple[str, ...]:
        typed = [column for column in self.dimensions if not column.is_computed] or self.columns[:1]
        names = tuple(dimension.name for dimension in sorted(typed, key=lambda column: column.name == self.heading_column))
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

    def matched_rows(self, dimensions: tuple[str, ...], members: tuple) -> list[int]:
        if dimensions not in self.rows_by_matched_key:
            groups = defaultdict(list)
            for known, positions in self.rows_by(dimensions).items():
                groups[matched_key(known)] += positions
            self.rows_by_matched_key[dimensions] = dict(groups)
        return self.rows_by_matched_key[dimensions].get(matched_key(members), [])

    @cached_property
    def rows_by_matched_key(self) -> dict:
        return {}

    def members_at(self, position: int, names: tuple[str, ...]) -> tuple:
        return tuple(self.rows[position][self.index(name)] for name in names)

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
        given = given_decimals(unit, [value for other in sharing if not other.is_computed for value in self.numbers_in(other, unit)])
        given = max(given, column.decimals_read, minor_unit_digits(unit.currency) if self.blank_rows and unit.currency else 0)
        return max((computed_decimals(unit, self.numbers_in(other, unit), given) for other in sharing if other.is_computed), default=given)

    def numbers_in(self, column: Column, unit: Unit) -> list[Decimal]:
        index = self.index(column.name)
        return [exact_number(row[index]) for position, row in enumerate(self.rows) if row[index] is not None and self.unit_at(position, column) == unit]

    def cell_format(self, position: int, column: Column) -> NumberFormat:
        unit = self.unit_at(position, column)
        shown_as = self.format(column, unit, self.decimals_by_unit.get((column.name, unit), 0))
        return replace(shown_as, keeps_own_decimals=True) if (column.name, unit) in self.uneven_counts else shown_as

    @cached_property
    def uneven_counts(self) -> set[tuple[str, Unit]]:
        to_come = {(column.name, column.unit) for column in self.columns if self.blank_rows and column.type == "quantity" and (not column.is_computed or column.behavior == ADDS_UP and self.decimals(column, column.unit) == 0 and "/" not in column.formula)}
        return to_come | {(column.name, unit) for column in self.typed_columns if column.holds_numbers for unit in self.units(column) if shows_own_decimals(unit, self.numbers_in(column, unit))}

    @cached_property
    def decimals_by_unit(self) -> dict[tuple[str, Unit], int]:
        return {(column.name, unit): self.decimals(column, unit) for column in self.columns if column.holds_numbers for unit in {*self.units(column), column.unit}}

    def format(self, column: Column, unit: Unit, decimals: int) -> NumberFormat:
        return labelled_format(unit, decimals, self.language) if self.has_mixed_units(column) else number_format(unit, decimals)

    def header(self, column: Column) -> str:
        name = f"{column.base} · {column.case}" if column.case else column.name
        if column.type not in NUMBER_TYPES or column.combine == COUNTED or self.has_mixed_units(column):
            return name
        return header_with_unit(name, column.unit, self.language)


def letters_of(columns: list[Column]) -> dict[str, str]:
    return {column.name: get_column_letter(index) for index, column in enumerate(columns, start=1)}


def table_shown_by(view: dict, columns: dict[str, set[str]]) -> str | None:
    if view.get("table"):
        return view["table"]
    dimensions = {*(view.get("rows") or []), *([view["columns"]] if view.get("columns") else [])}
    measures = {*([view["measure"]] if view.get("measure") else []), *(view.get("measures") or [])}
    having_rows = [name for name, named in columns.items() if dimensions <= named]
    return next((name for holds in (measures.issubset, measures.intersection) for name in having_rows if holds(columns[name])), next(iter(columns), None))


def declared_column(entry: dict) -> Column:
    column_type = entry.get("type") or (None if entry.get("formula") else "text")
    combine = entry.get("combine")
    role = entry.get("role") or (None if column_type is None else "measure" if column_type in NUMBER_TYPES or combine else "dimension")
    return Column(entry["name"], column_type, role, declared_unit(column_type, entry.get("unit") or ""), combine, bool(entry.get("ordered")), entry.get("formula"), entry.get("case", ""), entry.get("base", ""), entry.get("at"), codes=tuple(entry.get("codes") or ()))


def typed_cell(column: Column, value: object, location: str) -> tuple[object, Unit | None]:
    if value is None or isinstance(value, str) and not value.strip():
        return None, None
    if column.type in NUMBER_TYPES:
        return typed_number_cell(value, location)
    if not isinstance(value, str):
        return value, None
    return column.type == TIME.type and written_time(value.strip()) or typed_label(value.strip()), None


def typed_number_cell(value: object, location: str) -> tuple[int | float, Unit | None]:
    written = written_number(value) if isinstance(value, str) else None
    number, unit = written if written is not None else (parse_number(value, location), None)
    return plain_number(number), unit


def typed_word(text: str) -> int | str | Moment:
    return written_moment(text) or typed_label(text)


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


def with_times_typed(entry: dict) -> list[dict]:
    typed = [index for index, column in enumerate(entry["columns"]) if not column.get("formula")]
    records = [record for record in entry.get("rows") or [] if len(record) == len(typed)]
    times = {index for place, index in enumerate(typed) if not entry["columns"][index].get("type") and are_times_of_day([record[place] for record in records])}
    return [column | {"type": TIME.type} if index in times else column for index, column in enumerate(entry["columns"])]


def source_table(entry: dict, location: str, language: str, **placing) -> SourceTable:
    columns = [declared_column(column) for column in with_times_typed(entry)]
    typed = [column for column in columns if not column.is_computed]
    rows, cell_units, left_empty = [], {}, set()
    for position, record in enumerate(records_of(entry, typed, location)):
        cells = {column.name: typed_cell(column, value, f"{location}.rows[{position}][{index}]") for index, (column, value) in enumerate(zip(typed, record))}
        rows.append([cells[column.name][0] if column.name in cells else None for column in columns])
        cell_units.update({(position, name): unit for name, (_, unit) in cells.items() if unit is not None})
        left_empty |= {(position, column.name) for column, value in zip(typed, record) if value == "" and column.type == "text" and not entry.get("csvPath")}
    return with_settled_units(SourceTable(entry["name"], columns, rows, language, ListPlace(fitting_sheet_name(entry["name"]), letters_of(columns)), cell_units, location=location, is_attached=bool(entry.get("csvPath")), blank_rows=entry.get("blankRows") or 0, left_empty=left_empty, **placing))


def records_of(entry: dict, typed: list[Column], location: str) -> list[list]:
    needs_none = not typed and not entry.get("blankRows")
    records = delimited_records(entry["csvPath"]) if entry.get("csvPath") else entry.get("rows") or ([[]] if needs_none else [])
    if not records and not entry.get("blankRows"):
        raise invalid(f"{location}.rows: {entry['name']} holds no record", f"{location}.rows", "write its rows, read them from an attached file with csvPath, or leave blankRows for a person to fill in")
    for position, record in enumerate(records):
        if len(record) != len(typed):
            row_location = f"{location}.rows[{position}]"
            raise invalid(f"{row_location}: {len(record)} cells for {len(typed)} typed columns ({', '.join(column.name for column in typed)}); a column with a formula takes no cell", row_location)
    return records if entry.get("csvPath") else in_time_order(records, [column.type for column in typed])


def with_settled_units(table: SourceTable) -> SourceTable:
    columns = [with_unit_of_cells(table, column) for column in table.columns]
    declared = {column.name: column.unit for column in columns}
    cell_units = {place: unit for place, unit in table.cell_units.items() if unit != declared[place[1]]}
    return replace(table, columns=columns, cell_units=cell_units)


def with_unit_of_cells(table: SourceTable, column: Column) -> Column:
    units = table.units(column) if column.type in NUMBER_TYPES else set()
    unit = next(iter(units)) if len(units) == 1 else column.unit
    return replace(column, type=unit.type if column.type in NUMBER_TYPES else column.type, unit=unit)
