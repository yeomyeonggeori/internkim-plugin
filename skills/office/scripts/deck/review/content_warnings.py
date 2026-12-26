from __future__ import annotations

import re

from core.office_result import Issue
from deck.deck_definitions import EMOJI_ICON


EMOJI_PATTERN = re.compile("[\U0001F000-\U0001FAFF✅❌❎❗❓⭐⚠⌚⏰️]")


def content_warnings(slide_texts: list[dict[str, object]]) -> list[Issue]:
    emoji = [str(text["index"]) for text in slide_texts if EMOJI_PATTERN.search(str(text["expectedVisibleText"]))]
    return [EMOJI_ICON.issue(f"slide {', '.join(emoji)} uses emoji glyphs", "deck")] if emoji else []
