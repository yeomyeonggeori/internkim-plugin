from __future__ import annotations

from collections.abc import Iterator
import re

from sheet.declared.source_tables import invalid


FUSED_WORDS = re.compile(r"[A-Za-z]*[a-z][A-Z][A-Za-z]*")
WORD_START = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
FEWEST_FUSED_NAMES = 2
NAMED_PARTS = ("title", "name")
NESTED_PARTS = ("tables", "columns", "assumptions", "documents", "facts", "items", "totals", "views", "add", "schedules", "rows", "charts", "scenarios")


def refuse_code_names(declaration: dict) -> None:
    labels = list(labels_in(declaration, "declaration"))
    fused = [(location, label) for location, label in labels if FUSED_WORDS.fullmatch(label)]
    written_as_code = [(location, label) for location, label in labels if "_" in label] or (fused if len(fused) >= FEWEST_FUSED_NAMES else [])
    if written_as_code:
        location, label = written_as_code[0]
        raise invalid(f"{location}: {label!r} reads like an identifier, and readers see it as it is", location, f"write every name the way a person reads it, such as {as_words(label)!r}")


def labels_in(part: dict, location: str) -> Iterator[tuple[str, str]]:
    yield from ((f"{location}.{name}", part[name]) for name in NAMED_PARTS if isinstance(part.get(name), str))
    for name in NESTED_PARTS:
        nested = part.get(name)
        if isinstance(nested, dict):
            yield from labels_in(nested, f"{location}.{name}")
        for index, entry in enumerate(nested if isinstance(nested, list) else []):
            if isinstance(entry, dict):
                yield from labels_in(entry, f"{location}.{name}[{index}]")


def as_words(label: str) -> str:
    first, *rest = [word for piece in label.split("_") for word in WORD_START.split(piece) if word] or [label]
    return " ".join([first[:1].upper() + first[1:], *(word if word.isupper() else word.lower() for word in rest)])
