from __future__ import annotations

from pathlib import Path

from look.common_looks import LOOK_COMMON, PAPER_VIVID
from look.families import family_lines
from look.requested_look import REQUESTED_FONT_UNAVAILABLE
from look.seeds import LOOK_ISSUE_KINDS, LOOK_SEEDS


def look_text() -> str:
    from look.facts import brand_color, brand_font, recent_looks

    brand = brand_color()
    font = brand_font()
    recent = recent_looks(Path.cwd())
    return "\n".join([
        "Families",
        *(f"  {line}" for line in family_lines()),
        f"Brand accent: {f'#{brand}, from the company logo' if brand else 'none known'}",
        *([f"Brand font: {font}, from the company profile; use it as display and text"] if font else []),
        "Recent looks, which a new subject does not repeat:" if recent else "Recent looks: none",
        *(f"  {look.line()}" for look in recent),
        "Fields of look.json, in the order to write them",
        *(f"  {field.name}{'' if field.required else ' (optional)'}: {field.description} ({field.shape.label})" for field in LOOK_SEEDS.fields),
    ])


GUIDE_TOPICS = {"look": look_text}
GUIDE_ISSUES = (("check", "look", (*LOOK_ISSUE_KINDS, LOOK_COMMON, PAPER_VIVID, REQUESTED_FONT_UNAVAILABLE)),)
