from __future__ import annotations

from deck.page_frame import OWN_FRAME, PAGE_HEIGHT


PRESENTATION_WIDTH_EMU = 12192000
PRESENTATION_HEIGHT_EMU = PRESENTATION_WIDTH_EMU * PAGE_HEIGHT // OWN_FRAME.width


def xml_document(body: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + body
