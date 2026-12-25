from __future__ import annotations

import pathlib

from deck.compose.styles import composer_styles
from deck.deck_kit import inject_deck_kit, kit_script_element
from deck.deck_look import look_families
from deck.deck_photos import focus_photos
from deck.deck_preparation import kit_additions, prepare_deck
from deck.resource_inlining import VENDORED_FONTS_MARKER, inject_vendored_paperlogy_fallback, inline_local_fonts, inline_local_images
from deck.slide_source import SPEAKER_NOTES_CLASS
from deck.slide_viewer import SLIDE_VIEWER_MARKER, inject_screen_slide_viewer
from fonts.digit_sides import digit_script
from look.derive import Look


SPEAKER_NOTES_HIDDEN_STYLE = f"section .{SPEAKER_NOTES_CLASS} {{ display: none !important; }}"
EXCLUDED_STYLES = f"style[{SLIDE_VIEWER_MARKER}], style[{VENDORED_FONTS_MARKER}]"


def deck_html_text(source_path: pathlib.Path, look: Look) -> str:
    return inject_screen_slide_viewer(composed_html(source_path.read_text(encoding="utf-8"), source_path, look))


def composed_html(source_text: str, source_path: pathlib.Path, look: Look) -> str:
    additions = kit_additions(prepare_deck(), composer_styles(look)) + kit_script_element(digit_script(tuple(look_families(look))))
    source_text = inject_vendored_paperlogy_fallback(inject_deck_kit(source_text, additions))
    source_text = inline_local_images(focus_photos(source_text, source_path.parent), source_path.parent)
    return inline_local_fonts(source_text, source_path.parent)
