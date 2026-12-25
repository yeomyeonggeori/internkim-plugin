from __future__ import annotations

from schemas.claims import listed, text_claims


MARKED_PARTS = ("views", "schedules")


def declaration_claims(declaration: dict) -> list[dict]:
    claims = list(text_claims("text", declaration.get("title"), "title", ("workbook title",)))
    for table_index, table in enumerate(listed(declaration.get("tables"))):
        claims += table_cell_claims(table, f"tables[{table_index}]")
    for index, assumption in enumerate(listed(declaration.get("assumptions"))):
        claims += assumption_claims(assumption, f"assumptions[{index}]")
    for name in MARKED_PARTS:
        for index, part in enumerate(listed(declaration.get(name))):
            for position, mark in enumerate(listed(part.get("marks"))):
                claims += text_claims("text", mark, f"{name}[{index}].marks[{position}]", (str(part.get("title") or ""), "mark"))
    for chart_index, chart in enumerate(listed(declaration.get("charts"))):
        claims += text_claims("text", chart.get("title"), f"charts[{chart_index}].title", ("chart title",))
    return claims


def without_withdrawn_marks(declaration: dict) -> dict:
    kept = {name: [part | {"marks": [mark for mark in part["marks"] if mark is not None]} if part.get("marks") else part for part in listed(declaration.get(name))] for name in MARKED_PARTS if declaration.get(name)}
    return declaration | kept


def assumption_claims(assumption: dict, location: str) -> list[dict]:
    names = (str(assumption.get("name") or ""),)
    return [*text_claims(assumption.get("type") or "quantity", assumption.get("value"), f"{location}.value", names), *text_claims("text", assumption.get("note"), f"{location}.note", names)]


def table_cell_claims(table: dict, location: str) -> list[dict]:
    columns = [column for column in listed(table.get("columns")) if isinstance(column, dict)]
    claims = []
    for row_index, row in enumerate(listed(table.get("rows"))):
        for cell_index, cell in enumerate(listed(row)):
            column = columns[cell_index] if cell_index < len(columns) else {}
            names = (str(table.get("name") or ""), str(column.get("name") or ""))
            claims += text_claims(column.get("type") or "text", cell, f"{location}.rows[{row_index}][{cell_index}]", names)
    return claims
