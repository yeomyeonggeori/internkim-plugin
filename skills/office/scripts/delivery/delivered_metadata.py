from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from delivery.doubts import Doubt


METADATA_SUFFIX = ".meta.json"
CONTENT_FIELDS = ("schema", "given", "tables", "assumptions", "views", "charts", "slides")
COMPANION_FIELDS = ("blanks",)
BLANKS_NAMED_MAXIMUM = 6
SHEET_MARK = "!"


def metadata_path_of(file_path: Path) -> Path:
    return file_path.with_name(file_path.name + METADATA_SUFFIX)


def write_metadata(file_path: Path, snapshot: dict, doubts: tuple[Doubt, ...], leftover_slides: list[dict]) -> Path:
    notes = [*blank_notes(snapshot_blanks(snapshot)), *contradiction_notes(doubts), *addition_notes(doubts), *leftover_notes(leftover_slides)]
    document = {"holds": holds_of(snapshot), "notes": [f"{file_path.name}: {note}" for note in notes]}
    path = metadata_path_of(file_path)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def holds_of(snapshot: dict) -> dict:
    held = {name: snapshot[name] for name in CONTENT_FIELDS if name in snapshot}
    if not held:
        return {}
    return held | {name: snapshot[name] for name in COMPANION_FIELDS if name in snapshot}


def snapshot_blanks(snapshot: dict) -> list[dict]:
    return [blank for blank in snapshot.get("blanks") or () if isinstance(blank, dict) and str(blank.get("label") or "").strip()]


def blank_notes(blanks: list[dict]) -> list[str]:
    if not blanks:
        return []
    named, others = blanks[:BLANKS_NAMED_MAXIMUM], blanks[BLANKS_NAMED_MAXIMUM:]
    listed = ", ".join(dict.fromkeys(str(blank["label"]) for blank in named))
    return [f"left blank, for the reply to offer to complete: {listed}{counted_blanks(others)}"]


def counted_blanks(blanks: list[dict]) -> str:
    if not blanks:
        return ""
    sheets = Counter(sheet for blank in blanks if (sheet := str(blank.get("field") or "").rpartition(SHEET_MARK)[0]))
    places = ", ".join(f"{count} in {sheet}" for sheet, count in sheets.items())
    return f", and {len(blanks)} more" + (f" ({places})" if places else "")


def contradiction_notes(doubts: tuple[Doubt, ...]) -> list[str]:
    differing = "; ".join(f"{doubt.place} says {quoted(doubt.text)}, {doubt.source} gives {quoted(doubt.given)}" for doubt in doubts if doubt.given)
    return [f"a source gives another value for these, so the reply names both values and asks which is right: {differing}"] if differing else []


def addition_notes(doubts: tuple[Doubt, ...]) -> list[str]:
    added = "; ".join(f"{doubt.place}: {quoted(doubt.text)}" for doubt in doubts if not doubt.given)
    return [f"the request and the attachments do not hold these, so the reply says I added this myself and asks whether it should stay: {added}"] if added else []


def leftover_notes(leftover_slides: list[dict]) -> list[str]:
    return [f"slides that still show a defect after the visual review, for the reply to say what remains: {', '.join(map(leftover_name, leftover_slides))}"] if leftover_slides else []


def leftover_name(leftover: dict) -> str:
    kinds = [*leftover.get("findings", ()), *leftover.get("measured", ())]
    return f"slide {leftover['number']}" + (f" ({', '.join(kinds)})" if kinds else "")


def quoted(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)
