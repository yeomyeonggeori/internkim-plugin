from __future__ import annotations

from dataclasses import dataclass

from pptx.oxml.ns import qn


FOOT_KINDS = ("dt", "ftr", "sldNum")
TITLE, COVER_TITLE, CONTENT = "title", "ctrTitle", "obj"
COVER_LAYOUT, SECTION_LAYOUT, CONTENT_LAYOUT = "title", "secHead", "obj"
SAID_KINDS = ("subTitle", "body")


@dataclass(frozen=True)
class ChosenLayouts:
    page: object
    cover: object
    statement: object | None
    content: object | None


def layout_kind(layout) -> str:
    return layout._element.get("type", "")


def content_kinds(layout) -> list[str]:
    kinds = (placeholder.get("type", CONTENT) for placeholder in layout._element.iter(qn("p:ph")))
    return [kind for kind in kinds if kind not in FOOT_KINDS]


def is_cover(layout) -> bool:
    return COVER_TITLE in content_kinds(layout) or layout_kind(layout) == COVER_LAYOUT


def first_of(layouts: list, holds) -> object | None:
    return next((layout for layout in layouts if holds(layout)), None)


def chosen_layouts(presentation) -> ChosenLayouts | None:
    return next((chosen for master in presentation.slide_masters if (chosen := layouts_of(master))), None)


def layouts_of(master) -> ChosenLayouts | None:
    layouts = list(master.slide_layouts)
    titled = [layout for layout in layouts if TITLE in content_kinds(layout) and not is_cover(layout) and layout_kind(layout) != SECTION_LAYOUT]
    if not titled:
        return None
    content = first_of(titled, lambda layout: layout_kind(layout) == CONTENT_LAYOUT) or first_of(titled, lambda layout: len(content_kinds(layout)) == 2)
    page = first_of(titled, lambda layout: content_kinds(layout) == [TITLE]) or content or titled[0]
    statement = first_of(layouts, lambda layout: layout_kind(layout) == SECTION_LAYOUT and sorted(content_kinds(layout)) == ["body", TITLE])
    return ChosenLayouts(page, first_of(layouts, is_cover) or page, statement, content)
