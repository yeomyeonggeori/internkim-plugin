from __future__ import annotations

from pptx.oxml.ns import qn

from core.units import EMU_PER_POINT
from fonts.measure import baseline_lift_points, ink_reach_points
from powerpoint.model.body_layout import BodyLayout, shape_body_layout
from powerpoint.model.geometry import Box, rotation_degrees
from powerpoint.model.line_box import baseline_depth
from powerpoint.model.style import paragraph_chain
from powerpoint.model.text_measure import Atom, LaidLine, LaidParagraph, laid_paragraph, line_width, trimmed


SHARE_OF_SPARE_ABOVE = {"t": 0.0, "ctr": 0.5, "b": 1.0}
SHARE_OF_SPARE_BEFORE = {"ctr": 0.5, "r": 1.0}


def text_ink(context, shape_element, box: Box) -> tuple[Box, ...]:
    if rotation_degrees(shape_element):
        return ()
    layout = shape_body_layout(context, shape_element)
    inner = inner_box(box, layout)
    paragraphs = shape_element.find(qn("p:txBody")).findall(qn("a:p"))
    laid = [laid_paragraph(context, shape_element, paragraph, inner.w / EMU_PER_POINT, layout.wraps, layout.font_scale, layout.spacing_reduction, set()) for paragraph in paragraphs]
    top = inner.y / EMU_PER_POINT + (inner.h / EMU_PER_POINT - sum(one.height for one in laid)) * SHARE_OF_SPARE_ABOVE.get(layout.anchor, 0.0)
    drawn = []
    for paragraph, one in zip(paragraphs, laid, strict=True):
        drawn += paragraph_ink(one, alignment_of(paragraph_chain(context, shape_element, paragraph)), inner, top)
        top += one.height
    return tuple(drawn)


def inner_box(box: Box, layout: BodyLayout) -> Box:
    left, top, right, bottom = (layout.insets[name] for name in ("lIns", "tIns", "rIns", "bIns"))
    return Box(box.x + left, box.y + top, box.w - left - right, box.h - top - bottom)


def alignment_of(chain: list) -> str:
    return next((level.paragraph_properties.get("algn") for level in chain if level.paragraph_properties.get("algn") is not None), "l")


def paragraph_ink(laid: LaidParagraph, alignment: str, inner: Box, top: float) -> list[Box]:
    boxes, line_top = [], top + laid.before
    for line in laid.lines:
        inked = [atom for atom in trimmed(line.atoms) if atom.face is not None and not atom.is_space]
        if inked:
            boxes.append(line_ink(line, inked, laid.spacing[0], alignment, inner, line_top))
        line_top += line.height
    return boxes


def line_ink(line: LaidLine, inked: list[Atom], spacing_mode: str, alignment: str, inner: Box, line_top: float) -> Box:
    baseline = line_top + baseline_depth(spacing_mode, line.height, max(baseline_lift_points(atom.face, atom.size, atom.text) for atom in inked))
    reaches = [ink_reach_points(atom.face, atom.size, atom.text) for atom in inked]
    above, below = max(reach[0] for reach in reaches), max(reach[1] for reach in reaches)
    width = line_width(line.atoms)
    left = inner.x / EMU_PER_POINT + line.left + (inner.w / EMU_PER_POINT - line.left - width) * SHARE_OF_SPARE_BEFORE.get(alignment, 0.0)
    return Box(*(round(value * EMU_PER_POINT) for value in (left, baseline - above, width, above + below)))
