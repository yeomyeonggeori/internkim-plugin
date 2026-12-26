from __future__ import annotations

from dataclasses import dataclass
import html

from core.units import EMU_PER_POINT
from deck.page_frame import OWN_FRAME, PAGE_HEIGHT
from deck.pptx_export.canvas import PRESENTATION_HEIGHT_EMU, PRESENTATION_WIDTH_EMU, xml_document
from deck.pptx_export.theme import DeckTheme


NAMESPACES = (
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
)
EMPTY_GROUP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
COLOR_MAP = '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
SLIDE_NUMBER_FIELD = '<a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum">'
FIRST_LAYOUT_ID = 2147483649
COVER_LAYOUT, PAGE_LAYOUT = 1, 2


@dataclass(frozen=True)
class Placeholder:
    name: str
    kind: str
    index: int
    box: tuple[int, int, int, int]
    anchor: str
    prompt: str


COVER_TITLE = Placeholder("Title", "ctrTitle", 0, (96, 300, 1408, 420), "b", "Title")
COVER_SUBTITLE = Placeholder("Subtitle", "subTitle", 1, (96, 744, 1408, 68), "t", "Subtitle")
TITLE = Placeholder("Title", "title", 0, (96, 72, 1408, 100), "t", "Title")
BODY = Placeholder("Text", "body", 1, (96, 236, 1408, 564), "t", "Text")
FOOTER = Placeholder("Footer", "ftr", 11, (96, 832, 1180, 44), "ctr", "")
SLIDE_NUMBER = Placeholder("Slide Number", "sldNum", 12, (1404, 832, 100, 44), "ctr", "")
LAYOUTS = (("Cover", "title", (COVER_TITLE, COVER_SUBTITLE)), ("Title", "titleOnly", (TITLE, FOOTER, SLIDE_NUMBER)), ("Title and text", "obj", (TITLE, BODY, FOOTER, SLIDE_NUMBER)))


def placeholder_tag(placeholder: Placeholder) -> str:
    index = f' idx="{placeholder.index}"' if placeholder.index else ""
    size = ' sz="quarter"' if placeholder in (FOOTER, SLIDE_NUMBER) else ""
    return f'<p:ph type="{placeholder.kind}"{size}{index}/>'


def points(pixels: float) -> int:
    return round(pixels * PRESENTATION_WIDTH_EMU / OWN_FRAME.width / EMU_PER_POINT * 100)


def transform_xml(box: tuple[int, int, int, int]) -> str:
    horizontal, vertical = PRESENTATION_WIDTH_EMU / OWN_FRAME.width, PRESENTATION_HEIGHT_EMU / PAGE_HEIGHT
    left, top, width, height = round(box[0] * horizontal), round(box[1] * vertical), round(box[2] * horizontal), round(box[3] * vertical)
    return f'<a:xfrm><a:off x="{left}" y="{top}"/><a:ext cx="{width}" cy="{height}"/></a:xfrm>'


def run_style(pixels: float, color: str, role: str, is_bold: bool = False) -> str:
    bold = ' b="1"' if is_bold else ' b="0"'
    return f'<a:defRPr sz="{points(pixels)}"{bold} kern="100"><a:solidFill><a:schemeClr val="{color}"/></a:solidFill><a:latin typeface="+{role}-lt"/><a:ea typeface="+{role}-ea"/><a:cs typeface="+{role}-cs"/></a:defRPr>'


def list_style(placeholder: Placeholder, theme: DeckTheme) -> str:
    if placeholder is COVER_TITLE:
        return f'<a:lstStyle><a:lvl1pPr>{run_style(theme.sizes.display, "tx1", "mj", theme.major.bold)}</a:lvl1pPr></a:lstStyle>'
    if placeholder is COVER_SUBTITLE:
        return f'<a:lstStyle><a:lvl1pPr marL="0" indent="0"><a:buNone/>{run_style(theme.sizes.small, "tx2", "mn")}</a:lvl1pPr></a:lstStyle>'
    if placeholder in (FOOTER, SLIDE_NUMBER):
        alignment = "r" if placeholder is SLIDE_NUMBER else "l"
        return f'<a:lstStyle><a:lvl1pPr algn="{alignment}">{run_style(theme.sizes.label, "tx2", "mn")}</a:lvl1pPr></a:lstStyle>'
    return "<a:lstStyle/>"


def placeholder_text(placeholder: Placeholder, theme: DeckTheme) -> str:
    if placeholder is SLIDE_NUMBER:
        return f'{SLIDE_NUMBER_FIELD}<a:rPr lang="en-US"/><a:t>‹#›</a:t></a:fld>'
    text = theme.title if placeholder is FOOTER else placeholder.prompt
    return f'<a:r><a:rPr lang="en-US"/><a:t>{html.escape(text, quote=False)}</a:t></a:r>'


def placeholder_xml(shape_id: int, placeholder: Placeholder, theme: DeckTheme) -> str:
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr id="{shape_id}" name="{placeholder.name} {shape_id - 1}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
        f'<p:nvPr>{placeholder_tag(placeholder)}</p:nvPr></p:nvSpPr>'
        f'<p:spPr>{transform_xml(placeholder.box)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
        f'<p:txBody><a:bodyPr lIns="0" tIns="0" rIns="0" bIns="0" anchor="{placeholder.anchor}"><a:normAutofit/></a:bodyPr>{list_style(placeholder, theme)}<a:p>{placeholder_text(placeholder, theme)}</a:p></p:txBody></p:sp>'
    )


def placeholders_xml(placeholders: tuple[Placeholder, ...], theme: DeckTheme) -> str:
    return "".join(placeholder_xml(shape_id, placeholder, theme) for shape_id, placeholder in enumerate(placeholders, start=2))


def slide_layout_xml(name: str, kind: str, placeholders: tuple[Placeholder, ...], theme: DeckTheme) -> str:
    return xml_document(
        f'<p:sldLayout {NAMESPACES} type="{kind}" preserve="1"><p:cSld name="{name}"><p:spTree>{EMPTY_GROUP}{placeholders_xml(placeholders, theme)}</p:spTree></p:cSld>'
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"
    )


def slide_master_xml(theme: DeckTheme) -> str:
    layout_ids = "".join(f'<p:sldLayoutId id="{FIRST_LAYOUT_ID + index}" r:id="rId{index + 1}"/>' for index in range(len(LAYOUTS)))
    return xml_document(
        f'<p:sldMaster {NAMESPACES}><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
        f"<p:spTree>{EMPTY_GROUP}{placeholders_xml((TITLE, BODY, FOOTER, SLIDE_NUMBER), theme)}</p:spTree></p:cSld>{COLOR_MAP}<p:sldLayoutIdLst>{layout_ids}</p:sldLayoutIdLst>"
        f"<p:txStyles><p:titleStyle><a:lvl1pPr algn=\"l\">{run_style(theme.sizes.title, 'tx1', 'mj', theme.major.bold)}</a:lvl1pPr></p:titleStyle>"
        f'<p:bodyStyle><a:lvl1pPr marL="0" indent="0" algn="l"><a:lnSpc><a:spcPct val="130000"/></a:lnSpc><a:buNone/>{run_style(theme.sizes.body, "tx1", "mn")}</a:lvl1pPr></p:bodyStyle>'
        f"<p:otherStyle><a:lvl1pPr>{run_style(theme.sizes.body, 'tx1', 'mn')}</a:lvl1pPr></p:otherStyle></p:txStyles></p:sldMaster>"
    )
