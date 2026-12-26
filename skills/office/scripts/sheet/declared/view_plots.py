from __future__ import annotations

from schemas.expression import Path
from sheet.declared.hierarchy import carried_lines
from sheet.declared.measures import Attribute
from sheet.declared.member_order import is_calendar, is_sequence
from sheet.declared.placed import cell_name
from sheet.declared.plots import BAR_KINDS, Plot, Point, Series
from sheet.declared.source_tables import Column, distinct
from sheet.declared.vocabulary import COUNTED, SUMMED


def plot_of(view, kind: str) -> Plot:
    if view.is_stepped:
        return plot_of_steps(view)
    if not view.is_crossed and len(view.rows) == 2 and len(view.measures) == 1 and kind in BAR_KINDS and not all(is_periodic(view, column) for column in view.rows):
        return plot_by_inner_member(view)
    if kind == "line" and not view.is_crossed and len(view.rows) == 2 and is_periodic(view, view.rows[1]) and not is_calendar(given_members(view, view.rows[0])):
        return plot_by_outer_member(view)
    placed = view.placed
    labels = [category_label(view, row) for row in placed.body_rows]
    if kind == "pie" and view.is_crossed:
        series = [Series(view.entry["title"], f'"{view.measures[0].name}"', [row_total_point(view, row) for row in placed.body_rows])]
    else:
        series = [column_series(view, column) for column in placed.base_indexes if not isinstance(view.measure_at(placed.header_row, column), Attribute)]
    periods_run_across = view.is_crossed and is_periodic(view, view.across)
    periods_run_down = is_periodic(view, view.rows[-1]) and not (periods_run_across and is_calendar(given_members(view, view.across)) and not is_calendar(given_members(view, view.rows[-1])))
    return Plot(labels, series, periods_run_down, periods_run_across, adds_up(view), groups=groups_down(view))


def groups_down(view) -> tuple[tuple[str, str], ...]:
    if len(view.rows) != 2 or len({outer for outer, _ in view.combinations}) == len(view.combinations):
        return ()
    outer, inner = view.placed.label_columns
    starts = [index == 0 or view.combinations[index - 1][0] != member for index, (member, _) in enumerate(view.combinations)]
    return tuple((label_text(view, cell_name(row, outer), view.rows[0]) if is_start else "", label_text(view, cell_name(row, inner), view.rows[1])) for row, is_start in zip(view.placed.body_rows, starts))


def plot_of_steps(view) -> Plot:
    placed = view.placed
    labels = [label_text(view, cell_name(placed.header_row, column), view.across) for column in placed.base_indexes]
    rows = [(row, measure) for row, measure in zip(placed.body_rows, view.measures) if not isinstance(measure, Attribute)]
    series = [Series(measure.name, cell_name(row, placed.first_column), [placed.point(row, column) for column in placed.base_indexes], measure.unit, carries=measures_carried(view, measure)) for row, measure in rows]
    return Plot(labels, series, is_periodic(view, view.across), False, adds_up(view))


def adds_up(view) -> bool:
    return view.leading_measure is not None and view.leading_measure.combine in (SUMMED, COUNTED)


def is_periodic(view, column: Column) -> bool:
    return is_sequence(given_members(view, column))


def given_members(view, column: Column) -> list:
    return [member for member in view.table.members(column.name) if member is not None]


def column_series(view, column: int) -> Series:
    placed = view.placed
    measure = view.measure_at(placed.header_row, column)
    header = f'"{measure.name}"' if measure.column.case else cell_name(placed.header_row, column)
    points = [placed.point(row, column) for row in placed.body_rows]
    if view.is_crossed:
        return Series(placed.cells[(placed.header_row, column)], header, points, measure.unit)
    return Series(measure.name, header, points, measure.unit, carries=measures_carried(view, measure))


def measures_carried(view, measure) -> frozenset[str]:
    return frozenset(carried_lines(Path(measure.name), {column.name: column.expression for column in view.table.columns}))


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


def plot_by_outer_member(view) -> Plot:
    placed, row_of = view.placed, dict(zip(view.combinations, view.placed.body_rows))
    outer, inner = distinct(combination[0] for combination in view.combinations), view.ordered_members(view.rows[1], view.source_order)
    measured = [column for column in placed.base_indexes if not isinstance(view.measure_at(placed.header_row, column), Attribute)]
    labels = [label_text(view, cell_name(next(row for combination, row in row_of.items() if combination[1] == member), placed.label_columns[1]), view.rows[1]) for member in inner]
    series = [line_of(view, first, column, [row_of.get((first, member)) for member in inner]) for first in outer for column in measured]
    return Plot(labels, series, True, False, adds_up(view))


def line_of(view, member: object, column: int, rows: list[int | None]) -> Series:
    drawn = column_series(view, column)
    first = next(row for row in rows if row is not None)
    points = [Point() if row is None else view.placed.point(row, column) for row in rows]
    return Series(f"{view.member_text(member)} {drawn.name}", f'{cell_name(first, view.placed.label_columns[0])}&" "&{drawn.header}', points, drawn.unit, str(drawn.name))
