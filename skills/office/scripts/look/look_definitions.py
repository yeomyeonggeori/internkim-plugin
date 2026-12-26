from __future__ import annotations

from look.families import family_lines
from look.seeds import LOOK_SEEDS


def look_text() -> str:
    return "\n".join([
        "Families",
        *(f"  {line}" for line in family_lines()),
        "Fields of a look file",
        *(f"  {field.name}{'' if field.required else ' (optional)'}: {field.description} ({field.shape.label})" for field in LOOK_SEEDS.fields),
    ])


GUIDE_TOPICS = {"look": look_text}
