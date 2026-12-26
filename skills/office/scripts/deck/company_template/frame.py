from __future__ import annotations

from deck.company_template.layouts import CONTENT, COVER_TITLE, FOOT_KINDS, SAID_KINDS, TITLE, ChosenLayouts
from deck.company_template.places import pixel_box, text_place
from deck.company_template.probes import placeholder_in
from deck.company_template.template import SlideMeasure
from deck.page_frame import PAGE_HEIGHT, PageFrame, PixelBox
from powerpoint.model.geometry import local_box
from powerpoint.model.inheritance import slide_context


PHOTO_SHARE, SPACE_SIDE = 0.4, 360
FOOT_GAP, LOWEST_FOOT_LINE = 12, 860
NARROWEST_BODY, SHORTEST_BODY = 700, 380


def page_frame(presentation, layouts: ChosenLayouts, measure: SlideMeasure) -> PageFrame | None:
    slide = presentation.slides.add_slide(layouts.content or layouts.page)
    context = slide_context(presentation, slide)
    held = placeholder_in(slide, (CONTENT, *SAID_KINDS))
    held = held if held is not None else placeholder_in(slide.slide_layout.slide_master, SAID_KINDS)
    if held is None:
        return None
    title = text_place(context, placeholder_in(slide, (TITLE, COVER_TITLE)), measure, "").box
    region = text_place(context, held, measure, "").inner
    top = max(region.top, title.bottom) if title.top < region.top else region.top
    foot_line = min(region.bottom, LOWEST_FOOT_LINE, *(foot - FOOT_GAP for foot in foot_tops(layouts.page, context, measure)))
    return framed(measure, region, top, foot_line) if region.width >= NARROWEST_BODY and foot_line - top >= SHORTEST_BODY else None


def framed(measure: SlideMeasure, region: PixelBox, top: float, foot_line: float) -> PageFrame:
    photo_width = round(region.width * PHOTO_SHARE)
    photo = PixelBox(region.right - photo_width, top, photo_width, foot_line - top)
    return PageFrame(measure.pixels_wide, region.left, region.right, top, foot_line, photo, PixelBox(region.right - SPACE_SIDE, top, SPACE_SIDE, SPACE_SIDE))


def foot_tops(layout, context, measure: SlideMeasure) -> list[float]:
    placed = (placeholder_in(layout, (kind,)) for kind in FOOT_KINDS)
    tops = [pixel_box(measure, local_box(element, context)).top for element in placed if element is not None]
    return [top for top in tops if top > PAGE_HEIGHT / 2]
