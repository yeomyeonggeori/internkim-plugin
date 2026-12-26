from __future__ import annotations

from docx.opc.constants import RELATIONSHIP_TYPE
from lxml import etree

from core.office_theme import OFFICE_THEME


DRAWING_MAIN = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def theme_root(document_part):
    part = next((relationship.target_part for relationship in document_part.rels.values() if relationship.reltype == RELATIONSHIP_TYPE.THEME), None)
    return etree.fromstring(part.blob) if part is not None else None


def theme_colors(document_part) -> dict[str, str]:
    root = theme_root(document_part)
    if root is None:
        return OFFICE_THEME
    elements = {slot: root.find(f".//{DRAWING_MAIN}{slot}") for slot in OFFICE_THEME}
    colors = {slot: next((child.get("lastClr") or child.get("val") for child in element), None) for slot, element in elements.items() if element is not None}
    return OFFICE_THEME | {slot: color for slot, color in colors.items() if color}
