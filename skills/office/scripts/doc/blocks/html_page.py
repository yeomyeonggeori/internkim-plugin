from __future__ import annotations

import base64
import html
from pathlib import Path

from doc.blocks.design import Design
from doc.blocks.html import document_css, document_html, embedded_image
from doc.blocks.pdf import look_fonts, markdown_source_text
from fonts.docx_embedding import PRINTABLE_ASCII, subset_data
from render.renderer import FontFile


SCREEN_CSS = """body { margin: 0; background: #FFFFFF; }
.document { box-sizing: border-box; max-width: calc(var(--page-text) + 48px); margin: 0 auto; padding: 48px 24px; }
.document img { max-width: 100%; height: auto; }
.document svg { max-width: 100%; height: auto; }"""


def html_page(blocks: list, design: Design, title: str, source_directory: Path) -> str:
    body = document_html([embedded_image(block, source_directory) for block in blocks], design)
    css = "\n".join([*font_faces(blocks, design), document_css(design), f":root {{ --page-text: {design.page.text_width:g}mm; }}", SCREEN_CSS])
    return (
        f'<!doctype html>\n<html lang="{design.language}">\n<head>\n<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{html.escape(title)}</title>\n'
        f"<style>\n{css}\n</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n"
    )


def font_faces(blocks: list, design: Design) -> list[str]:
    characters = "".join(sorted(set(PRINTABLE_ASCII + markdown_source_text(blocks))))
    named = {design.look.seeds.text, design.look.seeds.display, design.look.seeds.figures}
    return [font_face(font, characters) for font in look_fonts(design) if font.family in named]


def font_face(font: FontFile, characters: str) -> str:
    data = base64.b64encode(subset_data(font.path, characters, "woff2")).decode("ascii")
    return f"@font-face {{ font-family: '{font.family}'; font-weight: {font.weight}; src: url(data:font/woff2;base64,{data}) format('woff2'); }}"
