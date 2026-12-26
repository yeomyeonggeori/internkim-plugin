from __future__ import annotations

from dataclasses import dataclass
import html

from core.css_color import Color, parse_css_color
from fonts.pptx_embedding import RunFont, run_font
from deck.pptx_export.canvas import PRESENTATION_HEIGHT_EMU, PRESENTATION_WIDTH_EMU
from deck.pptx_export.layouts import COVER_SUBTITLE, COVER_TITLE, FOOTER, SLIDE_NUMBER, SLIDE_NUMBER_FIELD, TITLE, placeholder_tag
from core.text_script import is_east_asian
from core.units import EMU_PER_POINT
from core.xml_text import text_content
from powerpoint.model.line_box import exact_baseline


LINE_WIDTH_SLACK_RATIO = 0.01
AUTOSPACE_GAP_EM = 0.25
PLACEHOLDERS = {"cover": COVER_TITLE, "subtitle": COVER_SUBTITLE, "title": TITLE, "footer": FOOTER, "slideNumber": SLIDE_NUMBER}
TEXT_BOX = "Text"
LANGUAGE_TAGS = {"ko": "ko-KR", "en": "en-US", "ja": "ja-JP", "zh": "zh-CN"}
BASELINE_SHIFTS = {"super": "30000", "sub": "-25000"}
KERNING_FROM_ONE_POINT, WITHOUT_KERNING = "100", "0"
HYPERLINK_IN_TEXT_COLOR = (
    '<a:extLst><a:ext uri="{A12FA001-AC4F-418D-AE19-62706E023703}">'
    '<ahyp:hlinkClr xmlns:ahyp="http://schemas.microsoft.com/office/drawing/2018/hyperlinkcolor" val="tx"/>'
    "</a:ext></a:extLst>"
)


@dataclass(frozen=True)
class SlideScale:
    width_pixels: float
    height_pixels: float
    canvas: tuple[int, int] = (PRESENTATION_WIDTH_EMU, PRESENTATION_HEIGHT_EMU)

    def x(self, pixels: float) -> int:
        return round(pixels * self.canvas[0] / self.width_pixels)

    def y(self, pixels: float) -> int:
        return round(pixels * self.canvas[1] / self.height_pixels)

    def hundredths_of_point(self, pixels: float) -> int:
        return round(pixels * self.canvas[0] / self.width_pixels / EMU_PER_POINT * 100)


@dataclass(frozen=True)
class Rectangle:
    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True)
class TextContext:
    scale: SlideScale
    language: str
    link_ids: dict[str, str]
    keeps_tracking: bool = True


def language_tag(document_language: str) -> str:
    if "-" in document_language:
        return document_language
    return LANGUAGE_TAGS.get(document_language.casefold(), "en-US")


def text_box_xml(shape_id: int, block: dict, context: TextContext) -> str:
    frame, insets = placed_frame(block, context.scale)
    scale = context.scale
    body_properties = (
        f'<a:bodyPr wrap="{"none" if block["noWrap"] else "square"}" lIns="{scale.x(insets.left)}" tIns="{scale.y(insets.top)}" '
        f'rIns="{scale.x(insets.right)}" bIns="{scale.y(insets.bottom)}" anchor="{block["anchor"]}" rtlCol="0"><a:noAutofit/></a:bodyPr>'
    )
    paragraphs = "".join(paragraph_xml(paragraph, block, context) for paragraph in block["paragraphs"])
    return (
        f"<p:sp>{non_visual_xml(shape_id, block.get('role', ''))}"
        f'<p:spPr><a:xfrm><a:off x="{scale.x(frame.left)}" y="{scale.y(frame.top)}"/>'
        f'<a:ext cx="{scale.x(frame.right - frame.left)}" cy="{scale.y(frame.bottom - frame.top)}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln></p:spPr>'
        f"<p:txBody>{body_properties}<a:lstStyle/>{paragraphs}</p:txBody></p:sp>"
    )


def non_visual_xml(shape_id: int, role: str) -> str:
    placeholder = PLACEHOLDERS.get(role)
    if placeholder is None:
        return f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{TEXT_BOX} {shape_id}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
    return f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{placeholder.name} {shape_id}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr>{placeholder_tag(placeholder)}</p:nvPr></p:nvSpPr>'


def placed_frame(block: dict, scale: SlideScale) -> tuple[Rectangle, Rectangle]:
    box, insets = block["box"], block["insets"]
    shift = lift_to_baseline(block)
    left, top, right, bottom = box["left"], box["top"], box["right"], box["bottom"]
    top_inset, bottom_inset = insets["top"] - shift, insets["bottom"] + shift
    if top_inset < 0:
        top, top_inset = top + top_inset, 0
    if bottom_inset < 0:
        bottom, bottom_inset = bottom - bottom_inset, 0
    if block["anchor"] == "t":
        bottom = max(bottom, top + top_inset + text_height_needed(block) + bottom_inset)
    left, right = widened_for_renderer(block, left, right)
    frame = Rectangle(max(0, left), max(0, top), min(scale.width_pixels, right), min(scale.height_pixels, bottom))
    return frame, Rectangle(insets["left"], top_inset, insets["right"], bottom_inset)


def lift_to_baseline(block: dict) -> float:
    line_height = block["paragraphs"][0]["lineHeightPx"]
    return exact_baseline(line_height) - block["firstBaselinePx"] if line_height else 0


def text_height_needed(block: dict) -> float:
    return sum(paragraph["spaceBeforePx"] + len(paragraph["lines"]) * paragraph["lineHeightPx"] for paragraph in block["paragraphs"])


def widened_for_renderer(block: dict, left: float, right: float) -> tuple[float, float]:
    if block["noWrap"]:
        return left, right
    text_width = right - left - block["insets"]["left"] - block["insets"]["right"]
    slack = max(0.0, max(paragraph_width_needed(paragraph) for paragraph in block["paragraphs"]) - text_width)
    if not slack:
        return left, right
    alignment = block["paragraphs"][0]["alignment"]
    if alignment == "r":
        return left - slack, right
    if alignment == "ctr":
        return left - slack / 2, right + slack / 2
    return left, right + slack


def paragraph_width_needed(paragraph: dict) -> float:
    widest = max((line_width_needed(line) for line in paragraph["lines"]), default=0.0)
    return widest + paragraph.get("marginLeftPx", 0)


def line_width_needed(line: dict) -> float:
    return line["widthPx"] * (1 + LINE_WIDTH_SLACK_RATIO) + script_transitions(line["text"]) * AUTOSPACE_GAP_EM * line["sizePx"]


def script_transitions(text: str) -> int:
    is_cjk = [is_east_asian(character) for character in text if not character.isspace()]
    return sum(1 for current, following in zip(is_cjk, is_cjk[1:]) if current != following)


def paragraph_xml(paragraph: dict, block: dict, context: TextContext) -> str:
    text_runs = [run for run in paragraph["runs"] if not run.get("isBreak")]
    text_run = slide_number_xml if block.get("role") == "slideNumber" else run_xml
    runs = "".join(line_break_xml(paragraph["runs"], index, context) if run.get("isBreak") else text_run(run, context) for index, run in enumerate(paragraph["runs"]))
    end_properties = run_properties_xml(text_runs[-1], context, "a:endParaRPr", with_link=False) if text_runs else ""
    return f"<a:p>{paragraph_properties_xml(paragraph, block, context)}{runs}{end_properties}</a:p>"


def paragraph_properties_xml(paragraph: dict, block: dict, context: TextContext) -> str:
    scale = context.scale
    attributes = f' marL="{scale.x(paragraph.get("marginLeftPx", 0))}" indent="{scale.x(paragraph.get("indentPx", 0))}" algn="{paragraph["alignment"]}"'
    attributes += f' eaLnBrk="{"0" if block["keepWords"] else "1"}" latinLnBrk="0"'
    line_spacing = f'<a:lnSpc><a:spcPts val="{scale.hundredths_of_point(paragraph["lineHeightPx"])}"/></a:lnSpc>' if paragraph["lineHeightPx"] else ""
    spacing = f'<a:spcBef><a:spcPts val="{scale.hundredths_of_point(paragraph["spaceBeforePx"])}"/></a:spcBef><a:spcAft><a:spcPts val="0"/></a:spcAft>'
    return f"<a:pPr{attributes}>{line_spacing}{spacing}{bullet_xml(paragraph)}</a:pPr>"


def bullet_xml(paragraph: dict) -> str:
    bullet = paragraph["bullet"]
    if not bullet:
        return "<a:buNone/>"
    first_run = next(run for run in paragraph["runs"] if not run.get("isBreak"))
    font = run_font(first_run["fontFamily"], first_run["fontWeight"])
    color = f'<a:buClr>{color_xml(parse_css_color(bullet["color"]), 1.0)}</a:buClr><a:buSzPct val="100000"/><a:buFont typeface="{attribute(font.east_asian)}"/>'
    if bullet["numbering"]:
        return f'{color}<a:buAutoNum type="{bullet["numbering"]}"{start_attribute(bullet["startAt"])}/>'
    return f'{color}<a:buChar char="{attribute(bullet["character"])}"/>'


def start_attribute(start_at: int) -> str:
    if start_at == 1:
        return ""
    return f' startAt="{start_at}"'


def run_xml(run: dict, context: TextContext) -> str:
    return f"<a:r>{run_properties_xml(run, context, 'a:rPr', with_link=True)}<a:t>{text_content(run['text'])}</a:t></a:r>"


def slide_number_xml(run: dict, context: TextContext) -> str:
    return f"{SLIDE_NUMBER_FIELD}{run_properties_xml(run, context, 'a:rPr', with_link=False)}<a:t>{text_content(run['text'])}</a:t></a:fld>"


def line_break_xml(runs: list[dict], index: int, context: TextContext) -> str:
    neighbor = next((run for run in reversed(runs[:index]) if not run.get("isBreak")), None) or next((run for run in runs[index:] if not run.get("isBreak")), None)
    if neighbor is None:
        return "<a:br/>"
    return f"<a:br>{run_properties_xml(neighbor, context, 'a:rPr', with_link=False)}</a:br>"


def run_properties_xml(run: dict, context: TextContext, tag: str, with_link: bool) -> str:
    font = run_font(run["fontFamily"], run["fontWeight"])
    color = parse_css_color(run["color"])
    link = context.link_ids.get(run.get("href") or "") if with_link else None
    return (
        f"<{tag}{run_attributes(run, font, context)}>"
        f'<a:solidFill>{color_xml(color, run["opacity"])}</a:solidFill>'
        f'<a:latin typeface="{attribute(font.latin)}"/><a:ea typeface="{attribute(font.east_asian)}"/><a:cs typeface="{attribute(font.latin)}"/>'
        + (f'<a:hlinkClick r:id="{link}">{HYPERLINK_IN_TEXT_COLOR}</a:hlinkClick>' if link else "")
        + f"</{tag}>"
    )


def run_attributes(run: dict, font: RunFont, context: TextContext) -> str:
    attributes = [f'lang="{context.language}"', f'sz="{max(100, context.scale.hundredths_of_point(run["sizePx"]))}"']
    if font.bold:
        attributes.append('b="1"')
    if run["italic"]:
        attributes.append('i="1"')
    if run["underline"]:
        attributes.append('u="sng"')
    if run["strike"]:
        attributes.append('strike="sngStrike"')
    if run["letterSpacingPx"] and context.keeps_tracking:
        attributes.append(f'spc="{context.scale.hundredths_of_point(run["letterSpacingPx"])}"')
    if run["baseline"]:
        attributes.append(f'baseline="{BASELINE_SHIFTS[run["baseline"]]}"')
    attributes.append(f'kern="{KERNING_FROM_ONE_POINT if run.get("isKerned", True) else WITHOUT_KERNING}" dirty="0"')
    return " " + " ".join(attributes)


def color_xml(color: Color, opacity: float) -> str:
    alpha = color.alpha * opacity
    alpha_xml = f'<a:alpha val="{round(alpha * 100000)}"/>' if alpha < 1 else ""
    return f'<a:srgbClr val="{color.hex_value}">{alpha_xml}</a:srgbClr>'


def attribute(text: str) -> str:
    return html.escape(text, quote=True)
