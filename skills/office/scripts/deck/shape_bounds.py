from __future__ import annotations

from dataclasses import dataclass
import functools
import re


PATH_TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
# SVG 2, 9.3: the numbers each path command takes
PATH_PARAMETERS = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7, "Z": 0}


LINE_SHAPES = {"path", "line", "polyline", "polygon"}


@dataclass(frozen=True)
class Bounds:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def area(self) -> float:
        return self.width * self.height

    def contains(self, other: Bounds) -> bool:
        return self.left <= other.left and self.top <= other.top and self.right >= other.right and self.bottom >= other.bottom


def around(points: list[tuple[float, float]]) -> Bounds | None:
    if not points:
        return None
    horizontal, vertical = zip(*points)
    return Bounds(min(horizontal), min(vertical), max(horizontal), max(vertical))


def attribute_number(attributes: dict[str, str], key: str) -> float:
    found = PATH_TOKEN.fullmatch(attributes.get(key, "0").removesuffix("px").strip())
    return float(found.group()) if found and not found.group().isalpha() else 0.0


def line_points(name: str, attributes: dict[str, str]) -> list[tuple[float, float]]:
    if name == "path":
        return path_points(attributes.get("d", ""))
    if name == "line":
        return [(attribute_number(attributes, f"x{end}"), attribute_number(attributes, f"y{end}")) for end in (1, 2)]
    values = [float(token) for token in PATH_TOKEN.findall(attributes.get("points", "")) if not token.isalpha()]
    corners = list(zip(values[::2], values[1::2]))
    return corners + corners[:1] if name == "polygon" else corners


def shape_bounds(name: str, attributes: dict[str, str]) -> Bounds | None:
    number = functools.partial(attribute_number, attributes)
    if name in LINE_SHAPES:
        return around(line_points(name, attributes))
    if name == "rect":
        return around([(number("x"), number("y")), (number("x") + number("width"), number("y") + number("height"))])
    across, down = (number("r"), number("r")) if name == "circle" else (number("rx"), number("ry"))
    return around([(number("cx") - across, number("cy") - down), (number("cx") + across, number("cy") + down)])


def path_points(description: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    current = start = (0.0, 0.0)
    for command, values in path_segments(description):
        origin = current if command.islower() else (0.0, 0.0)
        found = segment_points(command.upper(), values, origin, current)
        current = start if command.upper() == "Z" else found[-1]
        start = current if command.upper() == "M" else start
        points += found
    return points


def path_segments(description: str) -> list[tuple[str, list[float]]]:
    segments, command, values = [], "", []
    for token in PATH_TOKEN.findall(description):
        if token.isalpha():
            command, values = token, []
        else:
            values.append(float(token))
        if command.upper() in PATH_PARAMETERS and len(values) == PATH_PARAMETERS[command.upper()]:
            segments.append((command, values))
            values = []
    return segments


def segment_points(command: str, values: list[float], origin: tuple[float, float], current: tuple[float, float]) -> list[tuple[float, float]]:
    if command == "H":
        return [(origin[0] + values[0], current[1])]
    if command == "V":
        return [(current[0], origin[1] + values[0])]
    pairs = values[-2:] if command == "A" else values
    return [(origin[0] + across, origin[1] + down) for across, down in zip(pairs[::2], pairs[1::2])]
