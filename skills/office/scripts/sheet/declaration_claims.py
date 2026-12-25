from __future__ import annotations

from decimal import Decimal
import re

from schemas.claims import cell_place, listed, text_claims
from schemas.typed_values import NUMBER_TYPES


MARKED_PARTS = ("views", "schedules")
TYPED_LIMIT = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")


def declaration_claims(declaration: dict) -> list[dict]:
    claims = list(text_claims("text", declaration.get("title"), "title", ("workbook title",)))
    for table_index, table in enumerate(listed(declaration.get("tables"))):
        claims += table_cell_claims(table, f"tables[{table_index}]")
    for index, assumption in enumerate(listed(declaration.get("assumptions"))):
        claims += assumption_claims(assumption, f"assumptions[{index}]")
    for name in MARKED_PARTS:
        for index, part in enumerate(listed(declaration.get(name))):
            for position, mark in enumerate(listed(part.get("marks"))):
                claims += mark_claims(mark, f"{name}[{index}].marks[{position}].when", str(part.get("title") or ""))
    for index, note in enumerate(listed(declaration.get("notes"))):
        claims += text_claims("text", note, f"notes[{index}]", ("note",))
    for chart_index, chart in enumerate(listed(declaration.get("charts"))):
        claims += text_claims("text", chart.get("title"), f"charts[{chart_index}].title", ("chart title",))
    return claims


def mark_claims(mark: dict, location: str, title: str) -> list[dict]:
    limits = [Decimal(number) for number in TYPED_LIMIT.findall(str(mark.get("when") or ""))]
    return list(text_claims("text", mark.get("when"), location, (title, "mark"))) if any(limits) else []


def without_withdrawn_marks(declaration: dict) -> dict:
    kept = {name: [part | {"marks": [mark for mark in part["marks"] if mark.get("when") is not None]} if part.get("marks") else part for part in listed(declaration.get(name))] for name in MARKED_PARTS if declaration.get(name)}
    return declaration | kept


def assumption_claims(assumption: dict, location: str) -> list[dict]:
    names = (str(assumption.get("name") or ""),)
    kind = assumption.get("type") or "quantity"
    return [*text_claims(kind, as_displayed(kind, assumption.get("value")), f"{location}.value", names), *text_claims("text", assumption.get("note"), f"{location}.note", names)]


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
