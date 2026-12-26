from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from openpyxl.utils.cell import absolute_coordinate

from core.office_result import Issue
from schemas.expression import Binary, Call, Number, Scope, evaluate, referenced_paths
from sheet.declared.column_behavior import nodes_in
from sheet.declared.declared_names import DeclaredNames
from sheet.declared.formula_language import parse_mark
from sheet.declared.placed import cell_name
from sheet.declared.plots import Mark
from sheet.declared.row_formulas import rewritten
from sheet.declared.source_tables import Column, SourceTable, distinct, invalid
from sheet.declared.view_formulas import excel_text
from sheet.declared.vocabulary import ADDS_UP, COUNTED, EXTREMES, NOTICE, SUMMED
from sheet.sheet_definitions import MARK_HOLDS_FOR_MOST


FEWEST_TELLING_CELLS = 4


@dataclass(frozen=True)
class RateMark:
    declared: dict
    comparison: Binary
    column: Column
    location: str

    def is_about(self, column: Column | None) -> bool:
        return column is not None and (column.name, column.unit) == (self.column.name, self.column.unit) and is_rate(column)


def is_rate(column: Column) -> bool:
    is_the_same_for_one_row_and_many = column.type == "percent" or column.behavior != ADDS_UP or column.combine not in (None, SUMMED, COUNTED)
    return column.holds_numbers and is_the_same_for_one_row_and_many


def rate_mark(declared: dict, location: str, table: SourceTable, added: list[str], names: DeclaredNames) -> RateMark | None:
    comparison = parse_mark(declared["when"], location, (*names.assumptions.names, *(column.name for column in table.columns), *added))
    compared = [name for name in distinct(referenced_paths(comparison)) if table.named(name) is not None or not names.is_single(name)]
    column = table.named(compared[0]) if len(compared) == 1 else None
    is_carried = column is not None and is_rate(column) and not any(isinstance(node, Call) for node in nodes_in(comparison))
    return RateMark(declared, comparison, column, location) if is_carried else None


def marks_of(view, carried: list[RateMark]) -> list[Mark]:
    names = (*view.names.assumptions.names, *view.column_names, *view.placed.added_columns)
    located = [(declared, f"{view.location}.marks[{index}].when") for index, declared in enumerate(view.entry.get("marks") or [])]
    own = [(declared, parse_mark(declared["when"], location, names), location) for declared, location in located]
    marked = {name for _, comparison, _ in own for name in referenced_paths(comparison)}
    shown = {measure.name: measure.column for measure in view.measures if measure.name not in marked}
    return [reported(mark(view, *parts), view.issues, view.entry["title"]) for parts in own] + [mark(view, rate.declared, rate.comparison, rate.location) for rate in carried if rate.is_about(shown.get(rate.column.name))]


def table_marks(table: SourceTable, carried: list[RateMark], names: DeclaredNames) -> list[Mark]:
    return [table_mark(table, rate, names) for rate in carried if rate.is_about(table.named(rate.column.name))]


def table_mark(table: SourceTable, rate: RateMark, names: DeclaredNames) -> Mark:
    name, index = rate.column.name, table.index(rate.column.name)
    first, last = table.cell(name, 0), table.cell(name, table.row_count - 1)
    condition = excel_text(rate.comparison, lambda call: None, lambda other: first if other == name else names.address(other))
    marked = [row for row in table.rows if evaluate(rate.comparison, Scope(value_of=lambda other, row=row: row[index] if other == name else names.value(other)))]
    return Mark(rate.declared["when"], f"{first}:{last}", f"=AND(ISNUMBER({first}),{condition})", [table.record_label(row) for row in marked], rate.declared.get("means", NOTICE), table.row_count)


def mark(view, declared: dict, declared_comparison: Binary, location: str) -> Mark:
    comparison = declared_comparison
    places = marked_places(view, comparison, location)
    compared = distinct(referenced_paths(comparison))
    in_view = [name for name in compared if view.place_of(name, places[0]) is not None]
    unknown = next((name for name in compared if name not in in_view and not view.names.is_single(name)), None)
    if unknown is not None:
        raise invalid(f"{location}: {unknown!r} is not shown in this view, and it is no assumption", location, "compare a figure the view shows with a number, an assumption, or another figure it shows")

    def cell_of(name: str) -> str:
        return cell_name(*view.place_of(name, places[0])) if name in in_view else view.names.address(name)

    def value_at(place: tuple[int, int]):
        return lambda name: view.placed.shown_values.get(view.place_of(name, place)) if name in in_view else view.names.value(name)

    def cells_of(name: str) -> list[tuple[int, int]]:
        return [view.place_of(name, place) for place in places if place[0] != view.placed.total_row]

    comparison = with_extremes_found(comparison, lambda name: [view.placed.shown_values.get(cell) for cell in cells_of(name)])
    given = [f'{cell_of(name)}<>""' if name in in_view and view.place_of(name, places[0]) in view.placed.text_cells else f"ISNUMBER({cell_of(name)})" for name in compared]
    condition = excel_text(declared_comparison, extreme_text(lambda name: [cell_name(*cell) for cell in cells_of(name)]), cell_of)
    marked = [place for place in places if evaluate(comparison, Scope(value_of=value_at(place)))]
    return Mark(declared["when"], f"{cell_name(*places[0])}:{cell_name(*places[-1])}", f"=AND({','.join([*given, condition])})", [view.place_label(*place) for place in marked], declared.get("means", NOTICE), len(places), judged_cells(view, leading_name(comparison), places))


def judged_cells(view, verdict: str | None, places: list[tuple[int, int]]) -> str:
    column = view.table.named(verdict) if verdict else None
    if column is None or column.expression is None or column.holds_numbers:
        return ""
    read = [name for name in referenced_paths(column.expression) if (known := view.table.named(name)) is not None and known.holds_numbers and view.place_of(name, places[0]) is not None]
    return f"{cell_name(*view.place_of(read[0], places[0]))}:{cell_name(*view.place_of(read[0], places[-1]))}" if read else ""


def leading_name(comparison: Binary) -> str | None:
    return next(iter(referenced_paths(comparison.left)), None)


def with_extremes_found(comparison: Binary, values_of: Callable[[str], list]) -> Binary:
    def found(part) -> Number | None:
        if not isinstance(part, Call):
            return None
        _, chosen = EXTREMES[part.function]
        return Number(chosen((value for value in values_of(part.arguments[0].name) if value is not None), default=None))

    return rewritten(comparison, found)


def extreme_text(cells_of: Callable[[str], list[str]]) -> Callable[[Call], str]:
    def text(call: Call) -> str:
        cells = cells_of(call.arguments[0].name)
        return f"{EXTREMES[call.function][0]}({absolute_coordinate(f'{cells[0]}:{cells[-1]}')})"

    return text


def marked_places(view, comparison: Binary, location: str) -> list[tuple[int, int]]:
    placed, leading = view.placed, leading_name(comparison)
    first = (placed.body_rows[0], placed.base_indexes.start)
    start = view.place_of(leading, first) if leading else None
    if start is None:
        raise invalid(f"{location}: {leading!r} is not shown in this view, and the cells a mark colors are the ones it names first", location, "start with the measure or added column to mark, such as Actual > Budget")
    if beneath := view.places_beneath(leading):
        return beneath
    if view.is_crossed:
        return [(row, column) for row in placed.body_rows for column in placed.base_indexes]
    if view.is_stepped:
        return [(start[0], column) for column in placed.base_indexes]
    compares_columns = sum(view.place_of(name, first) is not None for name in distinct(referenced_paths(comparison))) > 1
    return [(row, start[1]) for row in (placed.rows_with_total if compares_columns else placed.body_rows)]


def reported(found: Mark, issues: list[Issue], title: str) -> Mark:
    marked, count = len(found.marked), found.cell_count
    if count >= FEWEST_TELLING_CELLS and marked * 4 > count * 3:
        issues.append(MARK_HOLDS_FOR_MOST.issue(f"{title}: {found.text} holds in {marked} of {count} cells, so the color singles out nothing", title))
    return found
