from __future__ import annotations

import re

from core.figure_phrase import CONTINUED_NUMBER, CURRENCY, DIGITS
from core.text_script import NO_BREAK_SPACE
from schemas.text_blanks import display_width


KEPT_WIDTH_MAXIMUM = 24
WORD = r"[^\W\d_]+"
UNIT = rf"(?:{WORD}|[%‰°])"
DAY, YEAR = r"\d{1,2}(?!\w|[.,:]\d)", r"\d{4}(?!\w)"
DATES = (rf"{DAY} {WORD} {YEAR}", rf"{WORD} {DAY}, {YEAR}", rf"[^\W_]+ {YEAR}", rf"\d+{WORD}(?: \d+{WORD})+")
NUMBERED_WORD = rf"{WORD} {DAY}(?! {WORD} {YEAR})(?: {UNIT})?"
NUMBER_WITH_UNIT = rf"(?=\S){CURRENCY}\s?{DIGITS}{CONTINUED_NUMBER}[조억만천]*(?: {UNIT})?"
ABBREVIATED_TITLE = rf"[^\W\d_]{{1,4}}\. {WORD}"
KEPT = re.compile(rf"(?<![\w.,])(?:{'|'.join((*DATES, NUMBERED_WORD, NUMBER_WITH_UNIT, ABBREVIATED_TITLE))})")


def unbroken(text: str, stated_values: tuple[str, ...] = ()) -> str:
    for value in stated_values:
        text = text.replace(value, joined(value))
    return KEPT.sub(lambda match: joined(match[0]), text)


def joined(text: str) -> str:
    return text.replace(" ", NO_BREAK_SPACE) if display_width(text) <= KEPT_WIDTH_MAXIMUM else text
