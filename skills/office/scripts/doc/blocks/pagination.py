from __future__ import annotations

import html
from pathlib import Path
import re

import pypdfium2

from balance.measure import TEXT_OBJECT, Body, placed_objects
from doc.blocks.composition import Section, introduces
from doc.blocks.html import inline_html


MAXIMUM_PAGINATION_PASSES = 12
MARKUP_TAG = re.compile(r"<[^>]+>")
WHITESPACE = re.compile(r"\s+")
DRAWN_BELOW = "\n"


def stranded_block(pdf_path: Path, blocks: list, body: Body, blocks_on_new_page: frozenset[int]) -> int | None:
    sections = [(index, compact(block.number + plain_text(block.text))) for index, block in enumerate(blocks) if isinstance(block, Section)]
    sections = [(index, text) for index, text in sections if text]
    cursor = 0
    page_texts = body_texts(pdf_path, body)
    for page_text, next_page_text in zip(page_texts, page_texts[1:]):
        cursor, position = sections_on_page(page_text, sections, cursor)
        current = sections[cursor - 1][0] if cursor else -1
        following = sections[cursor][0] if cursor < len(sections) else len(blocks)
        start = page_foot_start(blocks, current, following, page_text[position:], next_page_text, is_section_on_page=position > 0)
        if start is not None and start not in blocks_on_new_page:
            return start
    return None


def sections_on_page(page_text: str, sections: list[tuple[int, str]], cursor: int) -> tuple[int, int]:
    position = 0
    while cursor < len(sections):
        found = page_text.find(sections[cursor][1], position)
        if found < 0:
            break
        position = found + len(sections[cursor][1])
        cursor += 1
    return cursor, position


def page_foot_start(blocks: list, section: int, following: int, text_below: str, next_page_text: str, is_section_on_page: bool) -> int | None:
    if is_section_on_page and not text_below:
        return section_run_start(blocks, section)
    introductions = [(index, compact(plain_text(blocks[index].text))) for index in range(section + 1, following) if introduces(blocks, index)]
    stranded = next(((index, text) for index, text in introductions if text and text_below.endswith(text) and text not in next_page_text), None)
    if stranded is None:
        return None
    index, text = stranded
    return section_run_start(blocks, section) if is_section_on_page and text_below == text else index


def section_run_start(blocks: list, index: int) -> int:
    while index > 0 and isinstance(blocks[index - 1], Section):
        index -= 1
    return index


def body_texts(pdf_path: Path, body: Body) -> list[str]:
    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return [compact(body_text(page, body)) + (DRAWN_BELOW if draws_below_its_text(page, body) else "") for page in document]
    finally:
        document.close()


def draws_below_its_text(page, body: Body) -> bool:
    lowest = {True: 0.0, False: 0.0}
    for kind, _, bottom in placed_objects(page):
        if bottom <= body.bottom:
            lowest[kind == TEXT_OBJECT] = max(lowest[kind == TEXT_OBJECT], bottom)
    return lowest[False] > lowest[True]


def body_text(page, body: Body) -> str:
    width, height = page.get_size()
    return page.get_textpage().get_text_bounded(left=0, bottom=height - body.bottom, right=width, top=height - body.top)


def plain_text(markdown_text: str) -> str:
    return html.unescape(MARKUP_TAG.sub("", inline_html(markdown_text)))


def compact(text: str) -> str:
    return WHITESPACE.sub("", text)
