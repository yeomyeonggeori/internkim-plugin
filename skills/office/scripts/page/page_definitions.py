from __future__ import annotations

from dataclasses import replace

from core.design_rules import PAGE_RULE_KINDS, PAGE_RULES
from core.office_result import ERROR, WARNING, IssueKind
from core.page_sizes import DEFAULT_PAPER, PAPER_NAMES
from core.text_checks import PLACEHOLDER_LEFT, TEXT_CHECK_ISSUE_KINDS
from core.units import PIXELS_PER_POINT
from deck.deck_definitions import DRAWING_DISTORTED, ICON_LOW_CONTRAST, IMAGE_LOW_RESOLUTION, TEXT_COVERED, TEXT_LOW_CONTRAST
from deck.deck_kit import icon_names
from deck.page_checks import ICON_UNKNOWN, IMAGE_NOT_FOUND
from doc.doc_definitions import GLYPH_NOT_COVERED
from fonts.registry import FAMILIES, SANS_BODY, default_family
from look.requested_look import REQUESTED_FONT_UNAVAILABLE
from look.seeds import LOOK_ISSUE_KINDS
from pdf.pdf_definitions import TEXT_NOT_DRAWN
from powerpoint.definitions import IMAGE_DISTORTED
from render.renderer import LAYOUT_NOT_MAPPED, RENDER_FAILED, RENDERER_UNAVAILABLE, bundled_fonts


NO_PAGE_SECTIONS = IssueKind("NO_PAGE_SECTIONS", ERROR, "the HTML has no <section> directly in <body>, and each such section is one printed page", "wrap each page in one <section> directly in <body>, and give that section the page's padding, background and layout")
CONTENT_OUTSIDE_PAGES = IssueKind("CONTENT_OUTSIDE_PAGES", ERROR, "something in <body> lies outside every page's <section>, so it is not printed", "move it into the <section> of the page it belongs to, or delete it")
PAGE_SIZE_UNKNOWN = IssueKind("PAGE_SIZE_UNKNOWN", ERROR, "@page names a size the command does not know", f"write size as {', '.join(PAPER_NAMES)}, with landscape after it to turn the sheet, or as two lengths such as 100mm 210mm")
CSS_NOT_DRAWN = IssueKind("CSS_NOT_DRAWN", WARNING, "the page's CSS holds something the renderer cannot draw, so it was left out", "write it the way the message says, then look at the page image")
RESOURCE_NOT_LOADED = IssueKind("RESOURCE_NOT_LOADED", WARNING, "the page asks for a script, a stylesheet or a frame, and only what the file itself holds is drawn", "take the element out: name a font from office guide page, write the CSS in the page's own <style> and the content in its own HTML")

UNREADABLE_KINDS = {check.kind.code: replace(check.kind, severity=ERROR) for check in (TEXT_COVERED, TEXT_LOW_CONTRAST)}

SOURCE_ISSUE_KINDS = (NO_PAGE_SECTIONS, CONTENT_OUTSIDE_PAGES, PAGE_SIZE_UNKNOWN, RESOURCE_NOT_LOADED, IMAGE_NOT_FOUND, ICON_UNKNOWN, PLACEHOLDER_LEFT, GLYPH_NOT_COVERED, *TEXT_CHECK_ISSUE_KINDS, *LOOK_ISSUE_KINDS, REQUESTED_FONT_UNAVAILABLE)
DRAWN_ISSUE_KINDS = (CSS_NOT_DRAWN, *PAGE_RULE_KINDS.values(), *UNREADABLE_KINDS.values(), *(check.kind for check in (IMAGE_DISTORTED, IMAGE_LOW_RESOLUTION, DRAWING_DISTORTED, ICON_LOW_CONTRAST)), TEXT_NOT_DRAWN, LAYOUT_NOT_MAPPED, RENDERER_UNAVAILABLE, RENDER_FAILED)


def minimum_size(name: str) -> str:
    pixels = next(rule["threshold"][name] for rule in PAGE_RULES if rule["code"] == "TEXT_TOO_SMALL")
    return f"{pixels}px ({pixels / PIXELS_PER_POINT:g}pt)"


def page_lines() -> list[str]:
    return [
        "  the file is one HTML document with its CSS in <style>; each <section> directly in <body> is one printed page, drawn exactly the size of the sheet",
        f"  @page {{ size: ... }} names the sheet: {', '.join(PAPER_NAMES)}, with landscape after it to turn it, or two lengths; default {DEFAULT_PAPER.name} portrait",
        "  @media print rules apply and @media screen rules do not; box-sizing is border-box everywhere",
        "  the page's margin is the padding of its <section>",
        f"  body text, list items and table cells are {minimum_size('bodyMinimum')} or larger, captions and labels {minimum_size('captionMinimum')}",
        "  <img src> and url() take picture files beside the page; remote files, scripts and other stylesheets are not loaded",
    ]


def font_lines() -> list[str]:
    weights = {family.name: " ".join(str(font.weight) for font in bundled_fonts() if font.family == family.name) for family in FAMILIES}
    return [
        f"  {', '.join(f'{name} ({faces})' for name, faces in weights.items())}; a page that names none is set in {default_family(SANS_BODY).name}",
        "  another family is drawn with the shipped one of its kind, and the result's fonts says which",
    ]


def icon_lines() -> list[str]:
    return [
        '  <i data-icon="name"></i> becomes a line icon in the color of the text around it, as large as its font-size',
        f"  names: {', '.join(icon_names())}",
    ]


GUIDE_SECTIONS = (
    ("page", "Pages", page_lines),
    ("page", "Fonts", font_lines),
    ("page", "Icons", icon_lines),
)
GUIDE_ISSUES = (("create", "page", SOURCE_ISSUE_KINDS + DRAWN_ISSUE_KINDS),)
