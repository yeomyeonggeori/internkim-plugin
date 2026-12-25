from __future__ import annotations

import re
import unicodedata

from core.office_result import ERROR, Issue, IssueKind
from deck.deck_source import Element, find_all, parse_source, visible_text
from deck.shape_bounds import Bounds, around, path_points, shape_bounds


DRAWING_CLASS = "drawing"
DRAWING_PATTERN = re.compile(r"(<svg\b[^>]*>)(.*?</svg\s*>)", re.IGNORECASE | re.DOTALL)
VIEW_BOX_PATTERN = re.compile(r"viewBox\s*=\s*(?:\"[^\"]*\"|'[^']*')", re.IGNORECASE)
DRAWN_TAGS = {"path", "line", "polyline", "polygon", "rect", "circle", "ellipse"}
LABEL_HEIGHT = 20
WIDE_CHARACTER = 20
NARROW_CHARACTER = 11
ANCHOR_SHARES = {"middle": 0.5, "end": 1.0}
FRAME_MARGIN = 0.02
LOOSE_SHARE = 0.12
STEPS_ALONG_A_LINE = 12

DRAWING_LABEL_LOOSE = IssueKind("DRAWING_LABEL_LOOSE", ERROR, "a label of a drawing stands away from every line, so it names nothing", "put the label right beside the part it names, or draw the part")
DRAWING_ISSUE_KINDS = (DRAWING_LABEL_LOOSE,)


def drawings(element: Element) -> list[Element]:
    return [drawing for drawing in find_all(element, "svg") if DRAWING_CLASS in drawing.classes]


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


def fitted_drawings(section: str) -> str:
    return DRAWING_PATTERN.sub(fitted_drawing, section)


def fitted_drawing(match: re.Match[str]) -> str:
    found = drawings(parse_source(match.group()))
    frame = drawing_frame(found[0]) if found else None
    if not frame:
        return match.group()
    view_box = f'viewBox="{frame.left:g} {frame.top:g} {frame.width:g} {frame.height:g}"'
    return VIEW_BOX_PATTERN.sub(lambda _: view_box, match.group(1), count=1) + match.group(2)


def loose_label_issues(element: Element, location: str) -> list[Issue]:
    loose = [visible_text(text).strip() for drawing in drawings(element) for text in labels(drawing) if is_loose(text, drawing)]
    return [DRAWING_LABEL_LOOSE.issue(f"{location} draws nothing beside the label {', '.join(map(repr, loose))}", location)] if loose else []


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
