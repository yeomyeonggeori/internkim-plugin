from __future__ import annotations


HANGUL_RANGES = ((0x1100, 0x11FF), (0x3130, 0x318F), (0xAC00, 0xD7AF))
NO_BREAK_SPACE = "\N{NO-BREAK SPACE}"
EAST_ASIAN_LANGUAGES = ("ko", "ja", "zh")
HANDLE_MARKS = "@_"
EAST_ASIAN_SHARE = 0.2
EAST_ASIAN_RANGES = ((0x1100, 0x11FF), (0x2E80, 0x9FFF), (0xAC00, 0xD7AF), (0xF900, 0xFAFF), (0xFF00, 0xFFEF))


def in_ranges(character: str, ranges: tuple[tuple[int, int], ...]) -> bool:
    code = ord(character)
    return any(low <= code <= high for low, high in ranges)


def is_hangul(character: str) -> bool:
    return in_ranges(character, HANGUL_RANGES)


def is_east_asian(character: str) -> bool:
    return in_ranges(character, EAST_ASIAN_RANGES)


def is_east_asian_text(text: str) -> bool:
    letters = [character for character in text if character.isalpha()]
    return not letters or sum(map(is_east_asian, letters)) >= len(letters) * EAST_ASIAN_SHARE


def spaces_beside_figures(text: str) -> int:
    return sum(1 for one, other in zip(text, text[1:]) if is_east_asian(one) and other.isascii() and other.isalnum() or is_east_asian(other) and one.isascii() and one.isalnum())


def is_ideograph(character: str) -> bool:
    return is_east_asian(character) and not is_hangul(character)


def has_hangul(text: str) -> bool:
    return any(is_hangul(character) for character in text)


def has_east_asian(text: str) -> bool:
    return any(is_east_asian(character) for character in text)


def reads_as_a_name(name: str, language: str) -> bool:
    if not name.strip() or any(character.isdigit() or character in HANDLE_MARKS for character in name):
        return False
    return language in EAST_ASIAN_LANGUAGES if has_east_asian(name) else len(name.split()) > 1


def is_breaking_space(text: str) -> bool:
    return text.isspace() and NO_BREAK_SPACE not in text


def with_plain_spaces(text: str) -> str:
    return text.replace(NO_BREAK_SPACE, " ")


def hangul_count(text: str) -> int:
    return sum(1 for character in text if is_hangul(character))
