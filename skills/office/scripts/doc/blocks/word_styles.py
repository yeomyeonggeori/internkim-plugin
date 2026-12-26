from __future__ import annotations

from dataclasses import dataclass
import html

from docx.document import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.styles import BabelFish

from core.units import MILLIMETRES_PER_INCH, TWIPS_PER_INCH
from doc.blocks.design import BULLETS, DISPLAY, POINTS_PER_MILLIMETRE, RULES, VOICES, WIDTHS, Design, Voice
from doc.model.lists import BULLET_DEFINITION_NAME, LIST_LEVEL_COUNT, NUMBER_DEFINITION_NAME, NUMBER_FORMATS
from fonts.measure import line_height_ratio
from fonts.registry import BOLD_WEIGHT, REGULAR_WEIGHT, face_facts, resolved_face, shipped_family
from look.theme_part import theme_xml, word_theme_color


TWIPS_PER_MILLIMETRE = TWIPS_PER_INCH / MILLIMETRES_PER_INCH
NUMBER_COLOR = "accent-text"
SINGLE_LINE = 240
LOOK_TABLE, FIELD_TABLE, FIGURE_TABLE = "Look Table", "Look Fields", "Look Figures"
BODY_STYLE = "Body Text"
STEP_STYLE = "Step"
CELL_STYLES = {"header": "Table Heading", "cell": "Table Text", "total": "Table Total"}
SECTION_NUMBERS, BULLET_LIST, NUMBER_LIST = 1, 2, 3


@dataclass(frozen=True)
class Typeface:
    name: str
    is_bold: bool


@dataclass(frozen=True)
class ParagraphStyle:
    name: str
    voice: str
    paragraph: str = ""
    space: float = 0.0
    based_on: str = "Normal"
    following: str = ""
    has_single_lines: bool = False

    @property
    def identifier(self) -> str:
        return self.name.replace(" ", "")


def twips(millimetres: float) -> int:
    return round(millimetres * TWIPS_PER_MILLIMETRE)


def typeface_of(family_name: str, weight: int) -> Typeface:
    family = shipped_family(family_name)
    if family is None:
        return Typeface(family_name, weight >= BOLD_WEIGHT)
    regular = face_facts(family, family.face(REGULAR_WEIGHT)).family_names[0]
    chosen = face_facts(family, family.face(weight)).family_names[0]
    return Typeface(chosen, weight > REGULAR_WEIGHT and chosen == regular)


def voice_typeface(design: Design, voice: Voice) -> Typeface:
    return typeface_of(design.voice_family(voice), design.voice_weight(voice))


def fonts_xml(design: Design, voice: Voice) -> str:
    name = html.escape(voice_typeface(design, voice).name, quote=True)
    scheme = "major" if voice.family == DISPLAY else "minor" if name == html.escape(voice_typeface(design, VOICES["body"]).name, quote=True) else ""
    themed = f' w:asciiTheme="{scheme}HAnsi" w:hAnsiTheme="{scheme}HAnsi" w:eastAsiaTheme="{scheme}EastAsia" w:cstheme="{scheme}Bidi"' if scheme else ""
    return f'<w:rFonts w:ascii="{name}" w:hAnsi="{name}" w:eastAsia="{name}" w:cs="{name}"{themed}/>'


def color_attributes(design: Design, color: str, value: str = "val", theme: str = "themeColor") -> str:
    slot = word_theme_color(color)
    return f'w:{value}="{design.colors[color]}"' + (f' w:{theme}="{slot}"' if slot else "")


def run_xml(design: Design, voice: Voice) -> str:
    size, tracking = design.voice_size(voice), design.voice_tracking(voice)
    parts = [
        fonts_xml(design, voice),
        "<w:b/><w:bCs/>" if voice_typeface(design, voice).is_bold else "",
        "<w:caps/>" if design.is_set_in_capitals(voice) else "",
        f"<w:color {color_attributes(design, voice.color)}/>",
        f'<w:spacing w:val="{round(tracking * size * 20)}"/>',
        f'<w:sz w:val="{round(size * 2)}"/><w:szCs w:val="{round(size * 2)}"/>',
    ]
    return f"<w:rPr>{''.join(parts)}</w:rPr>"


def line_multiple(design: Design, voice: Voice) -> int:
    path = resolved_face(design.voice_family(voice), design.voice_weight(voice)).path
    return round(SINGLE_LINE * design.voice_leading(voice) / line_height_ratio(str(path), 0))


def border_xml(design: Design, side: str, points: float, color: str, space: float = 0.0) -> str:
    return f'<w:{side} w:val="single" w:sz="{max(2, round(points * 8))}" w:space="{round(space)}" {color_attributes(design, color, "color")}/>'


def indent_xml(left: float = 0.0, right: float = 0.0, hanging: float = 0.0) -> str:
    return f'<w:ind w:left="{twips(left)}" w:right="{twips(right)}"' + (f' w:hanging="{twips(hanging)}"/>' if hanging else ' w:firstLine="0"/>')


def shading_xml(design: Design, color: str) -> str:
    return f'<w:shd w:val="clear" w:color="auto" {color_attributes(design, color, "fill", "themeFill")}/>'


def panel_xml(design: Design) -> str:
    inside, side = design.spaces.inside_callout * POINTS_PER_MILLIMETRE, WIDTHS.callout * POINTS_PER_MILLIMETRE
    borders = "".join(border_xml(design, name, RULES.hairline, "surface", space) for name, space in (("top", inside), ("left", side), ("bottom", inside), ("right", side)))
    return f"<w:pBdr>{borders}</w:pBdr>{shading_xml(design, 'surface')}"


def paragraph_styles(design: Design, number_width: float) -> tuple[ParagraphStyle, ...]:
    spaces, indent = design.spaces, design.indent
    kept = "<w:keepNext/><w:keepLines/>"
    section_rule = f'<w:pBdr>{border_xml(design, "top", RULES.hairline, "line", spaces.inside_section * POINTS_PER_MILLIMETRE)}</w:pBdr>'
    numbered = f'<w:numPr><w:numId w:val="{SECTION_NUMBERS}"/></w:numPr>' if number_width else ""
    hanging = number_width / POINTS_PER_MILLIMETRE
    running = f'<w:tabs><w:tab w:val="right" w:pos="{twips(design.page.text_width)}"/></w:tabs>'
    rule = f'<w:pBdr>{border_xml(design, "bottom", RULES.hairline, "line")}</w:pBdr>'
    side = WIDTHS.callout
    return (
        ParagraphStyle("Title", "title", kept, spaces.title, following=BODY_STYLE),
        ParagraphStyle("Kind", "kind", kept, following="Title"),
        ParagraphStyle("Subtitle", "lead", indent_xml(right=max(0.0, design.page.text_width - WIDTHS.lead)), spaces.lead, following=BODY_STYLE),
        ParagraphStyle("Heading 1", "section", f"{kept}{numbered}{section_rule}{indent_xml(hanging, 0, hanging)}<w:outlineLvl w:val=\"0\"/>", spaces.section, following=BODY_STYLE),
        ParagraphStyle("Heading 2", "subsection", f"{kept}{indent_xml(indent)}<w:outlineLvl w:val=\"1\"/>", spaces.subsection, following=BODY_STYLE),
        ParagraphStyle("Heading 3", "minor-section", f"{kept}{indent_xml(indent)}<w:outlineLvl w:val=\"2\"/>", spaces.subsection, following=BODY_STYLE),
        ParagraphStyle("Heading 4", "minor-section", f"{kept}{indent_xml(indent)}<w:outlineLvl w:val=\"3\"/>", spaces.subsection, following=BODY_STYLE),
        ParagraphStyle(BODY_STYLE, "body", indent_xml(indent), spaces.paragraph),
        ParagraphStyle("List Paragraph", "body", indent_xml(indent + design.item_width, 0, design.item_width), spaces.item),
        ParagraphStyle("List Bullet", "body", f'<w:numPr><w:numId w:val="{BULLET_LIST}"/></w:numPr>', spaces.item, "List Paragraph"),
        ParagraphStyle("List Number", "body", f'<w:numPr><w:numId w:val="{NUMBER_LIST}"/></w:numPr>', spaces.item, "List Paragraph"),
        ParagraphStyle(STEP_STYLE, "body", f"<w:keepLines/>{indent_xml(indent)}", spaces.item),
        ParagraphStyle("Caption", "caption", f"<w:keepLines/>{indent_xml(indent)}", spaces.caption, following=BODY_STYLE),
        ParagraphStyle("Quote", "body", f"<w:keepLines/>{panel_xml(design)}{indent_xml(indent + side, side)}", spaces.callout, following=BODY_STYLE),
        ParagraphStyle("Code", "code", f"{panel_xml(design)}{indent_xml(indent + side, side)}", spaces.object, following=BODY_STYLE),
        ParagraphStyle("Picture", "body", indent_xml(indent), spaces.object, following=BODY_STYLE, has_single_lines=True),
        ParagraphStyle("Rule", "running", f"{rule}{indent_xml(indent)}", spaces.object, following=BODY_STYLE, has_single_lines=True),
        *(ParagraphStyle(name, voice) for voice, name in CELL_STYLES.items()),
        ParagraphStyle("Field Label", "field-label", "<w:keepLines/>"),
        ParagraphStyle("Field Value", "field-value", "<w:keepLines/>"),
        ParagraphStyle("Key Figure", "figure", "<w:keepNext/>"),
        ParagraphStyle("Key Figure Caption", "figure-caption", "<w:keepLines/>", spaces.inside_figure),
        ParagraphStyle("Header", "running", running),
        ParagraphStyle("Footer", "running", running),
    )


def paragraph_style_xml(design: Design, style: ParagraphStyle) -> str:
    voice = VOICES[style.voice]
    line = SINGLE_LINE if style.has_single_lines else line_multiple(design, voice)
    spacing = f'<w:spacing w:before="{twips(style.space)}" w:after="0" w:line="{line}" w:lineRule="auto"/>'
    following = f'<w:next w:val="{style.following.replace(" ", "")}"/>' if style.following else ""
    return (
        f'<w:style w:type="paragraph" w:styleId="{style.identifier}"><w:name w:val="{BabelFish.ui2internal(style.name)}"/><w:basedOn w:val="{style.based_on.replace(" ", "")}"/>{following}<w:uiPriority w:val="9"/><w:qFormat/>'
        f"<w:pPr>{with_spacing(style.paragraph, spacing)}</w:pPr>{run_xml(design, voice)}</w:style>"
    )


def with_spacing(paragraph: str, spacing: str) -> str:
    for successor in ("<w:ind ", "<w:outlineLvl "):
        if successor in paragraph:
            position = paragraph.index(successor)
            return paragraph[:position] + spacing + paragraph[position:]
    return paragraph + spacing


def character_styles_xml(design: Design) -> str:
    bold = voice_typeface(design, VOICES["total"])
    strong = "<w:b/><w:bCs/>" if bold.is_bold else fonts_xml(design, VOICES["total"])
    styles = (
        ("Strong", "Strong", f"<w:rPr>{strong}</w:rPr>"),
        ("Emphasis", "Emphasis", f"<w:rPr>{strong}</w:rPr>"),
        ("Hyperlink", "Hyperlink", f'<w:rPr><w:color {color_attributes(design, "accent-text")}/><w:u w:val="single"/></w:rPr>'),
        ("CodeText", "Code Text", f"<w:rPr>{fonts_xml(design, VOICES['code'])}{shading_xml(design, 'surface')}</w:rPr>"),
        ("KeyFigureUnit", "Key Figure Unit", run_xml(design, VOICES["figure-unit"])),
    )
    return "".join(f'<w:style w:type="character" w:styleId="{identifier}"><w:name w:val="{name}"/><w:basedOn w:val="DefaultParagraphFont"/><w:uiPriority w:val="22"/><w:qFormat/>{properties}</w:style>' for identifier, name, properties in styles)


def cell_margins_xml(top: float, left: float, bottom: float, right: float = 0.0) -> str:
    return "<w:tblCellMar>" + "".join(f'<w:{side} w:w="{twips(value)}" w:type="dxa"/>' for side, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right))) + "</w:tblCellMar>"


def table_styles_xml(design: Design) -> str:
    inside, figures = design.spaces.inside_row, design.spaces.inside_figures
    conditions = "".join(f'<w:tblStylePr w:type="{condition}"><w:tcPr>{cell_borders_xml(design, voice)}</w:tcPr></w:tblStylePr>' for condition, voice in (("firstRow", "header"), ("lastRow", "total")))
    grid = "".join(border_xml(design, side, RULES.hairline, "line") for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
    return "".join((
        '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/>'
        '<w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>',
        table_style_xml("Table Grid", f"<w:tblBorders>{grid}</w:tblBorders>"),
        table_style_xml(LOOK_TABLE, table_borders_xml(design, LOOK_TABLE) + cell_margins_xml(inside, WIDTHS.column, inside), conditions),
        table_style_xml(FIELD_TABLE, table_borders_xml(design, FIELD_TABLE) + cell_margins_xml(0, 0, 0)),
        table_style_xml(FIGURE_TABLE, table_borders_xml(design, FIGURE_TABLE) + cell_margins_xml(figures, WIDTHS.column, figures, WIDTHS.column)),
    ))


def table_borders_xml(design: Design, style: str, hides_top: bool = False, hides_bottom: bool = False) -> str:
    top = "" if style == LOOK_TABLE else '<w:top w:val="nil"/>' if hides_top else border_xml(design, "top", RULES.strong, "ink")
    bottom = '<w:bottom w:val="nil"/>' if hides_bottom else border_xml(design, "bottom", RULES.hairline, "line")
    inner = {LOOK_TABLE: "insideH", FIGURE_TABLE: "insideV"}.get(style)
    return f'<w:tblBorders>{top}{bottom}{border_xml(design, inner, RULES.hairline, "line") if inner else ""}</w:tblBorders>'


def cell_borders_xml(design: Design, voice: str) -> str:
    if voice == "header":
        return f'<w:tcBorders>{border_xml(design, "bottom", RULES.strong, "ink")}</w:tcBorders><w:vAlign w:val="bottom"/>'
    return f'<w:tcBorders>{border_xml(design, "top", RULES.strong, "ink")}<w:bottom w:val="nil"/></w:tcBorders>'


def group_end_xml(design: Design) -> str:
    return f'<w:tcBorders>{border_xml(design, "bottom", RULES.strong, "muted")}</w:tcBorders>'


def table_style_xml(name: str, table: str, conditions: str = "") -> str:
    return f'<w:style w:type="table" w:styleId="{name.replace(" ", "")}"><w:name w:val="{name}"/><w:basedOn w:val="TableNormal"/><w:uiPriority w:val="59"/><w:qFormat/><w:tblPr>{table}</w:tblPr>{conditions}</w:style>'


def styles_xml(design: Design, number_width: float) -> str:
    body = VOICES["body"]
    default_size = round(design.voice_size(body) * 2)
    defaults = (
        f'<w:docDefaults><w:rPrDefault><w:rPr>{fonts_xml(design, body)}<w:color {color_attributes(design, "ink")}/><w:sz w:val="{default_size}"/><w:szCs w:val="{default_size}"/>'
        f'<w:lang w:val="en-US" w:eastAsia="ko-KR" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>'
        f'<w:pPrDefault><w:pPr><w:autoSpaceDE w:val="0"/><w:autoSpaceDN w:val="0"/><w:spacing w:before="0" w:after="0" w:line="{line_multiple(design, body)}" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
    )
    basic = (
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
        '<w:style w:type="character" w:default="1" w:styleId="DefaultParagraphFont"><w:name w:val="Default Paragraph Font"/><w:uiPriority w:val="1"/><w:semiHidden/><w:unhideWhenUsed/></w:style>'
        '<w:style w:type="numbering" w:default="1" w:styleId="NoList"><w:name w:val="No List"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/></w:style>'
    )
    return defaults + basic + "".join(paragraph_style_xml(design, style) for style in paragraph_styles(design, number_width)) + character_styles_xml(design) + table_styles_xml(design)


def numbering_xml(design: Design, number_width: float) -> str:
    width = number_width / POINTS_PER_MILLIMETRE
    section = f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:pStyle w:val="Heading1"/><w:suff w:val="tab"/><w:lvlText w:val="%1"/><w:lvlJc w:val="left"/><w:pPr>{indent_xml(width, 0, width)}</w:pPr><w:rPr><w:color {color_attributes(design, NUMBER_COLOR)}/></w:rPr></w:lvl>'
    lists = ((BULLET_LIST, BULLET_DEFINITION_NAME, [("bullet", symbol) for symbol in BULLETS]), (NUMBER_LIST, NUMBER_DEFINITION_NAME, NUMBER_FORMATS))
    definitions = f'<w:abstractNum w:abstractNumId="{SECTION_NUMBERS}"><w:multiLevelType w:val="multilevel"/><w:name w:val="office-sections"/>{section}</w:abstractNum>'
    definitions += "".join(f'<w:abstractNum w:abstractNumId="{identifier}"><w:multiLevelType w:val="hybridMultilevel"/><w:name w:val="{name}"/>{"".join(list_level_xml(design, level, *levels[level]) for level in range(LIST_LEVEL_COUNT))}</w:abstractNum>' for identifier, name, levels in lists)
    return definitions + "".join(f'<w:num w:numId="{identifier}"><w:abstractNumId w:val="{identifier}"/></w:num>' for identifier in (SECTION_NUMBERS, BULLET_LIST, NUMBER_LIST))


def list_level_xml(design: Design, level: int, number_format: str, text: str) -> str:
    left = design.indent + design.item_width * (level + 1)
    return f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="{number_format}"/><w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/><w:pPr>{indent_xml(left, 0, design.item_width)}</w:pPr><w:rPr><w:color {color_attributes(design, "muted")}/></w:rPr></w:lvl>'


def has_look(document: Document) -> bool:
    return LOOK_TABLE in document.styles


def body_style(document: Document) -> str:
    return BODY_STYLE if has_look(document) else "Normal"


def write_look(document: Document, design: Design, number_width: float) -> None:
    styles, numbering = document.styles.element, document.part.numbering_part.element
    for replaced in [child for child in styles if child.tag != qn("w:latentStyles")] + list(numbering):
        replaced.getparent().remove(replaced)
    defaults, *written = elements(styles_xml(design, number_width))
    styles.insert(0, defaults)
    styles.extend(written)
    numbering.extend(elements(numbering_xml(design, number_width)))
    major, minor = (voice_typeface(design, VOICES[name]).name for name in ("title", "body"))
    document.part.part_related_by(RELATIONSHIP_TYPE.THEME)._blob = theme_xml(design.look, design.colors, major, minor)


def elements(xml: str) -> list:
    return list(parse_xml(f"<w:body {nsdecls('w')}>{xml}</w:body>"))
