from __future__ import annotations

import copy
from pathlib import Path

from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Emu

from deck.company_template.layouts import COVER_TITLE, SAID_KINDS, TITLE
from deck.company_template.places import write_texts
from deck.company_template.probes import placeholder_in, remove_slides
from deck.company_template.template import Template, TemplatePage, TextPlace
from deck.compose.forms import Page
from deck.deck_photos import focal_point
from deck.page_frame import PixelBox
from powerpoint.model.relationships import partname_template, relationship_ids, rewrite_relationship_ids
from powerpoint.model.shape_kinds import non_visual_properties, placeholder_of
from powerpoint.operations.footers import footer_shape


GROUND_PICTURE = "Hybrid Background"
CARRIED_IDENTIFIERS_START = 100
LAYOUT_PARTS = (qn("p:nvGrpSpPr"), qn("p:grpSpPr"), qn("p:extLst"))


def write_on_template(built_path: Path, template: Template, pages: list[tuple[str, Page]]) -> None:
    built, target = Presentation(str(built_path)), Presentation(str(template.path))
    remove_slides(target)
    layouts = {str(layout.part.partname): layout for master in target.slide_masters for layout in master.slide_layouts}
    for (name, page), drawn in zip(pages, built.slides, strict=True):
        held = template.pages[name]
        slide = target.slides.add_slide(layouts[held.layout_part])
        fill_places(slide, page, held, template)
        carry_drawn_shapes(drawn, slide)
        if page.photo:
            place_photo(slide, page.photo, template)
        if page.notes:
            slide.notes_slide.notes_text_frame.text = page.notes
    target.core_properties.title = pages[0][1].title
    target.save(str(built_path))


def fill_places(slide, page: Page, held: TemplatePage, template: Template) -> None:
    title, said = placeholder_in(slide, (TITLE, COVER_TITLE)), placeholder_in(slide, SAID_KINDS) if held.said else None
    fill(title, held.title, (page.written_title,), template)
    if said is not None and page.said_beside_the_title:
        fill(said, held.said, page.said_beside_the_title, template)
    for shape in list(slide.placeholders):
        if not shape.has_text_frame or not shape.text_frame.text:
            shape._element.getparent().remove(shape._element)
    if held.footer:
        slide.shapes._spTree.append(footer_shape(None, slide, "ftr", held.footer_text))
    if held.number:
        slide.shapes._spTree.append(footer_shape(None, slide, "sldNum", str(slide_number(slide))))


def fill(element, place: TextPlace, texts: tuple[str, ...], template: Template) -> None:
    share = template.share_that_fits(place, texts)
    write_texts(element, texts, place.points * share if share < 1 else None)


def slide_number(slide) -> int:
    return len(slide.part.package.presentation_part.presentation.slides)


def carry_drawn_shapes(drawn, slide) -> None:
    tree = slide.shapes._spTree
    for element in drawn.shapes._spTree:
        if element.tag in LAYOUT_PARTS or placeholder_of(element) is not None or non_visual_properties(element)[0].get("name") == GROUND_PICTURE:
            continue
        carried = copy.deepcopy(element)
        renumber(carried)
        carry_parts(drawn.part, slide.part, carried)
        tree.append(carried)


def renumber(element) -> None:
    for node in element.iter(qn("p:cNvPr"), qn("a:stCxn"), qn("a:endCxn")):
        node.set("id", str(int(node.get("id")) + CARRIED_IDENTIFIERS_START))


def carry_parts(source, target, element) -> None:
    mapping = {}
    for identifier in dict.fromkeys(relationship_ids(element)):
        relationship = source.rels[identifier]
        if relationship.is_external:
            mapping[identifier] = target.relate_to(relationship.target_ref, relationship.reltype, is_external=True)
        else:
            mapping[identifier] = target.relate_to(named_in(target.package, relationship.target_part), relationship.reltype)
    rewrite_relationship_ids(element, mapping)


def named_in(package, part):
    part.partname = package.next_partname(partname_template(part.partname))
    for relationship in part.rels.values():
        if not relationship.is_external:
            named_in(package, relationship.target_part)
    return part


def place_photo(slide, path: str, template: Template) -> None:
    box, emu = template.frame.photo, 1 / template.measure.pixels_per_emu
    picture = slide.shapes.add_picture(path, *(Emu(round(value * emu)) for value in (box.left, box.top, box.width, box.height)))
    crop_to(picture, box, focal_point(Path(path)))


def crop_to(picture, box: PixelBox, focus: tuple[int, int]) -> None:
    wide, tall = picture.image.size
    scale = max(box.width / wide, box.height / tall)
    across, down = 1 - box.width / (wide * scale), 1 - box.height / (tall * scale)
    picture.crop_left, picture.crop_right = across * focus[0] / 100, across * (1 - focus[0] / 100)
    picture.crop_top, picture.crop_bottom = down * focus[1] / 100, down * (1 - focus[1] / 100)
