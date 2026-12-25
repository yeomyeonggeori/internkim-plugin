from __future__ import annotations

from dataclasses import dataclass
import html
import json
import pathlib
import zipfile

from core.image_formats import SVG_BLIP_NAMESPACE
from deck.pptx_export.charts import ChartPart, chart_count, chart_frames_xml, chart_relationships_xml, chart_text_styles, slide_chart_parts, write_chart_parts
from deck.pptx_export.drawing_fonts import slide_with_drawable_runs
from deck.pptx_export.tables import cell_blocks, table_count, table_frames_xml
from fonts.pptx_embedding import run_font
from deck.pptx_export.notes import noted_slide_numbers, notes_relationship_xml, write_notes_parts
from deck.pptx_export.canvas import PRESENTATION_HEIGHT_EMU, PRESENTATION_WIDTH_EMU, xml_document
from deck.pptx_export.layouts import COVER_LAYOUT, PAGE_LAYOUT
from deck.pptx_export.package import slide_document, write_pptx_static_files
from deck.pptx_export.shapes import connectors_xml as slide_connectors_xml, shape_xml
from deck.pptx_export.theme import DeckTheme
from deck.pptx_export.text import SlideScale, TextContext, language_tag, text_box_xml
from fonts.truetype import TrueTypeFace


TEXT_LAYERS_DIRECTORY_NAME = "pptx-layers"
LAYOUT_FILE_NAME = "layout.json"
HYPERLINK_RELATIONSHIP_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
IMAGE_RELATIONSHIP_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
SVG_BLIP_EXTENSION_URI = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
FIRST_LINK_RELATIONSHIP_NUMBER = 4
FIRST_SHAPE_ID = 3
TITLE_ROLES = ("cover", "title")


@dataclass(frozen=True)
class TextLayers:
    language: str
    slides: list[dict]
    background_paths: list[pathlib.Path]
    directory: pathlib.Path


@dataclass(frozen=True)
class EditablePptx:
    text_box_count: int
    shape_count: int
    connector_count: int
    chart_count: int
    table_count: int
    drawing_count: int
    boxes_kept_as_picture: int
    embedded_typefaces: tuple[str, ...]
    unembedded_families: tuple[str, ...]
    picture_texts: tuple[str, ...]


def text_layers_path(review_path: pathlib.Path) -> pathlib.Path:
    return review_path / TEXT_LAYERS_DIRECTORY_NAME


def read_text_layers(review_path: pathlib.Path, slide_count: int) -> TextLayers | None:
    layers_path = text_layers_path(review_path)
    layout_path = layers_path / LAYOUT_FILE_NAME
    if not layout_path.exists():
        return None
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    background_paths = [layers_path / f"background.{number:03}.png" for number in range(1, slide_count + 1)]
    if len(layout["slides"]) != slide_count or not all(path.exists() for path in background_paths):
        return None
    slides = [slide_with_drawable_runs(slide) for slide in layout["slides"]]
    return TextLayers(layout.get("language", ""), slides, background_paths, layers_path)


def write_editable_pptx(layers: TextLayers, notes: list[str], pptx_path: pathlib.Path, theme: DeckTheme) -> EditablePptx:
    runs = [run for slide in layers.slides for run in text_runs_of(slide)]
    styled_text = runs + chart_text_styles(layers.slides)
    faces = used_faces(styled_text)
    context_language = language_tag(layers.language)
    with zipfile.ZipFile(pptx_path, "w", zipfile.ZIP_DEFLATED) as archive:
        write_pptx_static_files(archive, len(layers.slides), noted_slide_numbers(notes), theme, tuple(faces), chart_count(layers.slides), drawing_count(layers.slides) > 0)
        write_notes_parts(archive, notes, theme)
        first_chart_number = 1
        for number, (slide, background_path) in enumerate(zip(layers.slides, layers.background_paths), start=1):
            first_chart_number += write_slide(archive, number, slide, background_path, context_language, bool(notes[number - 1]), first_chart_number, layers.directory, theme)
    return EditablePptx(
        text_box_count=sum(len(free_blocks(slide)) for slide in layers.slides),
        shape_count=sum(len(slide["shapes"]) for slide in layers.slides),
        connector_count=sum(len(slide.get("connectors", [])) for slide in layers.slides),
        chart_count=chart_count(layers.slides),
        table_count=table_count(layers.slides),
        drawing_count=drawing_count(layers.slides),
        boxes_kept_as_picture=sum(slide["boxesKeptAsPicture"] for slide in layers.slides),
        embedded_typefaces=tuple(face.family for face in faces),
        unembedded_families=unembedded_families(styled_text),
        picture_texts=tuple(text for slide in layers.slides for text in slide["pictureTexts"]),
    )


def write_slide(archive: zipfile.ZipFile, number: int, slide: dict, background_path: pathlib.Path, language: str, has_notes: bool, first_chart_number: int, layers_directory: pathlib.Path, theme: DeckTheme) -> int:
    links = slide_link_ids(slide)
    scale = SlideScale(slide["width"], slide["height"])
    context = TextContext(scale, language, links)
    shapes = slide["shapes"]
    connectors = slide.get("connectors", [])
    blocks = free_blocks(slide)
    tables = slide.get("tables", [])
    first_connector_id = FIRST_SHAPE_ID + len(shapes)
    first_text_box_id = first_connector_id + len(connectors)
    first_table_id = first_text_box_id + len(blocks)
    first_chart_id = first_table_id + len(tables)
    charts = slide_chart_parts(slide.get("charts", []), first_chart_number, FIRST_LINK_RELATIONSHIP_NUMBER + len(links))
    drawings = slide_drawing_parts(slide.get("drawings", []), number, FIRST_LINK_RELATIONSHIP_NUMBER + len(links) + len(charts))
    boxes = "".join(shape_xml(shape_id, shape, scale) for shape_id, shape in enumerate(shapes, start=FIRST_SHAPE_ID))
    boxes += slide_connectors_xml(connectors, shapes, FIRST_SHAPE_ID, scale)
    text_boxes = "".join(theme.referenced(text_box_xml(shape_id, block, context), block.get("role") in TITLE_ROLES) for shape_id, block in enumerate(blocks, start=first_text_box_id))
    table_frames = table_frames_xml(tables, cell_blocks(slide["blocks"]), first_table_id, context)
    ground = flat_color(background_path)
    if ground is None:
        archive.write(background_path, f"ppt/media/background{number}.png")
    pictures = drawing_pictures_xml(drawings, first_chart_id + len(charts), scale)
    archive.writestr(f"ppt/slides/slide{number}.xml", theme.referenced(slide_document(("" if ground else background_picture_xml()) + boxes + pictures + text_boxes + table_frames + chart_frames_xml(charts, first_chart_id, context), background_xml(ground))))
    archive.writestr(f"ppt/slides/_rels/slide{number}.xml.rels", slide_relationships_xml(number, slide_layout(blocks), has_notes, ground is None, links, charts, drawings))
    write_chart_parts(archive, charts, context, theme)
    write_drawing_media(archive, drawings, layers_directory)
    return len(charts)


@dataclass(frozen=True)
class DrawingPart:
    name: str
    box: dict
    sources: dict[str, str]
    media: dict[str, str]
    relationship_ids: dict[str, str]


def drawing_count(slides: list[dict]) -> int:
    return sum(len(slide.get("drawings", [])) for slide in slides)


def slide_drawing_parts(drawings: list[dict], slide_number: int, first_relationship_number: int) -> list[DrawingPart]:
    return [
        DrawingPart(
            name=drawing["name"],
            box=drawing["box"],
            sources={kind: drawing[kind] for kind in ("png", "svg")},
            media={kind: f"drawing{slide_number}_{index}.{kind}" for kind in ("png", "svg")},
            relationship_ids={kind: f"rId{first_relationship_number + 2 * (index - 1) + offset}" for offset, kind in enumerate(("png", "svg"))},
        )
        for index, drawing in enumerate(drawings, start=1)
    ]


def drawing_pictures_xml(drawings: list[DrawingPart], first_shape_id: int, scale: SlideScale) -> str:
    return "".join(drawing_picture_xml(shape_id, drawing, scale) for shape_id, drawing in enumerate(drawings, start=first_shape_id))


def drawing_picture_xml(shape_id: int, drawing: DrawingPart, scale: SlideScale) -> str:
    box = drawing.box
    return (
        f'<p:pic><p:nvPicPr><p:cNvPr id="{shape_id}" name="Drawing {html.escape(drawing.name)}" descr="{html.escape(drawing.name)}"/>'
        '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        f'<p:blipFill><a:blip r:embed="{drawing.relationship_ids["png"]}"><a:extLst><a:ext uri="{SVG_BLIP_EXTENSION_URI}">'
        f'<asvg:svgBlip xmlns:asvg="{SVG_BLIP_NAMESPACE}" r:embed="{drawing.relationship_ids["svg"]}"/></a:ext></a:extLst></a:blip>'
        '<a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm><a:off x="{scale.x(box["left"])}" y="{scale.y(box["top"])}"/>'
        f'<a:ext cx="{scale.x(box["right"] - box["left"])}" cy="{scale.y(box["bottom"] - box["top"])}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
    )


def drawing_relationships_xml(drawings: list[DrawingPart]) -> str:
    return "".join(
        f'<Relationship Id="{drawing.relationship_ids[kind]}" Type="{IMAGE_RELATIONSHIP_TYPE}" Target="../media/{drawing.media[kind]}"/>'
        for drawing in drawings
        for kind in ("png", "svg")
    )


def write_drawing_media(archive: zipfile.ZipFile, drawings: list[DrawingPart], layers_directory: pathlib.Path) -> None:
    for drawing in drawings:
        for kind in ("png", "svg"):
            archive.write(layers_directory / drawing.sources[kind], f"ppt/media/{drawing.media[kind]}")


def free_blocks(slide: dict) -> list[dict]:
    return [block for block in slide["blocks"] if not block.get("cell")]


def flat_color(background_path: pathlib.Path) -> str | None:
    from PIL import Image

    with Image.open(background_path) as image:
        channels = image.convert("RGB").getextrema()
    return "".join(f"{lowest:02X}" for lowest, _ in channels) if all(lowest == highest for lowest, highest in channels) else None


def background_xml(ground: str | None) -> str:
    return f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{ground}"></a:srgbClr></a:solidFill><a:effectLst/></p:bgPr></p:bg>' if ground else ""


def slide_layout(blocks: list[dict]) -> int:
    return COVER_LAYOUT if any(block.get("role") == "cover" for block in blocks) else PAGE_LAYOUT


def background_picture_xml() -> str:
    return (
        '<p:pic><p:nvPicPr><p:cNvPr id="2" name="Hybrid Background"/><p:cNvPicPr><a:picLocks noGrp="1" noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        '<p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{PRESENTATION_WIDTH_EMU}" cy="{PRESENTATION_HEIGHT_EMU}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
    )


def slide_link_ids(slide: dict) -> dict[str, str]:
    hrefs = dict.fromkeys(run["href"] for run in text_runs_of(slide) if run.get("href"))
    return {href: f"rId{number}" for number, href in enumerate(hrefs, start=FIRST_LINK_RELATIONSHIP_NUMBER)}


def slide_relationships_xml(number: int, layout: int, has_notes: bool, has_picture: bool, links: dict[str, str], charts: list[ChartPart], drawings: list[DrawingPart]) -> str:
    picture_relationship = f'<Relationship Id="rId2" Type="{IMAGE_RELATIONSHIP_TYPE}" Target="../media/background{number}.png"/>' if has_picture else ""
    notes_relationship = notes_relationship_xml(number, "rId3") if has_notes else ""
    link_relationships = "".join(
        f'<Relationship Id="{relationship_id}" Type="{HYPERLINK_RELATIONSHIP_TYPE}" Target="{html.escape(href)}" TargetMode="External"/>'
        for href, relationship_id in links.items()
    )
    return xml_document(
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout{layout}.xml"/>'
        f"{picture_relationship}{notes_relationship}{link_relationships}{chart_relationships_xml(charts)}{drawing_relationships_xml(drawings)}</Relationships>"
    )


def text_runs_of(slide: dict) -> list[dict]:
    return [run for block in slide["blocks"] for paragraph in block["paragraphs"] for run in paragraph["runs"] if not run.get("isBreak")]


def used_faces(runs: list[dict]) -> list[TrueTypeFace]:
    faces = {}
    for run in runs:
        face = run_font(run["fontFamily"], run["fontWeight"]).embedded_face
        if face is not None:
            faces[(face.family, face.subfamily)] = face
    return sorted(faces.values(), key=lambda face: face.weight)


def unembedded_families(runs: list[dict]) -> tuple[str, ...]:
    return tuple(sorted({run["fontFamily"] for run in runs if run_font(run["fontFamily"], run["fontWeight"]).embedded_face is None}))

