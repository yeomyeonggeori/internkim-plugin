from __future__ import annotations

from dataclasses import dataclass

from charts.numbers import chart_number
from deck.chart_data import with_unit


PARTS_MINIMUM = 2
PARTS_MAXIMUM = 9


@dataclass(frozen=True)
class Position:
    label: str
    at: str

    def to_json(self) -> dict:
        return {"label": self.label, "at": self.at}


@dataclass(frozen=True)
class OutlineDrawing:
    shows: str
    labels: tuple[str, ...] = ()
    links: tuple[tuple[str, ...], ...] = ()
    positions: tuple[Position, ...] = ()
    unit: str = ""
    accent: str = ""

    @property
    def is_drawn_by_the_build(self) -> bool:
        return bool(self.links or self.positions)

    @property
    def parts(self) -> tuple[str, ...]:
        return self.labels or tuple(dict.fromkeys(name for link in self.links for name in link)) or tuple(position.label for position in self.positions)

    def texts(self) -> tuple[str, ...]:
        return (self.shows, *self.parts, *(with_unit(position.at, self.unit) for position in self.positions))

    def to_json(self) -> dict:
        kept = {"labels": list(self.labels), "links": [list(link) for link in self.links], "positions": [position.to_json() for position in self.positions], "unit": self.unit, "accent": self.accent}
        return {"shows": self.shows} | {name: value for name, value in kept.items() if value}


def text_of(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def texts_of(value: object) -> tuple[str, ...]:
    entries = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return tuple(text for text in (text_of(entry) for entry in entries) if text)


def written_number(value: object) -> str:
    return str(value).strip() if isinstance(value, (int, float, str)) and not isinstance(value, bool) else ""


def listed(value: object) -> list:
    return value if isinstance(value, list) else []


def outline_drawing(entry: object) -> OutlineDrawing | None:
    if not isinstance(entry, dict):
        return None
    positions = tuple(Position(text_of(fields.get("label")), written_number(fields.get("at"))) for fields in listed(entry.get("positions")) if isinstance(fields, dict))
    links = tuple(texts_of(link) for link in listed(entry.get("links")))
    return OutlineDrawing(text_of(entry.get("shows")), texts_of(entry.get("labels")), links, positions, text_of(entry.get("unit")), text_of(entry.get("accent")))


def drawing_problems(drawing: OutlineDrawing) -> list[str]:
    forms = [name for name in ("links", "positions", "labels") if getattr(drawing, name)]
    parts = drawing.parts
    problems = {
        'does not say what it "shows"': not drawing.shows,
        f"names {len(parts)} parts; {PARTS_MINIMUM} to {PARTS_MAXIMUM} can be read, and a picture with nothing to name is an ornament": not PARTS_MINIMUM <= len(parts) <= PARTS_MAXIMUM,
        f"gives {' and '.join(forms)}; it takes one of them": len(forms) > 1,
        'has a link that is not ["from", "to"] with two different names': any(len(set(link)) != 2 or len(link) != 2 for link in drawing.links),
        'has a position without a "label", or whose "at" is not a number': any(not position.label or chart_number(position.at) is None for position in drawing.positions),
        "puts every position at the same place": len(drawing.positions) > 1 and len({chart_number(position.at) for position in drawing.positions}) == 1,
        f'has the accent "{drawing.accent}", which is none of its parts': bool(drawing.accent) and drawing.accent not in parts,
    }
    return [problem for problem, is_found in problems.items() if is_found]
