from __future__ import annotations

from core.office_result import ERROR, Issue, IssueKind
from deck.composition import page_list
from deck.deck_claims import FIGURE_ATTRIBUTE
from deck.deck_source import Element
from deck.drawings import DRAWING_ATTRIBUTE
from deck.outline import ASKS_ATTRIBUTE, BODY_TYPES
from deck.page_checks import Page


SHAPE_TAGS = {"table", "svg", "img"}
SHAPE_CLASSES = {"steps", "sides", "figure", "figure-medium"}
SHAPE_ATTRIBUTES = {"data-chart", FIGURE_ATTRIBUTE, DRAWING_ATTRIBUTE, ASKS_ATTRIBUTE}
PAGES_PER_ROWS_PAGE = 3
SHAPES_TO_USE = '<ol class="steps"> for what happens in order, <div class="sides"> for one thing against another, a <table> for things compared on the same points, a chart for a change, a ranking or parts of a whole, the entry\'s drawing for what leads to what, for places at measured distances or for a thing seen as it is'

ROWS_REPEATED = IssueKind("ROWS_REPEATED", ERROR, "too many pages of the deck are lines of text under each other, whatever they say", f"give this page the shape its content has: {SHAPES_TO_USE}; change the entry's arrangement with it")
COVER_CROWDED = IssueKind("COVER_CROWDED", ERROR, "the cover holds more than its title and a line or two, so the title is not what is read first", "keep the title and at most three short lines on the cover; a list, a figure or a table waits for its own page")
COVER_LINES_MAXIMUM = 3
PAGE_SHAPE_ISSUE_KINDS = (ROWS_REPEATED, COVER_CROWDED)


def has_shape(element: Element) -> bool:
    return element.tag in SHAPE_TAGS or bool(element.classes & SHAPE_CLASSES) or bool(SHAPE_ATTRIBUTES & set(element.attributes))


def is_rows_only(page: Page) -> bool:
    return page.entry.type in BODY_TYPES and not any(has_shape(element) for element in page.element.descendants())


def rows_allowed(page_types: list[str]) -> int:
    return max(1, sum(page_type in BODY_TYPES for page_type in page_types) // PAGES_PER_ROWS_PAGE)


def repeated_rows_issues(pages: list[Page], page_types: list[str]) -> list[Issue]:
    allowed = rows_allowed(page_types)
    alike = [page for page in pages if is_rows_only(page)]
    others = page_list([page.number for page in alike[:allowed]]) if alike else ""
    return [ROWS_REPEATED.issue(f"{page.location} is lines of text under each other, as {others} already {'is' if allowed == 1 else 'are'}; {allowed} of this deck's pages may be", page.location) for page in alike[allowed:]]


def cover_issues(page: Page) -> list[Issue]:
    if page.entry.type != "cover":
        return []
    parts = shown_parts(page.element)
    held = sorted({f"<{element.tag}>" for element in parts if element.tag in ("ul", "ol", "table") or has_shape(element) and element.tag != "img"})
    lines = [element for element in parts if any(isinstance(child, str) and child.strip() for child in element.children)]
    problems = [f"holds {', '.join(held)}"] if held else []
    problems += [f"has {len(lines)} lines beside its title"] if len(lines) > COVER_LINES_MAXIMUM else []
    return [COVER_CROWDED.issue(f"{page.location} {' and '.join(problems)}", page.location)] if problems else []


def shown_parts(element: Element) -> list[Element]:
    shown = [child for child in element.child_elements() if not child.is_notes() and child.tag != "style" and "data-title" not in child.attributes]
    return [part for child in shown for part in (child, *shown_parts(child))]
