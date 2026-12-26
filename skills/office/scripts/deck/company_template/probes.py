from __future__ import annotations

from pptx.oxml.ns import qn

from powerpoint.model.sections import SECTION_LIST_TAG, remove_from_custom_shows
from powerpoint.model.shape_kinds import placeholder_type


def remove_slides(presentation) -> None:
    element, identifiers = presentation.part._element, presentation.slides._sldIdLst
    for identifier in list(identifiers):
        relationship = identifier.get(qn("r:id"))
        remove_from_custom_shows(element, relationship)
        presentation.part.drop_rel(relationship)
        identifiers.remove(identifier)
    for sections in list(element.iter(SECTION_LIST_TAG)):
        extension = sections.getparent()
        extension.getparent().remove(extension)


def placeholder_in(owner, kinds: tuple[str, ...]):
    return next((shape._element for shape in owner.placeholders if placeholder_type(shape._element) in kinds), None)


def text_of(element) -> str:
    return "".join(node.text or "" for node in element.iter(qn("a:t"))).strip()
