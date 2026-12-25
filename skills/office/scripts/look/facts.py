from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from core.office_routing import LOOK_FILE_NAME, LOOK_SUFFIX
from schemas.known_values import load_runtime_context


RECENT_LOOKS = 6
SUBJECT_CHARACTERS = 90
DECK_FOLDERS = "artifacts"
DOCUMENT_FOLDER = "documents"


@dataclass(frozen=True)
class RecentLook:
    subject: str
    accent: str
    display: str

    def line(self) -> str:
        return f'"{self.subject[:SUBJECT_CHARACTERS]}": accent {self.accent}, {self.display}'


def brand_color() -> str:
    from deck.deck_logo import read_logo

    context = load_runtime_context()
    logo_path = context.logo_path() if context else None
    logo = read_logo(logo_path) if logo_path else None
    return (logo.brand_color or "").lstrip("#").upper() if logo else ""


def brand_font() -> str:
    context = load_runtime_context()
    return context.brand_font() if context else ""


def recent_looks(beside: Path, excluded: Path | None = None) -> list[RecentLook]:
    found = [path for path in look_files(beside) if excluded is None or path != excluded]
    newest = sorted(found, key=lambda path: path.stat().st_mtime, reverse=True)[:RECENT_LOOKS]
    return [look for look in map(recent_look, newest) if look is not None]


def look_files(beside: Path) -> set[Path]:
    homes = {beside, *beside.parents[:3]}
    documents = {path for home in homes for folder in (home, home / DOCUMENT_FOLDER) if folder.is_dir() for path in folder.glob(f"*{LOOK_SUFFIX}")}
    decks = {path for home in homes if (home / DECK_FOLDERS).is_dir() for path in (home / DECK_FOLDERS).glob(f"*/{LOOK_FILE_NAME}")}
    return documents | decks


def recent_look(path: Path) -> RecentLook | None:
    try:
        written = json.loads(path.read_text(encoding="utf-8"))
        return RecentLook(str(written["subject"]), str(written["accent"]), str(written["display"]))
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return None
