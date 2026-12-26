from __future__ import annotations

from itertools import zip_longest

from openpyxl.utils import get_column_letter

from sheet.declared.measures import Attribute, Measure
from sheet.declared.moments import moment_format
from sheet.declared.placed import cell_name, marked_partial
from sheet.declared.places import FiguresPlace, ListPlace
from sheet.declared.sentences import Figures, SpokenView
from sheet.declared.source_tables import Column, SourceTable
from sheet.declared.views import ViewContext
from sheet.declared.vocabulary import COUNTED


MOST_COLUMNS_READ_AT_ONCE = 10


class RecordView(ViewContext):
    def declared_measures(self) -> list[Measure]:
        shown = [measure.name for measure in super().declared_measures()]
        down = [column.name for column in self.rows]
        earlier = None
        for name in self.column_names:
            if name not in (*shown, *down):
                shown.insert(shown.index(earlier) + 1 if earlier in shown else 0, name)
            earlier = name
        return [self.measure(name, self.location) for name in shown if name not in down]

    def ordered_below(self, outer: tuple, combinations: list[tuple]) -> list[tuple]:
        return combinations

    def table_place(self) -> ListPlace:
        columns = [*self.rows, *(measure.column for measure in self.measures)]
        letters = {column.name: get_column_letter(self.placed.first_column + offset) for offset, column in enumerate(columns)}
        return ListPlace(self.spot.sheet, letters, self.placed.body_rows[0])

    def write_measure(self, measure: Measure, places: list[tuple[int, int]]) -> None:
        totals = [place for place in places if self.shown[place].is_total]
        if self.is_totalled(measure):
            super().write_measure(measure, totals)
        else:
            self.placed.cells |= dict.fromkeys(totals)
        for position, row in enumerate(self.placed.body_rows):
            place = (row, next(column for other, column in places if other == row))
            self.write_record_cell(place, position, measure)

    def write_attribute(self, attribute: Attribute, places: list[tuple[int, int]]) -> None:
        super().write_attribute(attribute, [place for place in places if self.shown[place].is_total])
        for position, row in enumerate(self.placed.body_rows):
            self.write_record_cell((row, places[0][1]), position, attribute)

    def is_totalled(self, measure: Measure) -> bool:
        return measure.column.type == "amount" or measure.name == self.entry.get("measure") or measure.name in (self.entry.get("measures") or [])

    def place_of(self, name: str, place: tuple[int, int]) -> tuple[int, int] | None:
        found = super().place_of(name, place)
        is_left_out = self.shown[place].is_total and not self.is_totalled(self.measure(name, self.location))
        return None if is_left_out else found

    def write_record_cell(self, place: tuple[int, int], position: int, measure: Measure) -> None:
        write_table_cell(self, place, position, measure)


class FiguresView(ViewContext):
    def declared_measures(self) -> list[Measure]:
        is_read = [column.is_computed or column.type != "text" or (self.table.name, column.name) in self.computed_from for column in self.table.columns]
        return [self.measure(column.name, self.location) for column, is_shown in zip(self.table.columns, is_read) if is_shown or not any(is_read)]

    def attribute(self, column: Column, location: str) -> Attribute:
        return Attribute(self.table, column, self.names.assumptions)

    def table_place(self) -> FiguresPlace:
        return FiguresPlace(self.spot.sheet, get_column_letter(self.placed.base_indexes.start), {measure.name: row for measure, row in zip(self.measures, self.placed.body_rows)})

    def write_labels(self) -> None:
        for row, measure in zip(self.placed.body_rows, self.measures):
            for label, text in zip_longest(self.placed.label_columns, [self.measure_label(measure)]):
                self.placed.put(row, label, text)

    def write_measure(self, measure: Measure, places: list[tuple[int, int]]) -> None:
        for place in places:
            write_table_cell(self, place, 0, measure)

    write_attribute = write_measure

    def spoken(self) -> SpokenView:
        placed, column = self.placed, self.placed.base_indexes.start
        figures = {}
        for measure, row in zip(self.measures, placed.body_rows):
            value, cell = placed.shown_values.get((row, column)), cell_name(row, column)
            figures[measure.name] = Figures([cell], [value], measure.unit, placed.formats.get((row, column)), (cell, value))
        return SpokenView([], [], figures)


def summary_of(table: SourceTable) -> dict | None:
    dimensions = [column.name for column in table.columns if column.role == "dimension"]
    declared = {"title": table.name, "table": table.name, "rows": dimensions, "measures": [column.name for column in table.columns if column.name not in dimensions]}
    return declared if shows_each_record(table, declared) else None


def write_table_cell(view: ViewContext, place: tuple[int, int], position: int, measure: Measure) -> None:
    placed, table, (row, column) = view.placed, view.table, place
    content, value = table.content(position, measure.column), table.rows[position][table.index(measure.name)]
    if isinstance(measure, Attribute):
        placed.text_cells.add(place)
        placed.text_columns |= {column} if placed.has_header else set()
        placed.put(row, column, content, moment_format(value))
        if value is not None:
            placed.texts[place] = value
        return
    if not measure.column.is_computed and (measure.name in view.inputs or table.is_awaited(position, measure.name)):
        placed.input_cells.add(place)
    shown_as = table.cell_format(position, measure.column)
    is_partial = (position, measure.name) in table.partial
    placed.put(row, column, content, marked_partial(shown_as) if is_partial else shown_as, measure.combined_over([position]))
    if is_partial:
        placed.partial.add(place)


def shows_each_record(table: SourceTable, entry: dict) -> bool:
    rows = tuple(entry.get("rows") or ())
    if table.spread is not None:
        return not entry.get("columns") and set(rows) <= {column.name for column in table.typed_columns} and bool(rows) and len(table.rows_by(rows)) == len(table.rows)
    if not rows or table.blank_rows or entry.get("columns") or any(table.named(name) is None for name in rows) or not table.rows or len(table.rows_by(rows)) < len(table.rows):
        return False
    shown = {*rows, *([entry["measure"]] if entry.get("measure") else []), *(entry.get("measures") or [])}
    if any(table.named(name) is not None and table.named(name).combine == COUNTED for name in shown):
        return False
    return len(table.columns) <= MOST_COLUMNS_READ_AT_ONCE or all(column.name in shown for column in table.typed_columns)
