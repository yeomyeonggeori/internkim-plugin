from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
import re

from schemas.claims import cell_place, listed, text_claims
from schemas.typed_values import NUMBER_TYPES


MARKED_PARTS = ("views", "schedules")
SLOT = re.compile(r"\{[^{}]*\}")
TYPED_LIMIT = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")


def declaration_claims(declaration: dict) -> list[dict]:
    claims = list(text_claims("text", declaration.get("title"), "title", ("workbook title",)))
    for index, document in enumerate(listed(declaration.get("documents"))):
        claims += document_claims(document, f"documents[{index}]")
    for table_index, table in enumerate(listed(declaration.get("tables"))):
        claims += table_cell_claims(table, f"tables[{table_index}]")
    for index, assumption in enumerate(listed(declaration.get("assumptions"))):
        claims += assumption_claims(assumption, f"assumptions[{index}]")
    for index, scenario in enumerate(listed(declaration.get("scenarios"))):
        claims += scenario_claims(scenario, f"scenarios[{index}]", listed(declaration.get("assumptions")))
    for name in MARKED_PARTS:
        for index, part in enumerate(listed(declaration.get(name))):
            for position, mark in enumerate(listed(part.get("marks"))):
                claims += mark_claims(mark, f"{name}[{index}].marks[{position}].when", str(part.get("title") or ""))
    claims += note_claims(declaration.get("notes"), "notes")
    for chart_index, chart in enumerate(listed(declaration.get("charts"))):
        claims += text_claims("text", chart.get("title"), f"charts[{chart_index}].title", ("chart title",))
    return claims


def document_claims(document: dict, location: str) -> list[dict]:
    claims = [claim for name in ("title", "from") for claim in text_claims("text", document.get(name), f"{location}.{name}", (f"document {name}",))]
    for index, fact in enumerate(listed(document.get("facts"))):
        if not SLOT.search(str(fact.get("value"))):
            claims += text_claims("text", fact.get("value"), f"{location}.facts[{index}].value", (str(fact.get("name") or ""),))
    claims += table_cell_claims(document.get("items") or {}, f"{location}.items")
    for index, table in enumerate(listed(document.get("tables"))):
        claims += table_cell_claims(table, f"{location}.tables[{index}]")
    return claims + note_claims(document.get("notes"), f"{location}.notes")


def note_claims(notes: object, location: str) -> list[dict]:
    return [claim for index, note in enumerate(listed(notes)) for claim in text_claims("text", note, f"{location}[{index}]", ("note",))]


def mark_claims(mark: dict, location: str, title: str) -> list[dict]:
    limits = [Decimal(number) for number in TYPED_LIMIT.findall(str(mark.get("when") or ""))]
    return list(text_claims("text", mark.get("when"), location, (title, "mark"))) if any(limits) else []


def without_withdrawn_lines(declaration: dict) -> dict:
    kept = with_notes_left(declaration)
    if declaration.get("documents"):
        kept["documents"] = [document | with_notes_left(document) for document in listed(declaration["documents"])]
    kept |= {name: [part | {"marks": [mark for mark in part["marks"] if mark.get("when") is not None]} if part.get("marks") else part for part in listed(declaration.get(name))] for name in MARKED_PARTS if declaration.get(name)}
    return declaration | kept


def with_notes_left(part: dict) -> dict:
    return {"notes": [note for note in listed(part["notes"]) if note is not None]} if part.get("notes") else {}


def assumption_claims(assumption: dict, location: str) -> list[dict]:
    names = (str(assumption.get("name") or ""),)
    kind = assumption.get("type") or "quantity"
    return [*text_claims(kind, as_displayed(kind, assumption.get("value")), f"{location}.value", names), *text_claims("text", assumption.get("note"), f"{location}.note", names)]


def scenario_claims(scenario: dict, location: str, assumptions: list[dict]) -> list[dict]:
    kinds = {assumption.get("name"): assumption.get("type") or "quantity" for assumption in assumptions}
    name = str(scenario.get("name") or "")
    given = [claim for key, value in (scenario.get("set") or {}).items() if value != 0 and not names_an_input(value, kinds) for claim in text_claims(kinds.get(key, "quantity"), as_displayed(kinds.get(key, "quantity"), value), f"{location}.set.{key}", (name, key))]
    return [*text_claims("text", name, f"{location}.name", ("case",)), *given]


def names_an_input(value: object, names: Iterable[str]) -> bool:
    return isinstance(value, str) and any(name in value for name in names if name)


def table_cell_claims(table: dict, location: str) -> list[dict]:
    columns = [column for column in listed(table.get("columns")) if isinstance(column, dict) and not column.get("formula")]
    claims = []
    for row_index, row in enumerate(listed(table.get("rows"))):
        for cell_index, cell in enumerate(listed(row)):
            column = columns[cell_index] if cell_index < len(columns) else {}
            kind = column.get("type") or "text"
            if kind in NUMBER_TYPES and cell == 0:
                continue
            names = (str(table.get("name") or ""), *cell_place(listed(row), cell_index, column))
            claims += text_claims(kind, as_displayed(kind, cell), f"{location}.rows[{row_index}][{cell_index}]", names)
    return claims


def as_displayed(kind: str, value: object) -> object:
    if kind != "percent" or isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return f"{(Decimal(str(value)) * 100).normalize():f}%"
