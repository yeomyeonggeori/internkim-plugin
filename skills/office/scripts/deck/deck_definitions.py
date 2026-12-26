from __future__ import annotations


from fonts.registry import DECK, default_family
from deck.deck_guide import DESIGN_TOPIC, design_text, guide_preamble  # noqa: F401
from deck.layout_thresholds import LARGE_TEXT_CONTRAST_MINIMUM, TEXT_CONTRAST_MINIMUM
from core.office_commands import EVERY_KIND
from core.office_result import ERROR, WARNING, IssueKind
from powerpoint.definitions import CHART_POINT_OUTSIDE_AXIS, CHART_ZERO_MISALIGNED, IMAGE_DISTORTED, SLIDE_COUNT_MISMATCH, review_check
from deck.draft_claims import UNSUPPORTED_CLAIM
from deck.outline_doubts import DOUBT_ISSUE_KINDS
from deck.company_template.kept_file import TEMPLATE_UNREADABLE
from deck.company_template.template import TEMPLATE_SIDE_EMPTY, TEMPLATE_WITHOUT_FRAME
from deck.compose.composer import COMPOSER_ISSUE_KINDS
from deck.compose.outline import OUTLINE_ISSUE_KINDS
from deck.check_deck import NOT_A_DECK_FILE
from look.seeds import LOOK_ISSUE_KINDS
from look.requested_look import REQUESTED_FONT_UNAVAILABLE
from render.renderer import RENDER_ISSUE_KINDS
from pdf.pdf_definitions import TEXT_NOT_DRAWN
from core.text_checks import PLACEHOLDER_LEFT, TEXT_CHECK_ISSUE_KINDS


SLIDE_BLANK = review_check("SLIDE_BLANK", "the slide render shows no content", "check that the slide's content is not hidden or outside the frame")
TEXT_COVERED = review_check("TEXT_COVERED", "a box painted over text hides part of it", "move the box or the text apart, or shorten the text so it fits beside the box")
IMAGE_LOW_RESOLUTION = review_check("IMAGE_LOW_RESOLUTION", "a photo is drawn far larger than its own pixels, so it shows soft", "use a larger image of the same subject, or give this one a smaller frame")
DRAWING_DISTORTED = review_check("DRAWING_DISTORTED", "a drawing that must keep its proportions, such as a donut or pie chart, is stretched into another shape", "give the donut or pie a square slot; it is always drawn as a circle")
TEXT_LOW_CONTRAST = review_check("TEXT_LOW_CONTRAST", f"text is too close in color to what is drawn behind it: under {TEXT_CONTRAST_MINIMUM:g}:1, or {LARGE_TEXT_CONTRAST_MINIMUM:g}:1 for large text", "change the text color or what lies behind it until the text reads at the ratio the message names")
EMOJI_ICON = review_check("EMOJI_ICON", "a slide uses emoji glyphs", "write a word instead of the emoji glyph")

SLIDE_RENDER_CHECKS = (SLIDE_BLANK, TEXT_COVERED, IMAGE_DISTORTED, IMAGE_LOW_RESOLUTION, DRAWING_DISTORTED, TEXT_LOW_CONTRAST, EMOJI_ICON)
REVIEW_ISSUE_KINDS = tuple(check.kind for check in SLIDE_RENDER_CHECKS)

FONT_NOT_EMBEDDED = IssueKind("FONT_NOT_EMBEDDED", WARNING, "the PPTX names a font it could not embed, so the recipient sees a substitute unless that font is installed", f"use {default_family(DECK).name}, or tell the recipient which font to install")
TEXT_KEPT_AS_PICTURE = IssueKind("TEXT_KEPT_AS_PICTURE", WARNING, "some slide text is drawn into the slide picture, so the recipient cannot edit it", "name that text when delivering; rotated, skewed, filtered, gradient-clipped and SVG text stays a picture")
SOURCE_NOT_HTML = IssueKind("SOURCE_NOT_HTML", ERROR, "the deck source is not an .html file", "build the deck from its folder: office create build/<deck>.pptx .")
NO_SLIDE_SECTIONS = IssueKind("NO_SLIDE_SECTIONS", ERROR, "the HTML has no <section> slides", "build the deck from outline.json")

CHECK_ISSUE_KINDS = (
    NOT_A_DECK_FILE,
    *LOOK_ISSUE_KINDS,
    TEMPLATE_UNREADABLE,
    TEMPLATE_WITHOUT_FRAME,
    TEMPLATE_SIDE_EMPTY,
    REQUESTED_FONT_UNAVAILABLE,
    *OUTLINE_ISSUE_KINDS,
    *COMPOSER_ISSUE_KINDS,
    SLIDE_COUNT_MISMATCH,
    PLACEHOLDER_LEFT,
    *TEXT_CHECK_ISSUE_KINDS,
    UNSUPPORTED_CLAIM,
    *DOUBT_ISSUE_KINDS,
)

BUILD_ISSUE_KINDS = (
    *RENDER_ISSUE_KINDS,
    TEXT_NOT_DRAWN,
    SOURCE_NOT_HTML,
    NO_SLIDE_SECTIONS,
    FONT_NOT_EMBEDDED,
    TEXT_KEPT_AS_PICTURE,
    CHART_POINT_OUTSIDE_AXIS.kind,
    CHART_ZERO_MISALIGNED.kind,
)

IMAGE_SEARCH_FAILED = IssueKind("IMAGE_SEARCH_FAILED", ERROR, "the image search could not be reached", "skip imagery or try a simpler English query")
NO_IMAGE_FOUND = IssueKind("NO_IMAGE_FOUND", ERROR, "no usable public-domain image matched", "try a simpler English query or skip imagery")

IMAGE_ISSUE_KINDS = (IMAGE_SEARCH_FAILED, NO_IMAGE_FOUND)

GUIDE_ISSUES = (
    ("create", "slides", CHECK_ISSUE_KINDS + BUILD_ISSUE_KINDS + REVIEW_ISSUE_KINDS),
    ("check", "slides", CHECK_ISSUE_KINDS),
    ("image", EVERY_KIND, IMAGE_ISSUE_KINDS),
)

GUIDE_TOPICS = {DESIGN_TOPIC: design_text}
