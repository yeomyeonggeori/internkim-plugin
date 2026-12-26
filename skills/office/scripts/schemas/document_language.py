from __future__ import annotations

from core.text_script import is_east_asian_text
from schemas.schema_document import DocumentSchema

LANGUAGE_FIELD = "language"
MACHINE_FIELDS = ("type", "unit", LANGUAGE_FIELD)


def document_language(schema: DocumentSchema, given: dict) -> str:
    if not schema.field(LANGUAGE_FIELD):
        return schema.language
    return given.get(LANGUAGE_FIELD) or language_written_in(" ".join(written_texts(given))) or schema.language


def language_written_in(text: str) -> str:
    if not any(map(str.isalpha, text)):
        return ""
    return "ko" if is_east_asian_text(text) else "en"


def written_texts(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for child in value:
            yield from written_texts(child)
    elif isinstance(value, dict):
        for name, child in value.items():
            if name not in MACHINE_FIELDS:
                yield from written_texts(child)
