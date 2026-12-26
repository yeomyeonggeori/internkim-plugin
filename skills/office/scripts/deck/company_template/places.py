from __future__ import annotations

import copy
import functools

from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn

from core.text_script import has_east_asian
from core.units import EMU_PER_POINT
from core.xml_text import text_content
from deck.company_template.template import SlideMeasure, TextPlace
from deck.page_frame import PixelBox
from fonts.measure import font_face, line_height_points
from powerpoint.model.geometry import Box, local_box
from powerpoint.model.style import paragraph_chain, run_style
from powerpoint.model.text_measure import line_spacing, paragraph_extent
from powerpoint.preview.text import body_layout, paragraph_text_attribute


SHARES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
INSET_ORDER = ("tIns", "rIns", "bIns", "lIns")
HUNDREDTHS = 100


def pixel_box(measure: SlideMeasure, box: Box) -> PixelBox:
    return PixelBox(*(measure.pixels(value) for value in (box.x, box.y, box.w, box.h)))


def text_place(context, element, measure: SlideMeasure, sample: str) -> TextPlace:
    body = element.find(qn("p:txBody"))
    paragraph = body.find(qn("a:p"))
    style, chain = run_style(context, element, paragraph, None), paragraph_chain(context, element, paragraph)
    inherited = [held for _, tree in context.placeholder_chain(element) if (held := tree.find(qn("p:txBody"))) is not None]
    layout = body_layout(context, element, body, inherited)
    font, points, is_bold = str(style.font_for(sample).value), float(style.size.value), bool(style.bold.value)
    return TextPlace(
        box=pixel_box(measure, local_box(element, context)),
        insets=tuple(measure.pixels(layout.insets[name]) for name in INSET_ORDER),
        anchor=layout.anchor,
        alignment=paragraph_text_attribute(chain, "algn", "l"),
        points=points,
        size=measure.pixels(points * EMU_PER_POINT),
        is_bold=is_bold,
        color=str(style.color.value),
        line_height=line_height_share(font, points, is_bold, chain, sample),
        font=font,
        element=element,
        context=context,
    )


def line_height_share(font: str, points: float, is_bold: bool, chain: list, sample: str) -> float:
    mode, amount = line_spacing(chain, 0.0)
    natural = line_height_points(font_face(font, is_bold), points, sample) / points
    return amount / points if mode == "points" else natural * amount


@functools.lru_cache(maxsize=512)
def fitted_share(place: TextPlace, texts: tuple[str, ...], measure: SlideMeasure, widening: float) -> float:
    named, drawn = copy.deepcopy(place.element), copy.deepcopy(place.element)
    write_texts(named, texts)
    write_texts(drawn, texts, typeface=place.face.family.name)
    width, height = measure.points(place.inner.width) / (1 + widening), measure.points(place.inner.height)
    return next((share for share in SHARES if max(height_at(share, element, place.context, width) for element in (named, drawn)) <= height), SHARES[-1])


def height_at(share: float, element, context, width: float) -> float:
    return sum(paragraph_extent(context, element, paragraph, width, True, share, 0.0, set())[0] for paragraph in element.iter(qn("a:p")))


def write_texts(element, texts: tuple[str, ...], points: float | None = None, typeface: str = "") -> None:
    body = element.find(qn("p:txBody"))
    for paragraph in body.findall(qn("a:p")):
        body.remove(paragraph)
    size = f' sz="{round(points * HUNDREDTHS)}"' if points else ""
    fonts = f'<a:latin typeface="{typeface}"/><a:ea typeface="{typeface}"/>' if typeface else ""
    for text in texts:
        language = "ko-KR" if has_east_asian(text) else "en-US"
        body.append(parse_xml(f'<a:p {nsdecls("a")}><a:r><a:rPr lang="{language}"{size} dirty="0">{fonts}</a:rPr><a:t>{text_content(text)}</a:t></a:r></a:p>'))
