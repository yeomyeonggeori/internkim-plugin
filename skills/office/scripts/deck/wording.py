from __future__ import annotations

import re


WORD_PATTERN = re.compile(r"\w+(?:[.,]\d+)*")
STEM_LENGTH_MINIMUM = 2
ENDING_LENGTH_MAXIMUM = 2


def words_of(text: str) -> list[str]:
    return [word.casefold() for word in WORD_PATTERN.findall(text)]


def is_same_word(first: str, second: str) -> bool:
    if first == second:
        return True
    if first.isascii() or second.isascii():
        return False
    shared = next((index for index, (left, right) in enumerate(zip(first, second)) if left != right), min(len(first), len(second)))
    return shared >= STEM_LENGTH_MINIMUM and max(len(first), len(second)) - shared <= ENDING_LENGTH_MAXIMUM


def said_share(text: str, elsewhere: list[str]) -> float:
    words, said = words_of(text), [word for other in elsewhere for word in words_of(other)]
    return sum(any(is_same_word(word, other) for other in said) for word in words) / len(words) if words else 0
