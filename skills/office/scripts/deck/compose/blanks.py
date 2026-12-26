from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re

from charts.numbers import chart_number
from core.figure_phrase import figure_phrase
from core.office_routing import OUTLINE_FILE_NAME
from deck.compose.claims import PLACE_NAMES, outline_claims, page_index, place_names
from deck.compose.forms import FORMS, named_forms, written
from deck.compose.outline import read_outline
from schemas.blank_paths import WITHDRAWN, WITHDRAWN_SLIDE, blanked, withdrawn_marked


CHART_VALUE_PATH = re.compile(r"^pages\[\d+\]\.chart\.series\[\d+\]\.values\[\d+\]$")


@dataclass(frozen=True)
class BlankedOutline:
    document: dict
    removed: frozenset[int] = field(default_factory=frozenset)

    def path_after(self, path: str) -> str | None:
        index = page_index(path)
        if index is None:
            return path
        if index in self.removed:
            return None
        shift = sum(gone < index for gone in self.removed)
        return f"pages[{index - shift}]" + path[len(f"pages[{index}]"):]

    def place_after(self, at: str, path: str) -> str:
        index = page_index(path)
        moved = page_index(self.path_after(path) or "")
        if index is None or moved is None or index == moved:
            return at
        for names in PLACE_NAMES.values():
            opening = f"{names['slide']} {index + 1}"
            if at.startswith(f"{opening} "):
                return f"{names['slide']} {moved + 1}{at[len(opening):]}"
        return at


def replaced_value(path: str, text: str) -> str | float | None:
    if not CHART_VALUE_PATH.match(path):
        return text
    amount = figure_phrase(text).amount
    return None if amount is None else float(amount)


def without_empty_parts(page: dict) -> dict:
    kept = {name: value for name, value in page.items() if name not in FORMS}
    for form in named_forms(page):
        body = KEPT_PARTS[form](page[form])
        if body:
            kept[form] = body
    return kept


def kept_chart(chart: dict) -> dict | None:
    places = [place for place in range(len(chart["labels"])) if all(chart_number(written(series["values"][place])) is not None for series in chart["series"])]
    if len(places) == len(chart["labels"]):
        return chart
    if not places:
        return None
    series = [entry | {"values": [entry["values"][place] for place in places]} for entry in chart["series"]]
    labels = [chart["labels"][place] for place in places]
    kept = chart | {"labels": labels, "series": series}
    return kept if chart.get("highlight") in (None, *labels) else {name: value for name, value in kept.items() if name != "highlight"}


def kept_table(table: dict) -> dict:
    rows = [[cell if cell is not None else "" for cell in row] for row in table["rows"]]
    total = [cell if cell is not None else "" for cell in table.get("total") or ()]
    return table | {"rows": rows} | ({"total": total} if total else {})


def kept_drawing(drawing: dict) -> dict | None:
    links = [link for link in drawing.get("links") or () if link]
    positions = [position for position in drawing.get("positions") or () if position.get("at") is not None]
    layers = kept_layers(drawing.get("layers") or [])
    kept = drawing | {name: parts for name, parts in (("links", links), ("positions", positions), ("layers", layers)) if parts}
    return kept if links or len(positions) > 1 or len(layers) > 1 else None


def kept_layers(layers: list[dict]) -> list[dict]:
    named = with_heads(layers)
    if all(layer.get("size") not in (None, "") for layer in named):
        return named
    return [{name: value for name, value in layer.items() if name != "size"} for layer in named]


def with_heads(items: list[dict]) -> list[dict]:
    return [item for item in items if item.get("head")]


KEPT_PARTS = {
    "points": with_heads,
    "steps": with_heads,
    "asks": with_heads,
    "figures": lambda figures: [figure for figure in figures if figure.get("value")],
    "table": kept_table,
    "chart": kept_chart,
    "drawing": kept_drawing,
}


def is_emptied(page: dict, original: dict) -> bool:
    return bool(named_forms(original)) and not named_forms(page) and not page.get("lead")


def blanked_outline(document: dict, paths: list[str], replacements: dict[str, str]) -> BlankedOutline:
    values = blanked(document, paths, {path: replaced_value(path, text) for path, text in replacements.items()})
    pages, removed = [], set()
    for index, (page, original) in enumerate(zip(values["pages"], document["pages"])):
        kept = without_empty_parts(page)
        if index and is_emptied(kept, original):
            removed.add(index)
            continue
        pages.append(kept | {"title": kept.get("title") or (original["title"] if index == 0 else "")})
    return BlankedOutline(document | {"pages": pages}, frozenset(removed))


def removed_pages(document: dict, blanking: BlankedOutline) -> list[dict]:
    names = place_names(document)
    return [{"field": f"pages[{index}]", "label": f"{names['slide']} \"{document['pages'][index]['title']}\"", WITHDRAWN: WITHDRAWN_SLIDE} for index in sorted(blanking.removed)]


def moved_blanks(blanks: list[dict], blanking: BlankedOutline) -> list[dict]:
    moved = []
    for blank in blanks:
        path = blanking.path_after(blank["field"]) if blank.get(WITHDRAWN) != WITHDRAWN_SLIDE else blank["field"]
        if path is not None:
            moved.append(blank | {"field": path, "label": blanking.place_after(blank["label"], blank["field"]) if path != blank["field"] else blank["label"]})
    return moved


def remade_blanks(directory: Path, paths: list[str], replacements: dict[str, str], held: list[dict]) -> list[dict]:
    outline_path = directory / OUTLINE_FILE_NAME
    document, _ = read_outline(outline_path)
    if document is None or not (paths or replacements):
        return held
    blanking = blanked_outline(document, paths, replacements)
    outline_path.write_text(json.dumps(blanking.document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    made = moved_blanks(withdrawn_marked([], outline_claims(document), paths, []), blanking) + removed_pages(document, blanking)
    fields = {blank["field"] for blank in made}
    return made + [blank for blank in moved_blanks(held, blanking) if blank["field"] not in fields]


def pages_a_blanking_removes(directory: Path, paths: list[str]) -> list[dict]:
    document, _ = read_outline(directory / OUTLINE_FILE_NAME)
    return removed_pages(document, blanked_outline(document, paths, {})) if document else []
