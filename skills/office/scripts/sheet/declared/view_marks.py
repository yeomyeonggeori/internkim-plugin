from __future__ import annotations

from core.office_result import Issue
from schemas.expression import Binary, Scope, evaluate, referenced_paths
from sheet.declared.formula_language import parse_mark
from sheet.declared.placed import Mark, cell_name
from sheet.declared.source_tables import distinct, invalid
from sheet.declared.view_formulas import excel_text
from sheet.declared.vocabulary import NOTICE
from sheet.sheet_definitions import MARK_HOLDS_FOR_MOST


FEWEST_TELLING_CELLS = 4


def marks_of(view) -> list[Mark]:
    return [mark(view, declared, f"{view.location}.marks[{index}].when") for index, declared in enumerate(view.entry.get("marks") or [])]


def mark(view, declared: dict, location: str) -> Mark:
    names = (*view.names.assumptions.names, *view.column_names, *view.placed.added_columns)
    comparison = parse_mark(declared["when"], location, names)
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

    given = [f'{cell_of(name)}<>""' if name in in_view and view.place_of(name, places[0]) in view.placed.text_cells else f"ISNUMBER({cell_of(name)})" for name in compared]
    condition = excel_text(comparison, lambda call: None, cell_of)
    marked = [place for place in places if evaluate(comparison, Scope(value_of=value_at(place)))]
    report_mark_of_most(view.issues, view.entry["title"], declared, len(marked), len(places))
    return Mark(declared["when"], f"{cell_name(*places[0])}:{cell_name(*places[-1])}", f"=AND({','.join([*given, condition])})", [view.place_label(*place) for place in marked], declared.get("means", NOTICE))


def marked_places(view, comparison: Binary, location: str) -> list[tuple[int, int]]:
    placed, leading = view.placed, next(iter(referenced_paths(comparison.left)), None)
    first = (placed.body_rows[0], placed.base_indexes.start)
    start = view.place_of(leading, first) if leading else None
    if start is None:
        raise invalid(f"{location}: {leading!r} is not shown in this view, and the cells a mark colors are the ones it names first", location, "start with the measure or added column to mark, such as Actual > Budget")
    if view.is_crossed:
        return [(row, column) for row in placed.body_rows for column in placed.base_indexes]
    if view.is_stepped:
        return [(start[0], column) for column in placed.base_indexes]
    compares_columns = sum(view.place_of(name, first) is not None for name in distinct(referenced_paths(comparison))) > 1
    return [(row, start[1]) for row in (placed.rows_with_total if compares_columns else placed.body_rows)]


def report_mark_of_most(issues: list[Issue], title: str, declared: dict, marked: int, count: int) -> None:
    if count >= FEWEST_TELLING_CELLS and marked * 4 > count * 3:
        issues.append(MARK_HOLDS_FOR_MOST.issue(f"{title}: {declared['when']} holds in {marked} of {count} cells, so the color singles out nothing", title))
