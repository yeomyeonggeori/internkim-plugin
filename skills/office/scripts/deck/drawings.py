from __future__ import annotations

import re
import unicodedata
from xml.sax.saxutils import quoteattr

from core.office_result import ERROR, Issue, IssueKind
from deck.deck_source import Element, find_all, normalized_text, parse_source, visible_text
from deck.shape_bounds import Bounds, around, path_points, shape_bounds


DRAWING_ATTRIBUTE = "data-drawing"
DRAWING_PATTERN = re.compile(r"(<svg\b[^>]*>)(.*?</svg\s*>)", re.IGNORECASE | re.DOTALL)
VIEW_BOX_PATTERN = re.compile(r"viewBox\s*=\s*(?:\"[^\"]*\"|'[^']*')", re.IGNORECASE)
DRAWN_TAGS = {"path", "line", "polyline", "polygon", "rect", "circle", "ellipse"}
LABEL_HEIGHT = 20
WIDE_CHARACTER = 20
NARROW_CHARACTER = 11
ANCHOR_SHARES = {"middle": 0.5, "end": 1.0}
FRAME_MARGIN = 0.02
LOOSE_SHARE = 0.12
STRUCK_INSET = 0.25
STEPS_ALONG_A_LINE = 40

DRAWING_LABEL_LOOSE = IssueKind("DRAWING_LABEL_LOOSE", ERROR, "a label of a drawing stands away from every line, so it names nothing", "put the label right beside the part it names, or draw the part")
DRAWING_NOT_IN_OUTLINE = IssueKind("DRAWING_NOT_IN_OUTLINE", ERROR, "a page draws something its outline entry does not describe, or not all of what it describes", 'a page has at most one <svg data-drawing>, for the entry\'s "drawing": {"shows": "...", "labels": ["..."]}, and its <text> elements are those labels; anything else drawn is an ornament and is deleted')
DRAWING_LABEL_STRUCK = IssueKind("DRAWING_LABEL_STRUCK", ERROR, "a line of a drawing runs through a label", "end the line at the part, or move the label beside it")
DRAWING_ISSUE_KINDS = (DRAWING_NOT_IN_OUTLINE, DRAWING_LABEL_LOOSE, DRAWING_LABEL_STRUCK)


def drawings(element: Element) -> list[Element]:
    return [drawing for drawing in find_all(element, "svg") if DRAWING_ATTRIBUTE in drawing.attributes]


def drawn_shapes(drawing: Element) -> list[Element]:
    return [part for part in drawing.descendants() if part.tag in DRAWN_TAGS]


def labels(drawing: Element) -> list[Element]:
    return [text for text in find_all(drawing, "text") if visible_text(text).strip()]


def label_box(text: Element) -> Bounds | None:
    try:
        across, base = float(text.attributes["x"]), float(text.attributes["y"])
    except (KeyError, ValueError):
        return None
    width = sum(WIDE_CHARACTER if unicodedata.east_asian_width(character) in "WF" else NARROW_CHARACTER for character in visible_text(text).strip())
    left = across - width * ANCHOR_SHARES.get(text.attributes.get("text-anchor", ""), 0.0)
    return Bounds(left, base - LABEL_HEIGHT, left + width, base)


def drawing_frame(drawing: Element) -> Bounds | None:
    if any("transform" in part.attributes for part in drawing.descendants()):
        return None
    boxes = [box for box in (*(shape_bounds(shape.tag, shape.attributes) for shape in drawn_shapes(drawing)), *map(label_box, labels(drawing))) if box]
    frame = around([corner for box in boxes for corner in ((box.left, box.top), (box.right, box.bottom))])
    if not frame or not frame.area:
        return None
    margin = FRAME_MARGIN * max(frame.width, frame.height)
    return Bounds(frame.left - margin, frame.top - margin, frame.right + margin, frame.bottom + margin)


def fitted_drawings(section: str, shows: str) -> str:
    return DRAWING_PATTERN.sub(lambda match: fitted_drawing(match, shows), section)


def fitted_drawing(match: re.Match[str], shows: str) -> str:
    found = drawings(parse_source(match.group()))
    frame = drawing_frame(found[0]) if found else None
    if not frame:
        return match.group()
    view_box = f'aria-label={quoteattr(shows)} viewBox="{frame.left:g} {frame.top:g} {frame.width:g} {frame.height:g}"'
    return VIEW_BOX_PATTERN.sub(lambda _: view_box, match.group(1), count=1) + match.group(2)


def drawn_outline(drawing: Element) -> tuple:
    return tuple((shape.tag, tuple(sorted((name, value) for name, value in shape.attributes.items() if name != "class"))) for shape in drawn_shapes(drawing))


def label_texts(drawing: Element) -> list[str]:
    return [normalized_text(visible_text(text)) for text in labels(drawing)]


def drawing_problem(element: Element, planned: tuple[str, ...]) -> str:
    drawn, bound = find_all(element, "svg"), drawings(element)
    if len(drawn) > len(bound) or bound and not planned:
        return "draws an <svg> its outline entry says nothing about"
    if len(bound) != bool(planned):
        return f"holds {len(bound)} drawings, and its outline entry describes {int(bool(planned))}"
    if not bound:
        return ""
    if not drawn_shapes(bound[0]):
        return "holds a drawing without a line"
    written, listed = label_texts(bound[0]), [normalized_text(label) for label in planned]
    missing, unplanned = [label for label in listed if label not in written], [label for label in written if label not in listed]
    parts = [f"leaves out the label {', '.join(missing)}" if missing else "", f"labels {', '.join(unplanned)}, which the entry does not list" if unplanned else ""]
    return " and ".join(part for part in parts if part)


def drawing_issues(element: Element, planned: tuple[str, ...], location: str) -> list[Issue]:
    problem = drawing_problem(element, planned)
    return [DRAWING_NOT_IN_OUTLINE.issue(f"{location} {problem}", location)] if problem else label_issues(drawings(element)[0], location) if planned else []


def label_issues(drawing: Element, location: str) -> list[Issue]:
    loose = [visible_text(text).strip() for text in labels(drawing) if is_loose(text, drawing)]
    struck = [visible_text(text).strip() for text in labels(drawing) if is_struck(text, drawing)]
    issues = [DRAWING_LABEL_LOOSE.issue(f"{location} draws nothing beside the label {', '.join(loose)}", location)] if loose else []
    return issues + ([DRAWING_LABEL_STRUCK.issue(f"{location} draws a line through the label {', '.join(struck)}", location)] if struck else [])


def is_struck(text: Element, drawing: Element) -> bool:
    box = label_box(text)
    if not box:
        return False
    core = Bounds(box.left + box.width * STRUCK_INSET, box.top + box.height * STRUCK_INSET, box.right - box.width * STRUCK_INSET, box.bottom - box.height * STRUCK_INSET)
    return any(distance(core, point) == 0 for shape in drawn_shapes(drawing) if shape.tag not in ("rect", "circle", "ellipse") for point in outline_points(shape))


def is_loose(text: Element, drawing: Element) -> bool:
    box, frame = label_box(text), drawing_frame(drawing)
    shapes = drawn_shapes(drawing)
    if not box or not frame or not shapes:
        return False
    return min(distance(box, point) for shape in shapes for point in outline_points(shape)) > LOOSE_SHARE * max(frame.width, frame.height)


def outline_points(shape: Element) -> list[tuple[float, float]]:
    bounds = shape_bounds(shape.tag, shape.attributes)
    if not bounds:
        return []
    corners = path_points(shape.attributes.get("d", "")) if shape.tag == "path" else [(bounds.left, bounds.top), (bounds.right, bounds.top), (bounds.right, bounds.bottom), (bounds.left, bounds.bottom), (bounds.left, bounds.top)]
    return [point for start, end in zip(corners, corners[1:]) for point in points_along(start, end)] or corners


def points_along(start: tuple[float, float], end: tuple[float, float]) -> list[tuple[float, float]]:
    return [(start[0] + (end[0] - start[0]) * step / STEPS_ALONG_A_LINE, start[1] + (end[1] - start[1]) * step / STEPS_ALONG_A_LINE) for step in range(STEPS_ALONG_A_LINE + 1)]


def distance(box: Bounds, point: tuple[float, float]) -> float:
    across = max(box.left - point[0], 0.0, point[0] - box.right)
    down = max(box.top - point[1], 0.0, point[1] - box.bottom)
    return (across ** 2 + down ** 2) ** 0.5
