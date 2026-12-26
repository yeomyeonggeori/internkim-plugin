from __future__ import annotations

from dataclasses import dataclass

from pptx.oxml.ns import qn

from core.units import DEFAULT_TEXT_INSETS
from powerpoint.model.text_measure import autofit_scale


CELL_MARGINS = {"lIns": "marL", "rIns": "marR", "tIns": "marT", "bIns": "marB"}


@dataclass(frozen=True)
class BodyLayout:
    insets: dict
    anchor: str
    wraps: bool
    font_scale: float
    spacing_reduction: float


def body_layout(body, inherited_bodies: list, cell_properties=None) -> BodyLayout:
    candidates = [body.find(qn("a:bodyPr")), *(inherited.find(qn("a:bodyPr")) for inherited in inherited_bodies)]
    candidates = [candidate for candidate in candidates if candidate is not None]

    def attribute(name: str, default: str) -> str:
        return next((candidate.get(name) for candidate in candidates if candidate.get(name) is not None), default)
    insets = {name: int(attribute(name, str(default))) for name, default in DEFAULT_TEXT_INSETS.items()}
    anchor = attribute("anchor", "t")
    if cell_properties is not None:
        insets = {inset: int(cell_properties.get(margin, str(DEFAULT_TEXT_INSETS[inset]))) for inset, margin in CELL_MARGINS.items()}
        anchor = cell_properties.get("anchor", "t")
    font_scale, spacing_reduction = autofit_scale(candidates[0]) if candidates else (1.0, 0.0)
    return BodyLayout(insets, anchor, attribute("wrap", "square") != "none", font_scale, spacing_reduction)


def shape_body_layout(context, shape_element) -> BodyLayout:
    inherited = [inherited_element.find(qn("p:txBody")) for _, inherited_element in context.placeholder_chain(shape_element)]
    return body_layout(shape_element.find(qn("p:txBody")), [body for body in inherited if body is not None])
