from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from core.office_result import INPUT_NOT_FOUND, Issue, OfficeFailure
from core.office_routing import LOOK_SUFFIX
from core.office_schema import Choice
from deck.deck_decisions import request_wordings
from host import script_host
from look.derive import Look
from look.facts import brand_color, recent_looks
from look.families import family_lines, reading_families
from look.plain import plain_look
from look.seeds import LOOK_SEEDS, read_seeds, seeds_of


CHOSEN = "chosen"
ATTEMPTS = 2
NOT_CHOSEN_HERE = ("figures", "shown")
ACCENT_SOURCE, ASKED_FOR = "accentSource", "request"
INSTRUCTIONS = (
    "Choose the look of a business file from its subject. You are given the request, the file's title and headings, the company's brand color when it has one, and the looks of this person's recent files. "
    "Settle the subject first and take every other value from it; each field holds its own value only. "
    "subject: three physical things a person at work in this subject's world touches or sees every day, a phrase each with its material or color, such as a tool, a surface, a uniform or a sign. Do not repeat the headings: a heading names a topic, and a topic has no color. "
    "paper, ink, accent, support: colors of those three things, as #RRGGBB. Paper is the lightest or the darkest of them: its hue is kept, and code sets it as pale or as deep as reading needs. Ink reads on paper at 7:1 and accent stands out from both. When a brand color is given, it is the accent, unless the request names a color for the file: then that color is. "
    "display, text: the name of one listed family each, by its character. "
    "contrast, corner, grouping, density: one of the listed words each, by what the file is used for. "
    "When the request names a color, a mood or a listed family, use it. Do not repeat a recent look unless the subject is the same. "
    "Do not choose a look because it is common for business files, such as white with a corporate blue or teal, or cream with terracotta; choose from the subject. "
    "Do not add any word about the file's content: you choose the look only, and nothing you write appears in the file."
)


@dataclass(frozen=True)
class FileSubject:
    title: str
    headings: tuple[str, ...]
    use: str = ""


def look_path_for(output_path: Path) -> Path:
    return output_path.with_name(output_path.stem + LOOK_SUFFIX)


def look_for(output_path: Path, subject: FileSubject, given: Path | None = None) -> Look:
    path = given or look_path_for(output_path)
    if path.is_file():
        return written_look(path)
    if given is not None:
        raise OfficeFailure(INPUT_NOT_FOUND.issue(f"{given}: no such look file", str(given)))
    return newly_chosen_look(path, subject)


def newly_chosen_look(path: Path, subject: FileSubject) -> Look:
    brand = brand_color()
    look = chosen_look(path, subject, brand)
    if look is None:
        return plain_look(brand)
    path.write_text(json.dumps(look.seeds.to_json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return look


def look_details(look: Look, output_path: Path, given: Path | None = None) -> dict[str, str]:
    path = given or look_path_for(output_path)
    return {"source": look.source, **({"path": str(path)} if path.is_file() else {})}


def written_look(path: Path) -> Look:
    seeds, issues = read_seeds(path)
    if seeds is None:
        raise OfficeFailure(*issues)
    return Look(seeds)


def chosen_look(path: Path, subject: FileSubject, brand: str) -> Look | None:
    problems: list[Issue] = []
    for _ in range(ATTEMPTS):
        try:
            answer = script_host.generate(prompt(path, subject, brand, problems), schema(), INSTRUCTIONS)
        except (script_host.HostFailure, script_host.HostUnavailable):
            return None
        seeds, problems = seeds_of(answered_look(answer.get("answer"), brand), path.name)
        if seeds is not None:
            return Look(seeds, CHOSEN)
    return None


def answered_look(answer: object, brand: str) -> object:
    if not isinstance(answer, dict) or not isinstance(answer.get("subject"), list):
        return answer
    seeds = {name: value for name, value in answer.items() if name != ACCENT_SOURCE}
    is_brand_accent = brand and answer.get(ACCENT_SOURCE) != ASKED_FOR
    return seeds | {"subject": "; ".join(map(str, answer["subject"]))} | ({"accent": f"#{brand}"} if is_brand_accent else {})


def prompt(path: Path, subject: FileSubject, brand: str, problems: list[Issue]) -> str:
    facts = {
        "request": request_wordings(),
        "title": subject.title,
        "headings": list(subject.headings),
        "use": subject.use or None,
        "brandColor": f"#{brand}" if brand else None,
        "families": family_lines(),
        "recentLooks": [look.line() for look in recent_looks(path.parent, path)],
    }
    refused = {"refused": [issue.message for issue in problems]} if problems else {}
    return json.dumps(facts | refused, ensure_ascii=False)


def schema() -> dict:
    fields = [field for field in LOOK_SEEDS.fields if field.name not in NOT_CHOSEN_HERE]
    choices = {field.name: list(field.shape.values) for field in fields if isinstance(field.shape, Choice)} | {"display": reading_families(), "text": reading_families()}
    properties = {field.name: {"type": "string", "description": field.description} | ({"enum": choices[field.name]} if field.name in choices else {}) for field in fields}
    properties[ACCENT_SOURCE] = {"type": "string", "enum": [ASKED_FOR, "brand", "subject"], "description": f"where the accent comes from: {ASKED_FOR} only when the request itself names a color for the file, brand when it is the given brand color, subject otherwise"}
    properties["subject"] = {"type": "array", "items": {"type": "string"}, "description": "three physical things of this subject's world, a phrase each"}
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
