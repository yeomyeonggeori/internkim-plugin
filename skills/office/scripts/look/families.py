from __future__ import annotations

from pathlib import Path

from core.office_result import WARNING, Issue, IssueKind
from fonts.registry import DECK, FAMILIES, MONOSPACE, BundledFamily, default_family, shipped_family
from look.derive import Look


FAMILY_CHARACTERS = {
    "Pretendard": "neutral, reads at any size; the usual text face",
    "Paperlogy": "wide and geometric, heavy at 800; loud titles and figures",
    "Freesentation": "narrow and upright; long Korean titles, signs, timetables",
    "A2Z": "round and open; friendly",
    "MaruBuri": "soft, sturdy serif; editorial, reads well in Latin",
    "NanumMyeongjo": "light, sharp serif; formal, literary",
    "D2Coding": "fixed width; figures, times and codes",
}
ONLY_WHEN_NAMED = "; only when the person names it, because a .docx or .pptx cannot carry it"
FONT_NOT_EMBEDDED = IssueKind("FONT_NOT_EMBEDDED", WARNING, "the file names a font it could not embed, so the recipient sees a substitute unless that font is installed", f"use {default_family(DECK).name}, or tell the recipient which font to install")


def offered_families() -> list[BundledFamily]:
    return [family for family in FAMILIES if family.name in FAMILY_CHARACTERS and family.is_carried_by_office]


def offered_names() -> list[str]:
    return [family.name for family in offered_families() if family.role != MONOSPACE]


def offered_lines() -> list[str]:
    return [family_line(family) for family in offered_families()]


def family_lines() -> list[str]:
    return [family_line(family) + ("" if family.is_carried_by_office else ONLY_WHEN_NAMED) for family in FAMILIES if family.name in FAMILY_CHARACTERS]


def family_line(family: BundledFamily) -> str:
    return f"{family.name} ({' '.join(str(face.weight) for face in family.faces)}): {FAMILY_CHARACTERS[family.name]}"


def embedding_issues(look: Look, output_path: Path) -> list[Issue]:
    named = dict.fromkeys(shipped_family(name) for name in (look.seeds.display, look.seeds.text, look.seeds.figures))
    left_out = [family.name for family in named if family is not None and not family.is_carried_by_office]
    return [FONT_NOT_EMBEDDED.issue(f"not embedded: {', '.join(left_out)}", str(output_path))] if left_out else []
