from __future__ import annotations

from datetime import date
from itertools import chain

from openpyxl.utils import get_column_letter

from sheet.declared.grids import DAY, Calendar, Grid, calendar_over, put_calendar
from sheet.declared.measures import Measure
from sheet.declared.moments import moment_format
from sheet.declared.placed import Placed, cell_name
from sheet.declared.places import HeadsPlace
from sheet.declared.record_views import RecordView
from sheet.declared.row_cells import codes_counted, counts_what_is_written
from sheet.declared.sentences import Figures, SpokenView
from sheet.declared.source_tables import exact_number, invalid


EMPTY_CELL = {"ko": "빈칸", "en": "empty"}


class CalendarView(RecordView):
    calendar: Calendar | None = None
    key = ""

    def placement(self, has_group_row: bool) -> Placed:
        rows_above = self.calendar.rows_above if self.calendar is not None else 0
        placed = super().placement(rows_above + int(bool(self.key)))
        if self.key:
            placed.note_rows.append(placed.header_row - rows_above - 1)
            placed.put(placed.note_rows[-1], placed.first_column, self.key)
        placed.grid = Grid(self.grid_columns(placed))
        return placed

    def grid_columns(self, placed: Placed) -> range:
        raise NotImplementedError

    def write_labels(self) -> None:
        super().write_labels()
        if self.calendar is not None:
            put_calendar(self.placed, self.calendar)


class PlanView(CalendarView):
    def placement(self, has_group_row: bool) -> Placed:
        self.start, self.end = self.bar_columns()
        days = [value for name in (self.start, self.end) for row in self.table.rows if isinstance(value := row[self.table.index(name)], date)]
        if not days:
            raise invalid(f"{self.location}.bars: no row has a date in {self.start} or {self.end}", f"{self.location}.bars", "type the dates, or work them out in a column of type date")
        self.calendar = calendar_over(min(days), max(days), "")
        placed = super().placement(has_group_row)
        starts = placed.base_indexes[[measure.name for measure in self.measures].index(self.start)]
        self.calendar = calendar_over(min(days), max(days), f"{cell_name(placed.body_rows[0], starts)}:{cell_name(placed.body_rows[-1], starts)}")
        return placed

    def bar_columns(self) -> tuple[str, str]:
        location, named = f"{self.location}.bars", self.entry["bars"]
        shown = [measure.name for measure in self.measures]
        missing = next((name for name in named if name not in shown), None)
        if len(named) != 2 or missing is not None:
            raise invalid(f"{location}: {missing or named!r} is not a pair of date columns this view shows; it shows {', '.join(shown)}", location, 'name the column each bar starts at and the one it ends at, such as ["Start", "End"]')
        return named[0], named[1]

    def grid_columns(self, placed: Placed) -> range:
        return range(placed.base_indexes.stop, placed.base_indexes.stop + len(self.calendar.days))

    def finish(self) -> None:
        super().finish()
        placed, row = self.placed, self.placed.body_rows[0]
        start, end = (f"${get_column_letter(self.place_of(name, (row, placed.base_indexes.start))[1])}{row}" for name in (self.start, self.end))
        head = f"{get_column_letter(placed.grid.columns.start)}${placed.header_row}"
        placed.grid.bar = f"=AND(ISNUMBER({start}),ISNUMBER({end}),{head}<={end},{self.calendar.end_of_a_head.format(head=head)}>={start})"


class GridView(CalendarView):
    def __init__(self, compiler, entry: dict, location: str, spot, has_group_row: bool):
        owner = compiler.table_for(entry, location).name
        self.beneath = next((table for table in compiler.tables if table.under == owner), None)
        self.counts = compiler.calculation.counts_over_cells({owner, *([self.beneath.name] if self.beneath else [])})
        super().__init__(compiler, entry, location, spot, has_group_row)

    @property
    def spread(self):
        return self.table.spread

    @property
    def key(self) -> str:
        return " · ".join(f"{code or EMPTY_CELL[self.language]}: {meaning}" for code, meaning in self.spread.codes.items() if meaning)

    @property
    def lines(self) -> list:
        return self.beneath.columns[1:] if self.beneath is not None else []

    @property
    def column_names(self) -> tuple[str, ...]:
        return *super().column_names, *(line.name for line in self.lines)

    def declared_measures(self) -> list[Measure]:
        down = {column.name for column in self.rows}
        return [self.measure(column.name, self.location) for column in self.table.columns if column.name not in down]

    def placement(self, has_group_row: bool) -> Placed:
        if self.spread.is_calendar:
            self.calendar = Calendar(self.spread.heads, DAY, self.spread.heads[0])
        placed = super().placement(has_group_row)
        first = placed.rows_with_total[-1] + 1
        placed.grid.lines = {line.name: first + index for index, line in enumerate(self.lines)}
        placed.grid.quiet_lines = {row for name, row in placed.grid.lines.items() if name not in self.counts}
        placed.grid.codes, placed.grid.quiet_codes = self.codes()
        placed.grid.tints_what_is_written = not placed.grid.codes and any(map(counts_what_is_written, self.counts.values()))
        return placed

    def grid_columns(self, placed: Placed) -> range:
        first = placed.base_indexes[[measure.name for measure in self.measures].index(self.spread.columns[0])]
        return range(first, first + len(self.spread.columns))

    def codes(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        counted = dict.fromkeys(chain.from_iterable(map(codes_counted, self.counts.values())))
        listed = [code for code in dict.fromkeys((*self.spread.codes, *counted)) if code]
        return (tuple(code for code in listed if code in counted), tuple(code for code in listed if code not in counted)) if counted else (tuple(listed), ())

    def is_totalled(self, measure: Measure) -> bool:
        return measure.name in self.spread.columns or super().is_totalled(measure)

    def write_record_cell(self, place: tuple[int, int], position: int, measure: Measure) -> None:
        super().write_record_cell(place, position, measure)
        if measure.name in self.spread.columns:
            self.placed.input_cells.discard(place)
            self.placed.text_columns.discard(place[1])

    def write_labels(self) -> None:
        super().write_labels()
        if self.calendar is None:
            for column, head in zip(self.placed.grid.columns, self.spread.heads):
                self.placed.put(self.placed.header_row, column, head, moment_format(head))
        for line in self.lines:
            self.write_line(line)

    def write_line(self, line) -> None:
        placed, row = self.placed, self.placed.grid.lines[line.name]
        placed.put(row, placed.first_column, line.name)
        for position, column in enumerate(placed.grid.columns):
            content, value = self.beneath.content(position, line), self.beneath.value(position, line.name)
            if line.holds_numbers:
                placed.put(row, column, content, self.beneath.cell_format(position, line), None if value is None else exact_number(value))
                continue
            placed.put(row, column, content, moment_format(value))
            if value is not None:
                placed.texts[(row, column)] = value

    def heads_place(self) -> HeadsPlace:
        placed = self.placed
        return HeadsPlace(placed.sheet, tuple(map(get_column_letter, placed.grid.columns)), {self.spread.head: placed.header_row, **placed.grid.lines})

    def place_of(self, name: str, place: tuple[int, int]) -> tuple[int, int] | None:
        return (self.placed.grid.lines[name], place[1]) if name in self.placed.grid.lines else super().place_of(name, place)

    def places_beneath(self, name: str) -> list[tuple[int, int]]:
        return [(self.placed.grid.lines[name], column) for column in self.placed.grid.columns] if name in self.placed.grid.lines else []

    def place_label(self, row: int, column: int) -> str:
        named = next((name for name, line in self.placed.grid.lines.items() if line == row), None)
        return super().place_label(row, column) if named is None else f"{named} {self.spread.heads[self.placed.grid.columns.index(column)]}"

    def finish(self) -> None:
        super().finish()
        self.placed.beneath_place = self.heads_place() if self.beneath is not None else None

    def spoken_beneath(self) -> SpokenView | None:
        if self.beneath is None:
            return None
        placed = self.placed
        heads = [cell_name(placed.header_row, column) for column in placed.grid.columns]
        figures = {line.name: self.line_figures(line, placed.grid.lines[line.name]) for line in self.lines if line.holds_numbers}
        return SpokenView([heads], [str(head) for head in self.spread.heads], figures, {0: shown_as} if (shown_as := moment_format(self.spread.heads[0])) else {})

    def line_figures(self, line, row: int) -> Figures:
        placed = self.placed
        places = [(row, column) for column in placed.grid.columns]
        values = [placed.values.get(place) for place in places]
        cells = [cell_name(*place) for place in places]
        return Figures(cells, values, line.unit, placed.formats.get(places[0]), (f"SUM({cells[0]}:{cells[-1]})", sum(value for value in values if value is not None)))
