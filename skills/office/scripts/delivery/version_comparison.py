from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
import json
from pathlib import Path

from deck.deck_decisions import read_state, write_state
from delivery.delivered_metadata import COMPANION_FIELDS, metadata_path_of


MEMORY_FILE = "held-before.json"
COMPARISON_KEY = "comparedWithTheVersionDeliveredBefore"
UNCOMPARED_FIELDS = ("schema", COMPARISON_KEY, *COMPANION_FIELDS)
TEXTS_TOLD_MAXIMUM = 20
TEXT_LENGTH_MAXIMUM = 60


@dataclass(frozen=True)
class HeldText:
    place: str
    text: str


def held_before_task(file_path: Path) -> dict:
    remembered = read_state(MEMORY_FILE) or {}
    name = str(file_path.resolve())
    if name not in remembered:
        remembered[name] = last_delivered_holds(file_path)
        write_state(MEMORY_FILE, remembered)
    return remembered[name]


def last_delivered_holds(file_path: Path) -> dict:
    path = metadata_path_of(file_path)
    return (json.loads(path.read_text(encoding="utf-8")).get("holds") or {}) if path.is_file() else {}


def compared_with(before: dict, now: dict) -> dict:
    if not before or not now:
        return {}
    had, has = list(held_texts(before)), list(held_texts(now))
    return {COMPARISON_KEY: {
        "itHad": counted_parts(before),
        "itHasNow": counted_parts(now),
        "removedFrom": by_place(texts_missing(had, has)),
        "addedTo": by_place(texts_missing(has, had)),
    }}


def compared_fields(holds: dict) -> dict:
    return {name: value for name, value in holds.items() if name not in UNCOMPARED_FIELDS}


def counted_parts(holds: dict) -> str:
    return ", ".join(f"{len(value)} {name}" for name, value in compared_fields(holds).items() if isinstance(value, list) and value)


def held_texts(holds: dict) -> Iterator[HeldText]:
    for name, value in compared_fields(holds).items():
        parts = [(f"{name} {number}", part) for number, part in enumerate(value, 1)] if isinstance(value, list) else [(name, value)]
        yield from (HeldText(place, text) for place, part in parts for text in texts_in(part))


def texts_in(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from texts_in(item)
    elif value is not None:
        yield str(value)


def texts_missing(held: list[HeldText], elsewhere: list[HeldText]) -> list[HeldText]:
    left = Counter(entry.text for entry in elsewhere)
    missing = []
    for entry in held:
        if left[entry.text]:
            left[entry.text] -= 1
        else:
            missing.append(entry)
    return missing


def by_place(entries: list[HeldText]) -> dict[str, list[str]]:
    told: dict[str, list[str]] = {}
    for entry in entries[:TEXTS_TOLD_MAXIMUM]:
        told.setdefault(entry.place, []).append(entry.text[:TEXT_LENGTH_MAXIMUM])
    return told
