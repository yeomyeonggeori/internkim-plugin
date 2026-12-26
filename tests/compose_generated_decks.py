from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path
import sys
import tempfile

from generated_outlines import OutlineWriter
import company_template_fixture
from company_template_fixture import company_template

from deck.compose.composer import composed_deck  # noqa: E402
from deck.compose.measure import ROUNDING  # noqa: E402
from deck.compose.outline import checked_outline  # noqa: E402
from deck.deck_look import DeckLook, template_look  # noqa: E402


REPEATED_BY_CHANCE = ("SAID_TWICE",)


def template_deck_look(size_name: str) -> DeckLook:
    with tempfile.TemporaryDirectory() as directory:
        path = company_template(Path(directory) / "company.pptx", getattr(company_template_fixture, size_name))
        look, issues = template_look(path, {"pages": [{"title": "회관 겨울 일정"}]})
    assert look is not None, issues
    return look


def composed_faults(seed: int, look: DeckLook | None = None) -> tuple[list[str], Counter]:
    writer = OutlineWriter(seed)
    outline, refusals = checked_outline(writer.outline(), set(), None)
    look = look or writer.look()
    faults = [f"seed {seed}: {issue.kind.code} {issue.message}" for issue in refusals if issue.kind.code not in REPEATED_BY_CHANCE]
    deck, issues = composed_deck(outline, look, Path.cwd())
    if deck is None:
        refused = {int(issue.location.split()[1]) for issue in issues}
        faults += [f"seed {seed}: {issue.kind.code} {issue.message}" for issue in issues if issue.kind.code != "PAGE_TOO_FULL"]
        counted = Counter(outline.pages[number - 1].form or "words" for number in refused)
        kept = replace(outline, pages=tuple(page for number, page in enumerate(outline.pages, start=1) if number not in refused))
        deck, issues = composed_deck(kept, look, Path.cwd())
    else:
        counted = Counter()
    faults += [f"seed {seed}: {issue.kind.code} {issue.message}" for issue in issues]
    if deck is not None:
        faults += [f"seed {seed}: page {number} is wider than the page" for number, page in enumerate(deck.measured, start=1) if page.right > page.frame.right + ROUNDING]
        faults += [f'seed {seed}: "{box.text}" is {box.size:g} px' for page in deck.measured for box in page.boxes if box.text and box.size < 20]
    return faults, counted


def main() -> int:
    page_count, pages_in_a_deck = int(sys.argv[1]) if len(sys.argv) > 1 else 300, 9
    first = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
    look = template_deck_look(sys.argv[3]) if len(sys.argv) > 3 else None
    too_full: Counter = Counter()
    faults: list[str] = []
    for seed in range(first, first + -(-page_count // pages_in_a_deck)):
        found, counted = composed_faults(seed, look)
        faults += found
        too_full += counted
        print("\n".join(found) or f"seed {seed} clean", dict(counted), flush=True)
    print(f"{len(faults)} faults; too full: {dict(too_full)} of about {page_count} pages")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
