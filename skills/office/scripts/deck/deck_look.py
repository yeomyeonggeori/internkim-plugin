from __future__ import annotations

import json
from pathlib import Path

from core.office_result import Issue
from core.office_routing import LOOK_FILE_NAME
from look.choose import FileSubject, newly_chosen_look
from look.derive import Look
from look.facts import brand_font
from look.requested_look import read_requested_look


SHOWN_IN_A_ROOM = "slides, shown on a screen in a room while someone speaks"


def deck_look(directory: Path, document: dict) -> tuple[Look | None, list[Issue]]:
    path = directory / LOOK_FILE_NAME
    if path.is_file():
        return read_requested_look(path)
    chosen = newly_chosen_look(path, deck_subject(document))
    if not path.is_file():
        return chosen, []
    set_in_the_brand_font(path)
    return read_requested_look(path)


def set_in_the_brand_font(path: Path) -> None:
    font = brand_font()
    if font:
        seeds = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(seeds | {"display": font, "text": font}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def deck_subject(document: dict) -> FileSubject:
    cover, *pages = (page["title"] for page in document["pages"])
    return FileSubject(cover, tuple(pages), SHOWN_IN_A_ROOM)


def look_families(look: Look) -> list[str]:
    return list(dict.fromkeys((look.seeds.display, look.seeds.text, look.seeds.figures)))
