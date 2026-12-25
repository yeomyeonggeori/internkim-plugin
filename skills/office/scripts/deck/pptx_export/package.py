from __future__ import annotations

import html
import zipfile

from core.office_theme import THEME_SLOTS
from core.units import EMU_PER_POINT
from deck.pptx_export.canvas import PRESENTATION_HEIGHT_EMU, PRESENTATION_WIDTH_EMU, xml_document
from deck.pptx_export.layouts import LAYOUTS, slide_layout_xml, slide_master_xml
from fonts.pptx_embedding import EmbeddedFont, RunFont, embedded_font_list_xml, embedded_fonts, font_relationships_xml
from deck.pptx_export.theme import DeckTheme
from fonts.truetype import TrueTypeFace, embedded_open_type


SLIDE_MASTER_RELATIONSHIP_ID = 2147483648
# ECMA-376 part 1, 20.1.4.1: each style list of a format scheme holds at least three entries
STYLES_PER_LIST = 3
PLACEHOLDER_FILL = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
PLACEHOLDER_LINE = f'<a:ln w="{EMU_PER_POINT}">{PLACEHOLDER_FILL}</a:ln>'


def write_pptx_static_files(archive: zipfile.ZipFile, slide_count: int, noted_slides: tuple[int, ...], theme: DeckTheme, embedded_faces: tuple[TrueTypeFace, ...] = (), chart_count: int = 0, has_vector_pictures: bool = False) -> None:
    fonts = embedded_fonts(list(embedded_faces), slide_count + 3)
    archive.writestr("[Content_Types].xml", content_types_xml(slide_count, noted_slides, len(LAYOUTS), bool(fonts), chart_count, has_vector_pictures))
    archive.writestr("_rels/.rels", package_relationships_xml())
    archive.writestr("docProps/core.xml", core_properties_xml(theme.title))
    archive.writestr("docProps/app.xml", app_properties_xml(slide_count))
    archive.writestr("ppt/presentation.xml", presentation_xml(slide_count, bool(noted_slides), fonts))
    archive.writestr("ppt/_rels/presentation.xml.rels", presentation_relationships_xml(slide_count, bool(noted_slides), fonts))
    archive.writestr("ppt/slideMasters/slideMaster1.xml", slide_master_xml(theme))
    archive.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", slide_master_relationships_xml(len(LAYOUTS)))
    for number, (name, kind, placeholders) in enumerate(LAYOUTS, start=1):
        archive.writestr(f"ppt/slideLayouts/slideLayout{number}.xml", slide_layout_xml(name, kind, placeholders, theme))
        archive.writestr(f"ppt/slideLayouts/_rels/slideLayout{number}.xml.rels", slide_layout_relationships_xml())
    archive.writestr("ppt/theme/theme1.xml", theme_xml(theme))
    for font in fonts:
        archive.writestr(font.part_name, embedded_open_type(font.face))


def content_types_xml(slide_count: int, noted_slides: tuple[int, ...], layout_count: int, has_fonts: bool = False, chart_count: int = 0, has_vector_pictures: bool = False) -> str:
    overrides = [
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        *(f'<Override PartName="/ppt/slideLayouts/slideLayout{number}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>' for number in range(1, layout_count + 1)),
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
    ]
    overrides.extend(
        f'<Override PartName="/ppt/slides/slide{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for index in range(1, slide_count + 1)
    )
    overrides.extend(notes_content_type_overrides(noted_slides))
    overrides.extend(
        f'<Override PartName="/ppt/charts/chart{number}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
        for number in range(1, chart_count + 1)
    )
    return xml_document(
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        + ('<Default Extension="svg" ContentType="image/svg+xml"/>' if has_vector_pictures else "")
        + ('<Default Extension="fntdata" ContentType="application/x-fontdata"/>' if has_fonts else "")
        + ('<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/>' if chart_count else "")
        + "".join(overrides)
        + "</Types>"
    )


def notes_content_type_overrides(noted_slides: tuple[int, ...]) -> list[str]:
    if not noted_slides:
        return []
    return [
        '<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>',
        '<Override PartName="/ppt/theme/theme2.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        *(
            f'<Override PartName="/ppt/notesSlides/notesSlide{number}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>'
            for number in noted_slides
        ),
    ]


def package_relationships_xml() -> str:
    return xml_document(
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>"
    )


def presentation_relationships_xml(slide_count: int, has_notes: bool, fonts: tuple[EmbeddedFont, ...] = ()) -> str:
    relationships = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>',
    ]
    relationships.extend(
        f'<Relationship Id="rId{index + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{index}.xml"/>'
        for index in range(1, slide_count + 1)
    )
    if has_notes:
        relationships.append(f'<Relationship Id="rId{slide_count + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster" Target="notesMasters/notesMaster1.xml"/>')
    relationships.append(font_relationships_xml(fonts))
    return xml_document(f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(relationships)}</Relationships>')


def presentation_xml(slide_count: int, has_notes: bool, fonts: tuple[EmbeddedFont, ...] = ()) -> str:
    notes_master_ids = f'<p:notesMasterIdLst><p:notesMasterId r:id="rId{slide_count + 2}"/></p:notesMasterIdLst>' if has_notes else ""
    slide_ids = "".join(f'<p:sldId id="{255 + index}" r:id="rId{index + 1}"/>' for index in range(1, slide_count + 1))
    return xml_document(
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        + (' embedTrueTypeFonts="1">' if fonts else ">")
        + f'<p:sldMasterIdLst><p:sldMasterId id="{SLIDE_MASTER_RELATIONSHIP_ID}" r:id="rId1"/></p:sldMasterIdLst>'
        f"{notes_master_ids}<p:sldIdLst>{slide_ids}</p:sldIdLst>"
        f'<p:sldSz cx="{PRESENTATION_WIDTH_EMU}" cy="{PRESENTATION_HEIGHT_EMU}" type="wide"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        f"{embedded_font_list_xml(fonts)}</p:presentation>"
    )



def slide_master_relationships_xml(layout_count: int) -> str:
    layouts = "".join(f'<Relationship Id="rId{number}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout{number}.xml"/>' for number in range(1, layout_count + 1))
    return xml_document(
        f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{layouts}'
        f'<Relationship Id="rId{layout_count + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        "</Relationships>"
    )


def slide_layout_relationships_xml() -> str:
    return xml_document(
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        "</Relationships>"
    )


def theme_xml(theme: DeckTheme) -> str:
    colors = "".join(f'<a:{slot}><a:srgbClr val="{theme.colors[slot]}"/></a:{slot}>' for slot in ("dk1", "lt1", "dk2", "lt2", *THEME_SLOTS[4:]))
    return xml_document(
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="internkim">'
        f'<a:themeElements><a:clrScheme name="internkim">{colors}</a:clrScheme>'
        f'<a:fontScheme name="internkim"><a:majorFont>{typefaces_xml(theme.major)}</a:majorFont><a:minorFont>{typefaces_xml(theme.minor)}</a:minorFont></a:fontScheme>'
        f'<a:fmtScheme name="internkim"><a:fillStyleLst>{PLACEHOLDER_FILL * STYLES_PER_LIST}</a:fillStyleLst>'
        f'<a:lnStyleLst>{PLACEHOLDER_LINE * STYLES_PER_LIST}</a:lnStyleLst>'
        f'<a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>" * STYLES_PER_LIST}</a:effectStyleLst><a:bgFillStyleLst>{PLACEHOLDER_FILL * STYLES_PER_LIST}</a:bgFillStyleLst></a:fmtScheme>'
        "</a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>"
    )


def typefaces_xml(font: RunFont) -> str:
    return f'<a:latin typeface="{html.escape(font.latin)}"/><a:ea typeface="{html.escape(font.east_asian)}"/><a:cs typeface="{html.escape(font.latin)}"/>'


def core_properties_xml(title: str) -> str:
    return xml_document(
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{html.escape(title, quote=False)}</dc:title>"
        "<dc:creator>internkim</dc:creator>"
        "</cp:coreProperties>"
    )


def app_properties_xml(slide_count: int) -> str:
    return xml_document(
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        "<Application>internkim HTML Slides</Application>"
        f"<Slides>{slide_count}</Slides>"
        "</Properties>"
    )


def slide_document(shape_tree_xml: str, background_xml: str = "") -> str:
    return xml_document(
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<p:cSld>{background_xml}<p:spTree>"
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
        + shape_tree_xml
        + "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"
    )
