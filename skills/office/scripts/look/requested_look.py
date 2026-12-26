from __future__ import annotations

import json
from pathlib import Path

from core.office_result import WARNING, Issue, IssueKind
from fonts.registry import DECK, SANS_BODY, default_family, register_runtime_family, shipped_family
from look.derive import Look
from look.seeds import FAMILY_FIELDS, Seeds, read_seeds, seeds_of


REQUESTED_FONT_UNAVAILABLE = IssueKind("REQUESTED_FONT_UNAVAILABLE", WARNING, "a font the look names could not be used, so a shipped one stands in for it", "tell the person which font was not available and what was tried, and offer to build the same file again when they attach the font file")
STAND_IN_ROLES = {"text": SANS_BODY}


def read_requested_look(path: Path) -> tuple[Look | None, list[Issue]]:
    missing = {name: note for name in requested_families(path) if (note := missing_note(name))}
    seeds, issues = read_seeds(path, requested_families(path))
    if seeds is None:
        return None, issues
    warnings = [REQUESTED_FONT_UNAVAILABLE.issue(note, path.name) for note in missing.values()]
    return Look(with_stand_ins(seeds, tuple(missing), path.name)), warnings


def requested_families(path: Path) -> tuple[str, ...]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return ()
    named = [document.get(field) for field in FAMILY_FIELDS] if isinstance(document, dict) else []
    return tuple(dict.fromkeys(name.strip() for name in named if isinstance(name, str) and name.strip() and shipped_family(name) is None))


def missing_note(name: str) -> str | None:
    from fonts.requested import resolve_requested_font
    from schemas.known_values import load_runtime_context

    context = load_runtime_context()
    resolution = resolve_requested_font(name, context.font_paths() if context else [])
    if resolution.font is None:
        return resolution.note
    register_runtime_family(resolution.font.family)
    return None


def with_stand_ins(seeds: Seeds, missing: tuple[str, ...], name: str) -> Seeds:
    stand_ins = {field: default_family(STAND_IN_ROLES.get(field, DECK)).name for field in FAMILY_FIELDS if getattr(seeds, field) in missing}
    if not stand_ins:
        return seeds
    kept = tuple(getattr(seeds, field) for field in FAMILY_FIELDS if field not in stand_ins)
    settled, _ = seeds_of(seeds.to_json() | stand_ins, name, kept)
    return settled
