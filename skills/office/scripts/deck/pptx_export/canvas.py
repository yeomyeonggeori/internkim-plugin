from __future__ import annotations

from deck.deck_kit import slide_size


PRESENTATION_WIDTH_EMU = 12192000
PRESENTATION_HEIGHT_EMU = PRESENTATION_WIDTH_EMU * slide_size()[1] // slide_size()[0]


def xml_document(body: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + body
