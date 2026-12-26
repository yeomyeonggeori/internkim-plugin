from __future__ import annotations

from dataclasses import dataclass, field

from fonts.registry import SANS_BODY, default_family
from core.units import points_to_pixels
from fonts.measure import FontFace, drawn_runs, font_face, is_width_matched, line_height_points, text_width_points
from fonts.type_setting import UNKERNED, TypeSetting
from core.text_script import has_east_asian, is_ideograph


DEFAULT_FAMILY = default_family(SANS_BODY).name


@dataclass(frozen=True)
class FontRequest:
    latin: str
    east_asia: str
    size: float
    bold: bool = False
    setting: TypeSetting = UNKERNED

    def family_for(self, text: str) -> str:
        return self.east_asia if has_east_asian(text) else self.latin


@dataclass
class FontRegistry:
    used: dict = field(default_factory=dict)

    def face(self, family: str, bold: bool) -> FontFace:
        chosen = font_face(family, bold)
        self.used.setdefault((family, 700 if bold else 400), chosen)
        return chosen

    def chart_family(self, family: str) -> str:
        chosen = family or DEFAULT_FAMILY
        for bold in (False, True):
            self.face(chosen, bold)
        return chosen

    def use(self, request: FontRequest, text: str) -> None:
        for piece in script_runs(text):
            self.face(request.family_for(piece), request.bold)

    def width(self, request: FontRequest, text: str) -> float:
        return sum(self.script_width(request, piece) for piece in script_runs(text))

    def script_width(self, request: FontRequest, text: str) -> float:
        return points_to_pixels(text_width_points(self.face(request.family_for(text), request.bold), text, request.size, request.setting))

    def line_height(self, request: FontRequest, text: str = "가") -> float:
        return points_to_pixels(line_height_points(self.face(request.family_for(text), request.bold), request.size, text))

    def preview_fonts(self) -> list[dict]:
        return [
            {"family": family, "path": face.path, "index": face.index, "weight": weight}
            for (family, weight), face in sorted(self.used.items())
        ]


def script_runs(text: str) -> list[str]:
    runs: list[tuple[bool | None, str]] = []
    for character in text:
        script = None if character.isspace() else has_east_asian(character)
        if runs and (script is None or runs[-1][0] in (None, script)):
            runs[-1] = (runs[-1][0] if script is None else script, runs[-1][1] + character)
        else:
            runs.append((script, character))
    return [run for _, run in runs]


def is_ideograph_piece(piece: str) -> bool:
    return len(piece) == 1 and is_ideograph(piece)


def css_font_family(*families: str | None) -> str:
    names = dict.fromkeys(name for family in families if family for name in (family, *names_behind(family)))
    return ", ".join(f'"{name}"' for name in names)


def names_behind(family: str) -> list[str]:
    return [drawer.family for drawer in font_face(family, False).drawers[1:]]


def keeps_named_widths(request: FontRequest, text: str) -> bool:
    faces = [(font_face(request.family_for(piece), request.bold), piece) for piece in script_runs(text)]
    return all(is_width_matched(face) and drawer is face for face, piece in faces for drawer, _ in drawn_runs(face, piece))


def draws_scripts_apart(request: FontRequest, text: str) -> bool:
    return has_east_asian(text) and font_face(request.latin, False).path != font_face(request.east_asia, False).path


def script_font_family(request: FontRequest, text: str) -> str:
    return css_font_family(request.family_for(text), request.latin, request.east_asia)
