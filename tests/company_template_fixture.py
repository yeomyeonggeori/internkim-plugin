from __future__ import annotations

import io
from pathlib import Path

from lxml import etree
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Emu


WIDE, STANDARD, LETTER_SHAPED = (12192000, 6858000), (9144000, 6858000), (9906000, 6858000)
COLORS = {"dk1": "1B1F2A", "lt1": "FFFFFF", "dk2": "0B3D5C", "lt2": "EEF2F5", "accent1": "00799E", "accent2": "E07A1F", "accent3": "5B8C3E", "accent4": "A23B72", "accent5": "6C757D", "accent6": "C9A227"}
COVER_SIZES = {"ctrTitle": 4400, "subTitle": 2000}
OLD_SLIDE_TEXT = "An old slide of the template"


def company_template(path: Path, size: tuple[int, int] = WIDE, font: str = "맑은 고딕", colors: dict[str, str] | None = None) -> Path:
    presentation = Presentation()
    resize(presentation, size)
    master = presentation.slide_masters[0]
    set_theme(master, COLORS | (colors or {}), font)
    set_places(master, size)
    draw_furniture(master, size)
    old = presentation.slides.add_slide(presentation.slide_layouts[5])
    old.shapes.title.text = OLD_SLIDE_TEXT
    presentation.save(str(path))
    return path


def resize(presentation, size: tuple[int, int]) -> None:
    across = size[0] / presentation.slide_width
    presentation.slide_width, presentation.slide_height = (Emu(length) for length in size)
    master = presentation.slide_masters[0]
    for owner in (master, *master.slide_layouts):
        for transform in owner._element.iter(qn("a:xfrm")):
            for node, name in ((transform.find(qn("a:off")), "x"), (transform.find(qn("a:ext")), "cx")):
                node.set(name, str(round(int(node.get(name)) * across)))


def set_theme(master, colors: dict[str, str], font: str) -> None:
    part = next(relationship.target_part for relationship in master.part.rels.values() if relationship.reltype.endswith("/theme"))
    theme = etree.fromstring(part.blob)
    for slot, color in colors.items():
        held = next(theme.iter(qn(f"a:{slot}")))
        for child in list(held):
            held.remove(child)
        etree.SubElement(held, qn("a:srgbClr")).set("val", color)
    for scheme in ("a:majorFont", "a:minorFont"):
        for script in ("a:latin", "a:ea"):
            next(theme.iter(qn(scheme))).find(qn(script)).set("typeface", font)
    part._blob = etree.tostring(theme, xml_declaration=True, encoding="UTF-8", standalone=True)


def set_places(master, size: tuple[int, int]) -> None:
    width, height = size
    places = {"title": (0.05, 0.05, 0.72, 0.11), "body": (0.05, 0.2, 0.9, 0.68)}
    for shape in master.placeholders:
        kind = shape._element.ph.get("type")
        if kind in places:
            left, top, across, down = places[kind]
            shape.left, shape.top, shape.width, shape.height = (Emu(round(value)) for value in (left * width, top * height, across * width, down * height))
    style = master._element.find(f"{qn('p:txStyles')}/{qn('p:titleStyle')}/{qn('a:lvl1pPr')}")
    style.set("algn", "l")
    properties = style.find(qn("a:defRPr"))
    properties.set("sz", "2800")
    properties.set("b", "1")
    properties.find(f"{qn('a:solidFill')}/{qn('a:schemeClr')}").set("val", "tx2")
    cover = master.slide_layouts[0]
    cover._element.find(qn("p:cSld")).insert(0, parse_xml(f'<p:bg {nsdecls("p", "a")}><p:bgPr><a:solidFill><a:schemeClr val="tx2"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'))
    for shape in cover.placeholders:
        if shape._element.ph.get("type") in ("ctrTitle", "subTitle"):
            shape._element.find(f"{qn('p:txBody')}/{qn('a:lstStyle')}").clear()
            shape._element.find(f"{qn('p:txBody')}/{qn('a:lstStyle')}").append(parse_xml(f'<a:lvl1pPr {nsdecls("a")} marL="0" indent="0" algn="l"><a:buNone/><a:defRPr sz="{COVER_SIZES[shape._element.ph.get("type")]}"><a:solidFill><a:schemeClr val="bg1"/></a:solidFill></a:defRPr></a:lvl1pPr>'))


def draw_furniture(master, size: tuple[int, int]) -> None:
    width, height = size
    tree = master.shapes._spTree
    helper = Presentation()
    helper.slide_width, helper.slide_height = Emu(width), Emu(height)
    shapes = helper.slides.add_slide(helper.slide_layouts[6]).shapes
    band = shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Emu(round(width * 0.012)), Emu(height))
    band.fill.solid()
    band.fill.fore_color.rgb = RGBColor.from_string(COLORS["accent2"])
    band.line.fill.background()
    tree.insert(2, band._element)
    image, relationship = master.part.get_or_add_image_part(logo_picture())
    tree.append(parse_xml(
        f'<p:pic {nsdecls("p", "a", "r")}><p:nvPicPr><p:cNvPr id="90" name="Logo"/><p:cNvPicPr/><p:nvPr userDrawn="1"/></p:nvPicPr>'
        f'<p:blipFill><a:blip r:embed="{relationship}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm><a:off x="{round(width * 0.85)}" y="{round(height * 0.06)}"/><a:ext cx="{round(height * 0.16)}" cy="{round(height * 0.06)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
    ))


def logo_picture() -> io.BytesIO:
    image = Image.new("RGBA", (480, 180), (255, 255, 255, 0))
    drawing = ImageDraw.Draw(image)
    drawing.ellipse((0, 0, 180, 180), fill=(224, 122, 31, 255))
    drawing.rectangle((220, 60, 480, 120), fill=(0, 121, 158, 255))
    held = io.BytesIO()
    image.save(held, format="PNG")
    held.seek(0)
    return held
