from __future__ import annotations

import html
import json
import re
import unicodedata

from core.office_result import ERROR, Issue, IssueKind
from deck.chart_data import with_unit
from deck.deck_source import Element, find_all, normalized_text, parse_source, visible_text
from deck.planned_drawing import OutlineDrawing
from deck.shape_bounds import Bounds, around, path_points, shape_bounds


DRAWING_ATTRIBUTE = "data-drawing"
PLACE_PATTERN = re.compile(rf"<figure\b(?=[^>]*\s{DRAWING_ATTRIBUTE}\b)", re.IGNORECASE)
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
FLAT_SHARE = 0.08
CLOSED_TAGS = {"rect", "circle", "ellipse"}
AXIS_TAGS = {"line", "polyline", *CLOSED_TAGS}

DRAWING_LABEL_LOOSE = IssueKind("DRAWING_LABEL_LOOSE", ERROR, "a label of a drawing stands away from every line, so it names nothing", "put the label right beside the part it names, or draw the part")
DRAWING_NOT_IN_OUTLINE = IssueKind("DRAWING_NOT_IN_OUTLINE", ERROR, "a page draws something its outline entry does not describe, or not all of what it describes", 'a page holds the one drawing of its entry: <figure data-drawing></figure>, left empty, for "links" or "positions"; <svg data-drawing> whose <text> elements are the entry\'s "labels" for a thing drawn as it is; anything else drawn is an ornament and is deleted')
DRAWING_HAS_A_FORM = IssueKind("DRAWING_HAS_A_FORM", ERROR, "a drawing is words in boxes or points along a line, which the build places and joins itself", 'write it into the outline entry\'s drawing as "links": [["from", "to"]], or as "positions": [{"label": "...", "at": "4.2"}] with their "unit", check the outline, and place <figure data-drawing></figure>')
DRAWING_LABEL_STRUCK = IssueKind("DRAWING_LABEL_STRUCK", ERROR, "a line of a drawing runs through a label", "end the line at the part, or move the label beside it")
DRAWING_ISSUE_KINDS = (DRAWING_NOT_IN_OUTLINE, DRAWING_HAS_A_FORM, DRAWING_LABEL_LOOSE, DRAWING_LABEL_STRUCK)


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


def places(element: Element) -> list[Element]:
    return [figure for figure in find_all(element, "figure") if DRAWING_ATTRIBUTE in figure.attributes]


def fitted_drawings(section: str, planned: OutlineDrawing | None) -> str:
    if planned is None:
        return section
    if planned.is_drawn_by_the_build:
        return PLACE_PATTERN.sub(lambda match: f"{match.group()}{declared_attributes(planned)}", section)
    return DRAWING_PATTERN.sub(lambda match: fitted_drawing(match, planned.shows), section)


def declared_attributes(planned: OutlineDrawing) -> str:
    form = {"data-links": planned.links} if planned.links else {"data-positions": [position.to_json() | {"shown": with_unit(position.at, planned.unit)} for position in planned.positions]}
    written = {name: json.dumps(value, ensure_ascii=False) for name, value in form.items()}
    return "".join(f' {name}="{html.escape(value)}"' for name, value in ({"aria-label": planned.shows, "data-accent": planned.accent} | written).items() if value)


def fitted_drawing(match: re.Match[str], shows: str) -> str:
    found = drawings(parse_source(match.group()))
    frame = drawing_frame(found[0]) if found else None
    if not frame:
        return match.group()
    view_box = f'aria-label="{html.escape(shows)}" viewBox="{frame.left:g} {frame.top:g} {frame.width:g} {frame.height:g}"'
    return VIEW_BOX_PATTERN.sub(lambda _: view_box, match.group(1), count=1) + match.group(2)


def drawn_outline(drawing: Element) -> tuple:
    return tuple((shape.tag, tuple(sorted((name, value) for name, value in shape.attributes.items() if name != "class"))) for shape in drawn_shapes(drawing))


def label_texts(drawing: Element) -> list[str]:
    return [normalized_text(visible_text(text)) for text in labels(drawing)]


def drawing_problem(element: Element, planned: OutlineDrawing | None) -> str:
    drawn, bound, placed = find_all(element, "svg"), drawings(element), places(element)
    if len(drawn) > len(bound) or (bound or placed) and not planned:
        return "draws something its outline entry says nothing about"
    if not planned:
        return ""
    if planned.is_drawn_by_the_build:
        return placed_problem(drawn, placed)
    if len(bound) != 1 or placed:
        return f"holds {len(bound) + len(placed)} drawings, and its outline entry describes one <svg data-drawing>"
    if not drawn_shapes(bound[0]):
        return "holds a drawing without a line"
    return label_problem(label_texts(bound[0]), [normalized_text(label) for label in planned.labels])


def placed_problem(drawn: list[Element], placed: list[Element]) -> str:
    if drawn or len(placed) != 1:
        return f"holds {len(placed)} <figure data-drawing> and {len(drawn)} <svg>; the build draws its entry's links or positions in one <figure data-drawing></figure>"
    return "writes into the <figure data-drawing>, which the build fills" if visible_text(placed[0]).strip() or placed[0].child_elements() else ""


def label_problem(written: list[str], listed: list[str]) -> str:
    missing, unplanned = [label for label in listed if label not in written], [label for label in written if label not in listed]
    parts = [f"leaves out the label {', '.join(missing)}" if missing else "", f"labels {', '.join(unplanned)}, which the entry does not list" if unplanned else ""]
    return " and ".join(part for part in parts if part)


def drawing_issues(element: Element, planned: OutlineDrawing | None, location: str) -> list[Issue]:
    problem = drawing_problem(element, planned)
    if problem:
        return [DRAWING_NOT_IN_OUTLINE.issue(f"{location} {problem}", location)]
    bound = drawings(element)
    if bound and has_a_form(bound[0]):
        return [DRAWING_HAS_A_FORM.issue(f"{location} draws {'words in boxes' if boxed_labels(bound[0]) >= 2 else 'points along a line'} by hand", location)]
    return label_issues(bound[0], location) if bound else []


def boxed_labels(drawing: Element) -> int:
    boxes = [box for shape in drawn_shapes(drawing) if shape.tag in CLOSED_TAGS and (box := shape_bounds(shape.tag, shape.attributes))]
    middles = [((box.left + box.right) / 2, (box.top + box.bottom) / 2) for box in map(label_box, labels(drawing)) if box]
    return sum(any(distance(box, middle) == 0 for box in boxes) for middle in middles)


def has_a_form(drawing: Element) -> bool:
    shapes = drawn_shapes(drawing)
    frame = around([corner for shape in shapes if (box := shape_bounds(shape.tag, shape.attributes)) for corner in ((box.left, box.top), (box.right, box.bottom))])
    is_flat = frame is not None and min(frame.width, frame.height) <= FLAT_SHARE * max(frame.width, frame.height)
    return boxed_labels(drawing) >= 2 or is_flat and all(shape.tag in AXIS_TAGS for shape in shapes)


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
