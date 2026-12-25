from __future__ import annotations

from lxml import etree
from openpyxl.writer.theme import theme_xml

from look.derive import Look
from sheet.preview.colors import DRAWING_NAMESPACE


SCHEME_NAME = "Look"


def theme_part(look: Look) -> bytes:
    theme = etree.fromstring(theme_xml.encode("utf-8"))
    paint_scheme(theme.find(f".//{DRAWING_NAMESPACE}clrScheme"), look.theme_colors(look.print))
    set_titles_in_the_body_font(theme.find(f".//{DRAWING_NAMESPACE}fontScheme"))
    return etree.tostring(theme, xml_declaration=True, encoding="UTF-8", standalone=True)


def paint_scheme(scheme, colors: dict[str, str]) -> None:
    scheme.set("name", SCHEME_NAME)
    for slot, color in colors.items():
        element = scheme.find(f"{DRAWING_NAMESPACE}{slot}")
        for child in list(element):
            element.remove(child)
        etree.SubElement(element, f"{DRAWING_NAMESPACE}srgbClr", val=color)


def set_titles_in_the_body_font(fonts) -> None:
    title, body = (fonts.find(f"{DRAWING_NAMESPACE}{name}/{DRAWING_NAMESPACE}latin") for name in ("majorFont", "minorFont"))
    title.set("typeface", body.get("typeface"))
