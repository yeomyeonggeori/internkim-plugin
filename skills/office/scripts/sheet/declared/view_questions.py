from __future__ import annotations

from collections.abc import Iterable

from schemas.expression import Call, Path
from sheet.declared.record_views import MOST_COLUMNS_READ_AT_ONCE
from sheet.declared.source_tables import SourceTable
from sheet.declared.vocabulary import SUMMED
from sheet.workbook_declaration import MOST_SENTENCES


def measures_of(view: dict) -> list[str]:
    return [view["measure"]] if view.get("measure") else list(view.get("measures") or [])


def read_from_its_sums(view: dict, table: SourceTable, gathering: Iterable[SourceTable]) -> dict:
    if view.get("columns") or view.get("add") or view.get("ranked") or not view.get("rows"):
        return view
    summed = next((other for other in gathering if holds_the_sums(other, table, tuple(view["rows"]), measures_of(view))), None)
    if summed is None:
        return view
    return view | {"table": summed.name, "measure": None, "measures": [column.name for column in summed.columns if column.name not in view["rows"]]}


def holds_the_sums(other: SourceTable, table: SourceTable, rows: tuple[str, ...], measures: list[str]) -> bool:
    if other.name == table.name or other.document is not None or {column.name for column in other.dimensions} != set(rows):
        return False
    are_sums = all(is_the_sum(other, table, name) for name in measures)
    return are_sums and set(table.combinations(rows)) <= set(other.combinations(rows))


def is_the_sum(other: SourceTable, table: SourceTable, name: str) -> bool:
    added_up, gathered = table.named(name), other.named(name)
    if added_up is None or gathered is None or not added_up.adds_up or added_up.combine not in (None, SUMMED):
        return False
    return gathered.expression == Call(SUMMED, (Path(f"{table.name}.{name}"),))


def question_of(view: dict, table: SourceTable, gathering: Iterable[SourceTable]) -> tuple:
    if table.holds_single_figures:
        return (table.name,)
    shows_every_column = table in gathering and len(table.columns) <= MOST_COLUMNS_READ_AT_ONCE and not view.get("columns")
    measures = {column.name for column in table.columns} - set(view.get("rows") or ()) if shows_every_column else set(measures_of(view))
    return table.name, tuple(view.get("rows") or ()), view.get("columns"), view.get("ranked"), frozenset(measures)


def told_together(one: dict, other: dict) -> dict:
    joined = {name: together(one.get(name) or [], other.get(name) or []) for name in ("says", "marks", "add")}
    joined["says"] = joined["says"][:MOST_SENTENCES]
    measured = {} if one.get("columns") else {"measures": together(measures_of(one), measures_of(other)), "measure": None}
    return other | one | measured | joined | {"totals": bool(one.get("totals") or other.get("totals"))}


def together(entries: list, others: list) -> list:
    return [*entries, *(entry for entry in others if entry not in entries)]
