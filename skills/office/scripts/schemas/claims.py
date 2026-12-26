from __future__ import annotations

import re

from schemas.document_language import document_language
from schemas.schema_document import DocumentSchema, SchemaField
from schemas.typed_values import FIGURE_TYPE, MOMENT_TYPE, NUMBER_TYPES, format_number_value, numeric_value

WHOLE_TYPES = (*NUMBER_TYPES, FIGURE_TYPE)
CLAIMED_TYPES = ("text", "person", "organization", "date", MOMENT_TYPE, "cell", *WHOLE_TYPES)
LABEL_SEPARATOR = ": "
LONGEST_NAME = 60
PLACE_SEPARATOR = " > "
WHOLE_TEXT_FIELDS = ("type", "text")
LABELS_SHOWN = 20
ROWS_SHOWN = 3
TABLE_PART = re.compile(r"(?P<table>.+)\.(?:rows|columns|total)\[")
SENTENCE_END = re.compile(r"(?<!^\d\.)(?<!^\d\d\.)(?:(?<=[.!?。])(?<!\d\.)|(?<=\d\.)(?=\s+[^\s\d(]))\s+", re.MULTILINE)


def written_claims(schema: DocumentSchema, given: dict) -> list[dict]:
    return list(record_claims(schema.fields, given, "", (), document_language(schema, given)))


def record_claims(fields: tuple, record: dict, location: str, names: tuple, language: str):
    for field in fields:
        value = record.get(field.name)
        if value is None or field.choices:
            continue
        path = f"{location}.{field.name}" if location else field.name
        yield from field_claims(field, value, record, path, names + human_label(field), language)


def field_claims(field: SchemaField, value: object, record: dict, path: str, names: tuple, language: str):
    if field.is_labelled_figure:
        for index, child in enumerate(listed(value)):
            if isinstance(child, dict) and child.get("figure") is not None:
                yield from text_claims(FIGURE_TYPE, labelled_figure(child, child["figure"]), f"{path}[{index}].figure", names + heading_of(child))
    elif field.is_record_list:
        for index, child in enumerate(listed(value)):
            if isinstance(child, dict):
                yield from (placed_in_record(claim, child) for claim in record_claims(field.fields, child, f"{path}[{index}]", names + heading_of(child), language))
    elif field.type == "list" and field.item == "row":
        columns = [column for column in listed(record.get("columns")) if isinstance(column, dict)]
        for row_index, row in enumerate(listed(value)):
            for cell_index, cell in enumerate(listed(row)):
                column = columns[cell_index] if cell_index < len(columns) else {}
                yield from text_claims(column.get("type", "text"), with_its_unit(column, cell, language), f"{path}[{row_index}][{cell_index}]", names + cell_place(listed(row), cell_index, column))
    elif field.type == "list":
        for index, item in enumerate(listed(value)):
            yield from text_claims(field.item, item, f"{path}[{index}]", names)
    elif field.type == "cell":
        yield from text_claims(str(record.get("type") or "text"), value, path, names)
    else:
        yield from text_claims(field.type, value, path, names)


def written_tables(schema: DocumentSchema, given: dict) -> list[dict]:
    return list(record_tables(schema.fields, given, "", ()))


def record_tables(fields: tuple, record: dict, location: str, names: tuple):
    for field in fields:
        value = listed(record.get(field.name))
        if value and field.type == "list" and field.item == "row":
            columns = [column.get("name") for column in listed(record.get("columns")) if isinstance(column, dict)]
            yield described_table(location, PLACE_SEPARATOR.join(names), columns, value)
        elif field.is_record_list:
            path = f"{location}.{field.name}" if location else field.name
            for index, child in enumerate(value):
                if isinstance(child, dict):
                    yield from record_tables(field.fields, child, f"{path}[{index}]", names + human_label(field) + heading_of(child))


def described_table(path: str, title: str, columns: list, rows: list) -> dict:
    shown = [[shown_cell(cell) for cell in listed(row)] for row in rows[:LABELS_SHOWN]]
    return {
        "path": path,
        "title": title,
        "columns": [shown_cell(column) for column in columns],
        "firstColumn": [row[0] for row in shown if row],
        "rows": shown[:ROWS_SHOWN],
        "size": f"{len(rows)} rows x {len(columns)} columns",
    }


def shown_cell(cell: object) -> str:
    return "" if cell is None else str(cell)


def table_of(path: str) -> str:
    part = TABLE_PART.match(path)
    return part["table"] if part else ""


def text_claims(kind: str, value: object, path: str, names: tuple):
    if kind not in CLAIMED_TYPES or value is None or isinstance(value, bool) or not str(value).strip():
        return
    pieces = claimed_pieces(kind, value)
    place = PLACE_SEPARATOR.join(names) or path.rsplit(".", 1)[-1]
    for index, piece in enumerate(pieces):
        yield {"path": f"{path}#{index}" if len(pieces) > 1 else path, "at": place, "text": piece}


def claimed_pieces(kind: str, value: object) -> list[str]:
    if not isinstance(value, str):
        return [shown_value(kind, value)]
    return [value.strip()] if kind in WHOLE_TYPES else sentences(value)


def with_its_unit(column: dict, cell: object, language: str) -> object:
    kind, number = column.get("type"), numeric_value(cell, "cell")
    return cell if kind not in NUMBER_TYPES or number is None else format_number_value(kind, number, column.get("unit") or "", language, "cell")


def labelled_figure(record: dict, figure: str) -> str:
    return f"{figure_label(record)}{figure}"


def figure_label(record: dict) -> str:
    return f"{record['label']}{LABEL_SEPARATOR}" if record.get("label") else ""


def shown_value(kind: str, value: object) -> str:
    return f"{value}%" if kind == "percent" else str(value)


def sentences(text: str) -> list[str]:
    return [piece for piece in (part.strip() for part in SENTENCE_END.split(text)) if piece]


def listed(value: object) -> list:
    return value if isinstance(value, list) else []


def human_label(field: SchemaField) -> tuple:
    return (field.label,) if field.label != field.name else ()


def heading_of(record: dict) -> tuple:
    heading = record.get("heading") or record.get("label")
    return (heading,) if isinstance(heading, str) and heading.strip() else ()


def placed_in_record(claim: dict, record: dict) -> dict:
    name = "" if heading_of(record) else record_name(record)
    return claim if not name or name in claim["text"] or name in claim["at"] else claim | {"at": PLACE_SEPARATOR.join((claim["at"], name))}


def record_name(record: dict) -> str:
    texts = (value for name, value in record.items() if name not in WHOLE_TEXT_FIELDS and isinstance(value, str))
    return next((text for text in texts if text.strip() and len(text) <= LONGEST_NAME), "")


def cell_place(row: list, cell_index: int, column: dict) -> tuple:
    row_name = row[0] if cell_index and isinstance(row[0], str) and row[0].strip() else ""
    unit = f" ({column['unit']})" if column.get("unit") else ""
    return tuple(part for part in (row_name, f"{column.get('name') or ''}{unit}".strip()) if part)
