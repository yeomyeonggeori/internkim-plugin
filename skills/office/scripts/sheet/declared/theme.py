from __future__ import annotations

from lxml import etree
from openpyxl.writer.theme import theme_xml

from fonts.preview import DEFAULT_FAMILY
from fonts.registry import SERIF_BODY, shipped_family
from look.derive import Look
from sheet.preview.colors import DRAWING_NAMESPACE


SCHEME_NAME = "Look"
OFFICE_FAMILY = "Calibri"
KOREAN_SCRIPT = "Hang"
# ECMA-376 Part 1, 18.8.18 family: how an application picks a stand-in for a font the computer does not have
ROMAN, SWISS = 1, 2


def title_family(look: Look) -> str:
    return look.seeds.display if look.seeds.display != DEFAULT_FAMILY else OFFICE_FAMILY


def stand_in_kind(family_name: str) -> int:
    family = shipped_family(family_name)
    return ROMAN if family is not None and family.role == SERIF_BODY else SWISS


def theme_part(look: Look) -> bytes:
    theme = etree.fromstring(theme_xml.encode("utf-8"))
    paint_scheme(theme.find(f".//{DRAWING_NAMESPACE}clrScheme"), look.theme_colors(look.print))
    set_title_family(theme.find(f".//{DRAWING_NAMESPACE}fontScheme/{DRAWING_NAMESPACE}majorFont"), title_family(look))
    return etree.tostring(theme, xml_declaration=True, encoding="UTF-8", standalone=True)


def paint_scheme(scheme, colors: dict[str, str]) -> None:
    scheme.set("name", SCHEME_NAME)
    for slot, color in colors.items():
        element = scheme.find(f"{DRAWING_NAMESPACE}{slot}")
        for child in list(element):
            element.remove(child)
        etree.SubElement(element, f"{DRAWING_NAMESPACE}srgbClr", val=color)


def set_title_family(major_font, family: str) -> None:
    major_font.find(f"{DRAWING_NAMESPACE}latin").set("typeface", family)
    if family == OFFICE_FAMILY:
        return
    major_font.find(f"{DRAWING_NAMESPACE}ea").set("typeface", family)
    major_font.find(f"{DRAWING_NAMESPACE}font[@script='{KOREAN_SCRIPT}']").set("typeface", family)
