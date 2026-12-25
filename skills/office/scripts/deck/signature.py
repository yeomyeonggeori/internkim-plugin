from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import xml.etree.ElementTree as ElementTree
from xml.sax.saxutils import quoteattr

from core.office_result import ERROR, Issue, IssueKind
from deck.deck_kit import KIT_MARKER
from deck.outline import MARK_MAXIMUM
from deck.shape_bounds import Bounds, around, shape_bounds


SIGNATURE_FILE_NAME = "signature.svg"
SHAPE_ATTRIBUTES = {
    "path": ("d",),
    "line": ("x1", "y1", "x2", "y2"),
    "polyline": ("points",),
    "polygon": ("points",),
    "rect": ("x", "y", "width", "height", "rx", "ry"),
    "circle": ("cx", "cy", "r"),
    "ellipse": ("cx", "cy", "rx", "ry"),
}
MAXIMUM_SHAPES = 12
SOLID = "solid"
GROUND_COLORS = ("accent", "support", "muted", "tint", "surface", "paper")
GROUND_SHARE = 0.4
LINE_MARGIN = 3
ROOM_RATIO = 1.5
ROOM_SHARE = 0.55
MIDDLE_SHARE = 0.6

SIGNATURE_MISSING = IssueKind("SIGNATURE_MISSING", ERROR, "signature.svg, the one shape every page of this deck carries, is missing", 'draw the outline of one thing the look\'s subject names, a few shapes in one <svg viewBox="0 0 184 88">, its largest shape with class="solid accent" and its middle left clear for the page\'s mark')
SIGNATURE_INVALID = IssueKind("SIGNATURE_INVALID", ERROR, "signature.svg is not a small drawing of plain shapes", f"write one <svg viewBox> of at most {MAXIMUM_SHAPES} shapes ({', '.join(SHAPE_ATTRIBUTES)}), each a line of the look unless its class says solid, accent, support, muted, tint or paper; no text, no colors, no transform")
SIGNATURE_ISSUE_KINDS = (SIGNATURE_MISSING, SIGNATURE_INVALID)


@dataclass(frozen=True)
class Signature:
    markup: str
    ratio: float
    room: dict[str, float]
    ground: str


def read_signature(directory: Path) -> tuple[Signature | None, list[Issue]]:
    path = directory / SIGNATURE_FILE_NAME
    if not path.is_file():
        return None, [SIGNATURE_MISSING.issue(f"{SIGNATURE_FILE_NAME} was not found beside outline.json", SIGNATURE_FILE_NAME)]
    try:
        root = ElementTree.fromstring(path.read_text(encoding="utf-8"))
    except ElementTree.ParseError as reason:
        return None, [SIGNATURE_INVALID.issue(f"{SIGNATURE_FILE_NAME} cannot be read as SVG: {reason}", SIGNATURE_FILE_NAME)]
    shapes = [Shape(local_name(element), dict(element.attrib)) for element in root]
    problems = signature_problems(root, shapes) or room_problems(shapes)
    if problems:
        return None, [SIGNATURE_INVALID.issue(f"{SIGNATURE_FILE_NAME}: {'; '.join(problems)}", SIGNATURE_FILE_NAME)]
    return drawn_signature(shapes), []


@dataclass(frozen=True)
class Shape:
    name: str
    attributes: dict[str, str]

    @property
    def classes(self) -> set[str]:
        return set(self.attributes.get("class", "").split())

    @property
    def bounds(self) -> Bounds | None:
        return shape_bounds(self.name, self.attributes)

    def markup(self) -> str:
        kept = {name: self.attributes[name] for name in ("class", *SHAPE_ATTRIBUTES[self.name]) if self.attributes.get(name)}
        return f"<{self.name}{''.join(f' {name}={quoteattr(value)}' for name, value in kept.items())}/>"


def local_name(element: ElementTree.Element) -> str:
    return element.tag.rpartition("}")[2]


def signature_problems(root: ElementTree.Element, shapes: list[Shape]) -> list[str]:
    foreign = sorted({shape.name for shape in shapes if shape.name not in SHAPE_ATTRIBUTES})
    return [problem for problem, is_found in (
        ("it is not one <svg> with a viewBox", local_name(root) != "svg" or not root.get("viewBox")),
        (f"it holds {', '.join(f'<{name}>' for name in foreign)}", bool(foreign)),
        (f"it holds {len(shapes)} shapes", len(shapes) > MAXIMUM_SHAPES),
        ("it is one plain box, which stands for nothing; add the lines that make the thing recognizable", [shape.name for shape in shapes] == ["rect"]),
        ("no shape of it is solid, so its mark has nothing to stand on", not foreign and not any(SOLID in shape.classes and shape.bounds and shape.bounds.area for shape in shapes)),
    ) if is_found]


def room_problems(shapes: list[Shape]) -> list[str]:
    frame, room = drawing_frame(shapes), mark_room(marked_ground(shapes), shapes)
    is_narrow = room.width < ROOM_RATIO * room.height or room.width < ROOM_SHARE * frame.width
    crossing = [shape for shape in shapes if (bounds := shape.bounds) and crosses(bounds, middle(room))]
    if crossing:
        return [f"{crossing[0].markup()} runs through the middle of the solid shape, where the mark is written; keep it to the edges"]
    return [f"the solid shape leaves {room.width:g} by {room.height:g} of {frame.width:g} by {frame.height:g} for the mark, too narrow for {MARK_MAXIMUM} characters; make it at least {ROOM_RATIO:g} times as wide as it is tall and most of the drawing"] if is_narrow else []


def middle(room: Bounds) -> Bounds:
    across, down = room.width * (1 - MIDDLE_SHARE) / 2, room.height * (1 - MIDDLE_SHARE) / 2
    return Bounds(room.left + across, room.top + down, room.right - across, room.bottom - down)


def crosses(shape: Bounds, place: Bounds) -> bool:
    return shape.left < place.right and shape.right > place.left and shape.top < place.bottom and shape.bottom > place.top and not shape.contains(place)


def drawing_frame(shapes: list[Shape]) -> Bounds:
    frame = around([point for shape in shapes if (bounds := shape.bounds) for point in ((bounds.left, bounds.top), (bounds.right, bounds.bottom))])
    return Bounds(frame.left - LINE_MARGIN, frame.top - LINE_MARGIN, frame.right + LINE_MARGIN, frame.bottom + LINE_MARGIN)


def drawn_signature(shapes: list[Shape]) -> Signature:
    frame, ground = drawing_frame(shapes), marked_ground(shapes)
    room = mark_room(ground, shapes)
    shares = {"left": (room.left - frame.left) / frame.width, "top": (room.top - frame.top) / frame.height, "width": room.width / frame.width, "height": room.height / frame.height}
    view_box = f"{frame.left:g} {frame.top:g} {frame.width:g} {frame.height:g}"
    markup = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">{"".join(shape.markup() for shape in shapes)}</svg>'
    return Signature(markup, round(frame.width / frame.height, 4), {name: round(share, 4) for name, share in shares.items()}, next(iter(ground.classes & set(GROUND_COLORS)), "ink"))


def marked_ground(shapes: list[Shape]) -> Shape:
    solid = [shape for shape in shapes if SOLID in shape.classes and shape.bounds]
    largest = max(shape.bounds.area for shape in solid)
    return [shape for shape in solid if shape.bounds.area >= GROUND_SHARE * largest][-1]


def mark_room(ground: Shape, shapes: list[Shape]) -> Bounds:
    whole = ground.bounds
    others = [bounds for shape in shapes if shape is not ground and (bounds := shape.bounds) and whole.contains(bounds)]
    left = max([whole.left, *(other.right for other in others if other.right <= whole.left + whole.width / 3)])
    right = min([whole.right, *(other.left for other in others if other.left >= whole.right - whole.width / 3)])
    return Bounds(left, whole.top, right, whole.bottom)


def signature_script(directory: Path) -> str:
    signature, _ = read_signature(directory)
    return f"<script {KIT_MARKER}>\nwindow.deckKitSignature = {json.dumps(asdict(signature))};\n</script>\n" if signature else ""
