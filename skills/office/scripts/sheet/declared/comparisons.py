from __future__ import annotations

from decimal import Decimal

from schemas.expression import Call, Path
from sheet.declared.member_order import cut_short
from sheet.declared.placed import cell_name, shortened_list
from sheet.declared.source_tables import SourceTable, distinct, invalid
from sheet.declared.units import Unit, computed_decimals, number_format
from sheet.declared.view_formulas import change_formula, is_complete, share_formula
from sheet.sheet_definitions import COMPARISON_LEFT_BLANK


CHANGE_FUNCTIONS = ("change", "percentChange")
SHARE_FUNCTION = "share"
SHARE = Unit("percent")
Place = tuple[int, int]


def add_comparisons(view) -> None:
    for index, (entry, expression) in enumerate(zip(view.entry.get("add") or [], view.comparisons)):
        add_comparison(view, entry, expression, f"{view.location}.add[{index}].expression")


def add_comparison(view, entry: dict, expression, location: str) -> None:
    if not isinstance(expression, Call) or expression.function not in (*CHANGE_FUNCTIONS, SHARE_FUNCTION):
        raise invalid(f"{location}: add compares members with percentChange, change or share; arithmetic is a computed column of the table", location, f'give {view.table.name} the column {{"name": "{entry["name"]}", "formula": "{entry["expression"]}"}} and show it as a measure')
    if view.is_stepped or not all(isinstance(argument, Path) for argument in expression.arguments):
        raise invalid(f"{location}: {expression.function} takes a measure and a dimension of a view that has rows", location)
    measure = view.measure(expression.arguments[0].name, location)
    dimension = view.dimension(expression.arguments[1].name, location).name
    targets = [column for column in view.placed.base_indexes if view.measure_at(view.placed.header_row, column).name == measure.name]
    is_across = view.is_crossed and dimension == view.across.name
    if not is_across and dimension not in [column.name for column in view.rows]:
        raise invalid(f"{location}: {dimension!r} is neither this view's columns nor one of its rows", location)
    if expression.function == SHARE_FUNCTION:
        add_shares(view, entry, targets, is_across)
    elif is_across:
        add_changes(view, entry, expression.function, dimension, [(current, {row: (row, previous) for row in view.placed.rows_with_total}) for previous, current in zip(targets, targets[1:])])
    else:
        add_changes(view, entry, expression.function, dimension, [(target, {row: (previous, target) for row, previous in previous_rows(view, dimension).items()}) for target in targets])


def put_added_header(view, entry: dict, target: int, is_several: bool, unit: Unit) -> int:
    placed, column = view.placed, view.placed.last_column + 1
    placed.units[column] = unit
    if not is_several:
        placed.put(placed.header_row, column, entry["name"])
        placed.added_columns[entry["name"]] = column
        return column
    placed.put(placed.header_row, column, placed.cells[(placed.header_row, target)])
    group = next((group for group in placed.groups if group["name"] == entry["name"] and group["last"] + 1 == column), None)
    if group is None:
        group = {"name": entry["name"], "first": column, "last": column}
        placed.groups.append(group)
    group["last"] = column
    if placed.group_row is not None:
        placed.put(placed.group_row, group["first"], entry["name"])
    return column


def add_shares(view, entry: dict, targets: list[int], is_across: bool) -> None:
    placed = view.placed
    for target in targets:
        column = put_added_header(view, entry, target, len(targets) > 1, SHARE)
        for row in placed.rows_with_total:
            whole = (row, placed.total_column) if is_across else (placed.total_row, target)
            part_value, whole_value = placed.values.get((row, target)), placed.values.get(whole)
            share = part_value / whole_value if part_value is not None and whole_value else None
            view.put_marked(row, column, share_formula(cell_name(row, target), cell_name(*whole)), number_format(SHARE, computed_decimals(SHARE, [])), share, bool({(row, target), whole} & placed.partial))


def previous_rows(view, dimension: str) -> dict[int, int]:
    level = [column.name for column in view.rows].index(dimension)
    order = distinct(combination[level] for combination in view.combinations)
    ordered = view.ordered_members(view.rows[level], view.source_order, None, order)
    row_of = dict(zip(view.combinations, view.placed.body_rows))
    previous = {}
    for combination, row in row_of.items():
        position = ordered.index(combination[level])
        earlier = (*combination[:level], ordered[position - 1], *combination[level + 1:]) if position else None
        if earlier in row_of:
            previous[row] = row_of[earlier]
    return previous


def add_changes(view, entry: dict, function: str, dimension: str, comparisons: list[tuple[int, dict[int, Place]]]) -> None:
    for target, previous_places in comparisons:
        measure = view.measure_at(view.placed.header_row, target)
        values = {row: change(view, function, dimension, (row, target), place) for row, place in previous_places.items()}
        unit = SHARE if function == "percentChange" else measure.unit
        shown_as = number_format(unit, computed_decimals(unit, [value for value in values.values() if value is not None], 0 if function == "percentChange" else measure.decimals(unit, [])))
        column = put_added_header(view, entry, target, len(comparisons) > 1, unit)
        for row in view.placed.rows_with_total:
            place = previous_places.get(row)
            is_comparable = place is not None and not covers_unevenly(view, dimension, (row, target), place)
            view.placed.put(row, column, compared_formula(view, function, (row, target), place) if is_comparable else None, shown_as, values.get(row))
        report_uneven(view, entry, dimension, target, previous_places)


def change(view, function: str, dimension: str, current: Place, previous: Place) -> Decimal | None:
    now, before = view.placed.values.get(current), view.placed.values.get(previous)
    if now is None or before is None or {current, previous} & view.placed.partial or covers_unevenly(view, dimension, current, previous):
        return None
    if function == "change":
        return now - before
    return now / before - 1 if before else None


def compared_formula(view, function: str, current: Place, previous: Place) -> str:
    conditions = [is_complete(shown.measure.table, shown.measure.column, shown.criteria) for shown in (view.shown[current], view.shown[previous])]
    return change_formula(function, cell_name(*current), cell_name(*previous), conditions)


def covers_unevenly(view, dimension: str, current: Place, previous: Place) -> bool:
    now, before = view.shown[current].members, view.shown[previous].members
    return bool({now[dimension], before[dimension]} & members_cut_short(view.table, dimension, set(now)))


def members_cut_short(table: SourceTable, dimension: str, fixed: set[str]) -> set:
    members = [member for member in table.members(dimension) if member is not None]
    summed_away = [column.name for column in table.dimensions if column.name not in fixed]
    return {short for other in summed_away for short in cut_short({member: [part for part in distinct(table.rows[position][table.index(other)] for position in table.rows_where({dimension: member})) if part is not None] for member in members})}


def report_uneven(view, entry: dict, dimension: str, target: int, previous_places: dict[int, Place]) -> None:
    placed = view.placed
    uneven = [view.place_label(row, target) for row, place in previous_places.items() if {(row, target), place} <= set(placed.values) and covers_unevenly(view, dimension, (row, target), place)]
    if uneven and (placed.group_row or not placed.groups):
        view.issues.append(COMPARISON_LEFT_BLANK.issue(f"{view.entry['title']}: {entry['name']} is blank for {shortened_list(uneven, 'en')}, because the records on one side of that comparison cover fewer periods than on the other", view.entry["title"]))
