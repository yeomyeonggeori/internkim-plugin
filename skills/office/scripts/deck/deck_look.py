from __future__ import annotations

from dataclasses import dataclass, replace
import json
from pathlib import Path

from core.office_result import Issue
from core.office_routing import LOOK_FILE_NAME
from deck.company_template.kept_file import kept_template
from deck.company_template.template import Template
from deck.page_frame import FRAME_WITHOUT_A_FOOT, OWN_FRAME, PageFrame
from deck.showing import USES, asked_showing, keep_showing, kept_showing
from look.choose import FileSubject, newly_chosen_look
from look.derive import TITLE_WEIGHT, Look, SlideSizes, even
from look.facts import brand_font
from look.plain import PLAIN
from look.requested_look import read_requested_look
from look.seeds import FROM_AFAR, IN_A_ROOM, ON_A_LOOP


STRONG_WEIGHT = 600
SMALLEST_TITLE_TO_SIZE_BY = 44
FROM_THE_TEMPLATE = "template"


@dataclass(frozen=True)
class DeckLook(Look):
    template: Template | None = None

    @property
    def runs_by_itself(self) -> bool:
        return self.shown == ON_A_LOOP

    @property
    def is_read_from_afar(self) -> bool:
        return self.shown in (FROM_AFAR, ON_A_LOOP)

    @property
    def frame(self) -> PageFrame:
        if self.template:
            return self.template.frame
        return FRAME_WITHOUT_A_FOOT if self.is_read_from_afar else OWN_FRAME

    @property
    def slide_sizes(self) -> SlideSizes:
        sizes = super().slide_sizes
        return replace(sizes, title=max(SMALLEST_TITLE_TO_SIZE_BY, even(self.template.page.title.size))) if self.template else sizes

    @property
    def strong_weight(self) -> int:
        return TITLE_WEIGHT if self.template else STRONG_WEIGHT

    @property
    def display_weight(self) -> int:
        return TITLE_WEIGHT if self.template else super().display_weight

    @property
    def page_declarations(self) -> dict[str, str]:
        return self.frame.declarations | {"strong-weight": str(self.strong_weight)}


def deck_look(directory: Path, document: dict, may_ask: bool) -> tuple[DeckLook | None, list[Issue]]:
    path, template_path = directory / LOOK_FILE_NAME, kept_template(directory)
    kept = kept_showing(path)
    shown = kept or (asked_showing() if may_ask or not path.is_file() else "")
    look, issues = template_look(template_path, document) if template_path else own_look(path, document, shown or IN_A_ROOM)
    if look is None:
        return None, issues
    if shown and not kept and look.source != PLAIN:
        keep_showing(path, look.seeds.to_json(), shown)
    return replace(look, seeds=replace(look.seeds, shown=shown or IN_A_ROOM)), issues


def as_deck_look(look: Look) -> DeckLook:
    return DeckLook(look.seeds, look.source)


def template_look(path: Path, document: dict) -> tuple[DeckLook | None, list[Issue]]:
    from deck.company_template.reading import read_template

    template, issues = read_template(path, document["pages"][0]["title"])
    return template and DeckLook(template.seeds, FROM_THE_TEMPLATE, template), issues


def own_look(path: Path, document: dict, shown: str) -> tuple[DeckLook | None, list[Issue]]:
    if not path.is_file():
        chosen = newly_chosen_look(path, deck_subject(document, shown))
        if not path.is_file():
            return as_deck_look(chosen), []
        set_in_the_brand_font(path)
    look, issues = read_requested_look(path)
    return look and as_deck_look(look), issues


def set_in_the_brand_font(path: Path) -> None:
    font = brand_font()
    if font:
        seeds = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(seeds | {"display": font, "text": font}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def deck_subject(document: dict, shown: str) -> FileSubject:
    cover, *pages = (page["title"] for page in document["pages"])
    return FileSubject(cover, tuple(pages), USES[shown])


def look_families(look: Look) -> list[str]:
    return list(dict.fromkeys((look.seeds.display, look.seeds.text, look.seeds.figures)))
