from __future__ import annotations

from sheet.declared.measures import Attribute
from sheet.declared.member_order import is_sequence
from sheet.declared.placed import cell_name
from sheet.declared.plots import BAR_KINDS, Plot, Point, Series
from sheet.declared.source_tables import Column, distinct
from sheet.declared.vocabulary import COUNTED, SUMMED


def plot_of(view, kind: str) -> Plot:
    if view.is_stepped:
        return plot_of_steps(view)
    if not view.is_crossed and len(view.rows) == 2 and len(view.measures) == 1 and kind in BAR_KINDS and not all(is_periodic(view, column) for column in view.rows):
        return plot_by_inner_member(view)
    placed = view.placed
    labels = [category_label(view, row) for row in placed.body_rows]
    if kind == "pie" and view.is_crossed:
        series = [Series(view.entry["title"], f'"{view.measures[0].name}"', [row_total_point(view, row) for row in placed.body_rows])]
    else:
        series = [column_series(view, column) for column in placed.base_indexes if not isinstance(view.measure_at(placed.header_row, column), Attribute)]
    return Plot(labels, series, is_periodic(view, view.rows[-1]), view.is_crossed and is_periodic(view, view.across), adds_up(view))


def plot_of_steps(view) -> Plot:
    placed = view.placed
    labels = [label_text(view, cell_name(placed.header_row, column), view.across) for column in placed.base_indexes]
    rows = [(row, measure) for row, measure in zip(placed.body_rows, view.measures) if not isinstance(measure, Attribute)]
    series = [Series(measure.name, cell_name(row, placed.first_column), [placed.point(row, column) for column in placed.base_indexes], measure.unit) for row, measure in rows]
    return Plot(labels, series, is_periodic(view, view.across), False, adds_up(view))


def adds_up(view) -> bool:
    return view.leading_measure is not None and view.leading_measure.combine in (SUMMED, COUNTED)


def is_periodic(view, column: Column) -> bool:
    return is_sequence([member for member in view.table.members(column.name) if member is not None])


def column_series(view, column: int) -> Series:
    placed = view.placed
    measure = view.measure_at(placed.header_row, column)
    header = f'"{measure.name}"' if measure.column.case else cell_name(placed.header_row, column)
    return Series(placed.cells[(placed.header_row, column)] if view.is_crossed else measure.name, header, [placed.point(row, column) for row in placed.body_rows], measure.unit)


def row_total_point(view, row: int) -> Point:
    placed = view.placed
    if placed.total_column:
        return placed.point(row, placed.total_column)
    columns = placed.base_indexes
    value = view.measures[0].value({dimension: member for dimension, member in view.shown[(row, columns.start)].members.items() if dimension != view.across.name})
    is_partial = any((row, column) in placed.partial for column in columns)
    return Point(f"SUM({cell_name(row, columns.start)}:{cell_name(row, columns.stop - 1)})", value, placed.formats.get((row, columns.start)), is_partial)


def category_label(view, row: int) -> str:
    return '&" "&'.join(label_text(view, cell_name(row, index), column) for index, column in zip(view.placed.label_columns, view.rows))


def label_text(view, cell: str, column: Column) -> str:
    return f'TEXT({cell},"yyyy-mm-dd")' if any(hasattr(member, "isoformat") for member in view.table.members(column.name)) else cell


def plot_by_inner_member(view) -> Plot:
    placed, column = view.placed, view.placed.base_indexes.start
    row_of = dict(zip(view.combinations, placed.body_rows))
    outer = distinct(combination[0] for combination in view.combinations)
    inner = view.ordered_members(view.rows[1], view.source_order)
    labels = [label_text(view, cell_name(next(row for combination, row in row_of.items() if combination[0] == member), placed.label_columns[0]), view.rows[0]) for member in outer]
    series = [Series(view.member_text(member), cell_name(next(row for combination, row in row_of.items() if combination[1] == member), placed.label_columns[1]), [placed.point(row_of[(first, member)], column) if (first, member) in row_of else Point() for first in outer], view.measures[0].unit) for member in inner]
    return Plot(labels, series, is_periodic(view, view.rows[0]), is_periodic(view, view.rows[1]), adds_up(view))
