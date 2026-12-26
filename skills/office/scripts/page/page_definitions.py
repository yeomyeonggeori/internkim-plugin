from __future__ import annotations

from dataclasses import replace

from core.design_rules import DESIGN_RULE_KINDS, DESIGN_RULES
from core.office_result import ERROR, WARNING, IssueKind
from core.page_sizes import DEFAULT_PAPER, PAPER_NAMES
from core.text_checks import PLACEHOLDER_LEFT, TEXT_CHECK_ISSUE_KINDS
from core.units import PIXELS_PER_POINT
from deck.deck_definitions import IMAGE_LOW_RESOLUTION, TEXT_COVERED, TEXT_LOW_CONTRAST
from doc.doc_definitions import CHART_BLOCK_INVALID, CHART_FENCE_KEYS, GLYPH_NOT_COVERED, TABLE_COLUMN_EMPTY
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
DRAWING_ORNAMENTAL = IssueKind("DRAWING_ORNAMENTAL", ERROR, "an inline <svg> shows nothing a reader is told about: it names none of its parts, or stands on the page twice", "delete it, or make it a diagram whose <text> elements name the parts it shows")
IMAGE_NOT_FOUND = IssueKind("IMAGE_NOT_FOUND", ERROR, "an image is remote or its file does not exist, so the page would show an empty box", "save the picture beside the page and name that file in src, or remove the image")
RESOURCE_NOT_LOADED = IssueKind("RESOURCE_NOT_LOADED", WARNING, "the page asks for a script, a stylesheet or a frame, and only what the file itself holds is drawn", "take the element out: name a font from office guide page, write the CSS in the page's own <style> and the content in its own HTML")

UNREADABLE_KINDS = {check.kind.code: replace(check.kind, severity=ERROR) for check in (TEXT_COVERED, TEXT_LOW_CONTRAST)}

TEXT_COULD_BE_LARGER = IssueKind("TEXT_COULD_BE_LARGER", WARNING, "every page still has room when its text is set larger", "multiply every font size by that and build the page once more; harmless where the empty part is meant to stay empty")
CHART_SQUEEZED = IssueKind("CHART_SQUEEZED", WARNING, "a chart is drawn flat because its page has no height left for it", "take text or a table that repeats its numbers off the page, or give the chart another page; harmless for a chart meant as a thin strip")
SOURCE_ISSUE_KINDS = (NO_PAGE_SECTIONS, CONTENT_OUTSIDE_PAGES, PAGE_SIZE_UNKNOWN, RESOURCE_NOT_LOADED, IMAGE_NOT_FOUND, DRAWING_ORNAMENTAL, CHART_BLOCK_INVALID, CHART_SQUEEZED, TABLE_COLUMN_EMPTY, PLACEHOLDER_LEFT, GLYPH_NOT_COVERED, *TEXT_CHECK_ISSUE_KINDS, *LOOK_ISSUE_KINDS, REQUESTED_FONT_UNAVAILABLE)
DRAWN_ISSUE_KINDS = (CSS_NOT_DRAWN, TEXT_COULD_BE_LARGER, *DESIGN_RULE_KINDS.values(), *UNREADABLE_KINDS.values(), *(check.kind for check in (IMAGE_DISTORTED, IMAGE_LOW_RESOLUTION)), TEXT_NOT_DRAWN, LAYOUT_NOT_MAPPED, RENDERER_UNAVAILABLE, RENDER_FAILED)


def minimum_size(name: str) -> str:
    pixels = next(rule["threshold"][name] for rule in DESIGN_RULES if rule["code"] == "TEXT_TOO_SMALL")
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


def chart_lines() -> list[str]:
    return [
        '  <pre class="chart" style="width: 120mm; height: 50mm; color: #0F766E"> holds one key: value per line and is drawn to scale at that size, higher where its page has height left, in the look\'s colors or, without a look, around that color:',
        *(f"    {key}: {meaning}" for key, meaning in CHART_FENCE_KEYS.items()),
    ]


def font_lines() -> list[str]:
    weights = {family.name: " ".join(str(font.weight) for font in bundled_fonts() if font.family == family.name) for family in FAMILIES}
    return [
        f"  {', '.join(f'{name} ({faces})' for name, faces in weights.items())}; a page that names none is set in {default_family(SANS_BODY).name}",
        "  another family is drawn with the shipped one of its kind, and the result's fonts says which",
    ]


GUIDE_SECTIONS = (
    ("page", "Pages", page_lines),
    ("page", "Charts", chart_lines),
    ("page", "Fonts", font_lines),
)
GUIDE_ISSUES = (("create", "page", SOURCE_ISSUE_KINDS + DRAWN_ISSUE_KINDS),)
