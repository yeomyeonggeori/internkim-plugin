from __future__ import annotations

from fonts.registry import FAMILIES, MONOSPACE


FAMILY_CHARACTERS = {
    "Pretendard": "neutral, reads at any size; the usual text face",
    "Paperlogy": "wide and geometric, heavy at 800; loud titles and figures",
    "Freesentation": "narrow and upright; long Korean titles, signs, timetables",
    "A2Z": "round and open; friendly",
    "MaruBuri": "soft, sturdy serif; editorial, reads well in Latin",
    "NanumMyeongjo": "light, sharp serif; formal, literary",
    "D2Coding": "fixed width; figures, times and codes",
}


def display_families() -> list[str]:
    return [family.name for family in FAMILIES if family.name in FAMILY_CHARACTERS]


def text_families() -> list[str]:
    return [family.name for family in FAMILIES if family.name in FAMILY_CHARACTERS and family.role != MONOSPACE]


def family_lines() -> list[str]:
    return [f"{family.name} ({' '.join(str(face.weight) for face in family.faces)}): {FAMILY_CHARACTERS[family.name]}" for family in FAMILIES if family.name in FAMILY_CHARACTERS]
