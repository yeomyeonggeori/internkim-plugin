from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from pdf.place import Place
from pdf.set_texts import SetText


CLEARLY_LARGER = 1.1
CLEARLY_FAINTER = 0.1
SAME_EDGE = 0.01
TEXT_LENGTH = 40


@dataclass(frozen=True)
class Overtaken:
    text: str
    by: str
    place: Place

    def told(self) -> str:
        return f'"{self.by[:TEXT_LENGTH]}" is now set larger than "{self.text[:TEXT_LENGTH]}", which it was not before'


def overtaken_texts(before: list[SetText], after: list[SetText], ground: float) -> list[Overtaken]:
    earlier = sizes_by_text(before)
    kept = [text for text in after if text.letters in earlier]
    return list(one_per_change([*fallen_texts(kept, earlier), *louder_companions(kept, earlier, ground)]))


def sizes_by_text(texts: list[SetText]) -> dict[str, float]:
    sizes = {}
    for text in texts:
        sizes.setdefault(text.letters, set()).add(text.size)
    return {letters: found.pop() for letters, found in sizes.items() if len(found) == 1}


def fallen_texts(texts: list[SetText], earlier: dict[str, float]) -> Iterator[tuple[SetText, SetText]]:
    for text in texts:
        overtakers = [other for other in texts if earlier[text.letters] >= earlier[other.letters] * CLEARLY_LARGER and other.size >= text.size * CLEARLY_LARGER]
        if overtakers and earlier[text.letters] >= text.size * CLEARLY_LARGER:
            yield text, max(overtakers, key=lambda other: other.size)


def louder_companions(texts: list[SetText], earlier: dict[str, float], ground: float) -> Iterator[tuple[SetText, SetText]]:
    for text in texts:
        for other in texts:
            if stands_under(other, text) and is_fainter(other, text, ground) and earlier[other.letters] <= earlier[text.letters] and other.size >= text.size * CLEARLY_LARGER:
                yield text, other


def stands_under(lower: SetText, upper: SetText) -> bool:
    gap = lower.place.top - upper.place.bottom
    return abs(lower.place.left - upper.place.left) <= SAME_EDGE and -upper.place.height / 2 <= gap <= upper.place.height


def is_fainter(text: SetText, other: SetText, ground: float) -> bool:
    return abs(text.lightness - ground) + CLEARLY_FAINTER <= abs(other.lightness - ground)


def one_per_change(pairs: list[tuple[SetText, SetText]]) -> Iterator[Overtaken]:
    seen = set()
    for text, other in pairs:
        changes = {(text.size, other.size), other.letters}
        if not changes & seen:
            seen |= changes
            yield Overtaken(text.text, other.text, text.place)
