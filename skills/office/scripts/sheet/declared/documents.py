from __future__ import annotations

from dataclasses import dataclass, field

from schemas.typed_values import NUMBER_TYPES
from sheet.declared.source_tables import SourceTable, distinct, invalid, source_table


@dataclass
class Document:
    entry: dict
    location: str
    items: SourceTable
    totals: SourceTable | None
    tables: list[SourceTable] = field(default_factory=list)

    @property
    def title(self) -> str:
        return self.entry["title"]

    @property
    def every_table(self) -> list[SourceTable]:
        return [self.items, *([self.totals] if self.totals else []), *self.tables]

    def with_calculated(self, tables: dict[str, SourceTable]) -> Document:
        return Document(self.entry, self.location, tables[self.items.name], self.totals and tables[self.totals.name], [tables[table.name] for table in self.tables])


def declared_document(entry: dict, location: str, language: str) -> Document:
    repeated = next((index for index, fact in enumerate(entry.get("facts") or []) if entry.get("from") and fact.get("value") == entry["from"]), None)
    if repeated is not None:
        raise invalid(f"{location}.facts[{repeated}]: {entry['from']!r} already stands beside the title", f"{location}.facts[{repeated}]", "leave the fact out")
    own = {"document": entry["title"]}
    items = source_table(grouped_together(entry, location), f"{location}.items", language, heading_column=entry.get("groupBy"), **own)
    steps = {"name": f"{entry['title']} totals", "columns": entry.get("totals") or [], "rows": [[]]}
    totals = source_table(steps, location, language, columns_field="totals", **own) if steps["columns"] else None
    return Document(entry, location, items, totals, [source_table(table, f"{location}.tables[{index}]", language, **own) for index, table in enumerate(entry.get("tables") or [])])


def grouped_together(entry: dict, location: str) -> dict:
    items, group = entry["items"], entry.get("groupBy")
    if group is None:
        return items
    typed = [column for column in items["columns"] if not column.get("formula")]
    index = next((index for index, column in enumerate(typed) if column["name"] == group), None)
    if index is None or typed[index].get("type") in NUMBER_TYPES or items.get("csvPath"):
        raise invalid(f"{location}.groupBy: {group!r} is no text column typed in the rows of {items['name']}", f"{location}.groupBy", "name the column whose values head the groups, or leave groupBy out")
    if items.get("blankRows"):
        raise invalid(f"{location}.items.blankRows: a row still to fill belongs to no group", f"{location}.items.blankRows", "leave blankRows or groupBy out")
    rows = items.get("rows") or []
    groups = distinct(row[index] for row in rows if len(row) > index)
    return {**items, "rows": sorted(rows, key=lambda row: groups.index(row[index]) if len(row) > index else 0)}
