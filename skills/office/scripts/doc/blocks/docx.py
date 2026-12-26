from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE
from docx.image.exceptions import UnrecognizedImageError
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt, RGBColor, Twips
from docx.text.paragraph import Paragraph as WordParagraph

from core.office_result import Issue
from core.office_theme import HYPERLINK_COLOR
from doc.blocks.charts import Chart
from doc.blocks.composition import FOLLOWS_THE_STYLE, Caption, FieldStrip, FigureRow, Kind, Lead, Section, Title, document_title, introduces, running_kind, running_title
from doc.blocks.design import POINTS_PER_MILLIMETRE, WIDTHS, Design, Page
from doc.blocks.grids import field_grid, figure_grid, is_kept_whole, number_width, table_grid, unit_gap, when_width, with_shared_edges
from doc.blocks.latex_math import OMML_NAMESPACE, LatexNotReadable, latex_omml
from doc.blocks.markdown import CodeBlock, Equation, Image, ListItem, PageBreak, Paragraph, Quote, Table, ThematicBreak, inline_segments, link_parts, local_image_problem, math_latex, strip_inline_markers
from doc.blocks.section_numbers import without_its_number
from doc.blocks.spacing import space_above
from doc.blocks.stationery import LetterheadBlock, SignatureBlock
from doc.blocks.stationery_docx import add_letterhead, add_signature
from doc.blocks.steps import Steps
from doc.blocks.unbroken import unbroken
from doc.blocks.word_styles import BODY_STYLE, CELL_STYLES, FIELD_TABLE, FIGURE_TABLE, LOOK_TABLE, NUMBER_COLOR, STEP_STYLE, cell_borders_xml, color_attributes, elements, group_end_xml, has_look, table_borders_xml, twips, write_look
from doc.doc_definitions import IMAGE_UNAVAILABLE
from doc.model.charts import add_chart_part, drawing_run, next_drawing_id, specification
from doc.model.defaults import CODE_FONT, name_fonts, set_theme_font_language
from doc.model.lists import add_list_paragraph, start_list
from doc.model.settings import set_current_compatibility
from doc.model.tables import CELL_PROPERTIES_AFTER_BORDERS, TABLE_PROPERTIES_AFTER_BORDERS, format_plain_table, keep_rows_together, repeat_header_row, set_cell_margins, set_column_widths, show_conditions
from doc.operations.formats import ALIGNMENTS
from doc.operations.pages import write_with_page_fields
from look.charts import CHART_HEIGHT_RATIO


PAGE_COUNT = "{PAGE} / {NUMPAGES}"
CODE_SIZE_POINTS = 9.5
FALLBACK_STYLE = "Normal"
SEPARATOR_POINTS = 1
TEMPLATE_RELATIONSHIPS = (RELATIONSHIP_TYPE.THUMBNAIL, RELATIONSHIP_TYPE.CUSTOM_XML, "http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects")


@dataclass
class WordWriter:
    document: Document
    design: Design
    source_directory: Path
    list_ids: dict[bool, int] = field(default_factory=dict)
    previous: object = None
    reads_markdown: bool = True
    is_continuing: bool = False
    number_width: float = 0.0
    counts_sections: bool = False

    @property
    def has_look(self) -> bool:
        return has_look(self.document)

    def style(self, name: str) -> str:
        return name if name in self.document.styles else FALLBACK_STYLE

    def paragraph(self, name: str) -> WordParagraph:
        return self.document.add_paragraph(style=self.style(name))


def word_document(blocks: list, design: Design, source_directory: Path) -> tuple[Document, list[Issue]]:
    document = Document()
    blocks = with_shared_edges(design, blocks)
    numbers = number_width(design, [block for block in blocks if isinstance(block, Section)])
    write_look(document, design, numbers)
    set_theme_font_language(document)
    set_current_compatibility(document)
    set_page(document.sections[0], design.page)
    if design.page.has_running_lines:
        add_running_lines(document.sections[0], running_kind(blocks), running_title(blocks))
    name_document(document, document_title(blocks))
    drop_template_parts(document)
    writer = WordWriter(document, design, source_directory, number_width=numbers, counts_sections=count_up(blocks))
    return document, add_blocks(writer, blocks)


def count_up(blocks: list) -> bool:
    numbers = [block.number for block in blocks if isinstance(block, Section) and block.number]
    return numbers == [str(count) for count in range(1, len(numbers) + 1)]


def set_page(section, page: Page) -> None:
    section.page_width, section.page_height = Mm(page.width), Mm(page.height)
    section.orientation = WD_ORIENT.LANDSCAPE if page.is_landscape else WD_ORIENT.PORTRAIT
    section.top_margin, section.right_margin, section.bottom_margin, section.left_margin = (Mm(margin) for margin in (page.top, page.right, page.bottom, page.left))
    section.header_distance, section.footer_distance = Mm(page.bands["top"]), Mm(page.bands["bottom"])


def add_running_lines(section, kind: str, title: str) -> None:
    section.different_first_page_header_footer = bool(title)
    if title:
        header = section.header.paragraphs[0]
        header.add_run(kind)
        move_to_the_right_margin(header)
        header.add_run(title)
        section.first_page_header.is_linked_to_previous = False
    for footer in (section.footer, section.first_page_footer) if title else (section.footer,):
        footer.is_linked_to_previous = False
        footer.paragraphs[0].alignment = ALIGNMENTS["right"]
        write_with_page_fields(footer.paragraphs[0], PAGE_COUNT)


def move_to_the_right_margin(paragraph: WordParagraph) -> None:
    paragraph.add_run()._r.append(parse_xml(f'<w:ptab {nsdecls("w")} w:relativeTo="margin" w:alignment="right" w:leader="none"/>'))


def name_document(document: Document, title: str) -> None:
    properties = document.core_properties
    properties.title, properties.author, properties.comments = title, "", ""


def drop_template_parts(document: Document) -> None:
    for relationships in (document.part.package.rels, document.part.rels):
        for identifier in [identifier for identifier, relationship in relationships.items() if relationship.reltype in TEMPLATE_RELATIONSHIPS]:
            del relationships[identifier]


def add_blocks(writer: WordWriter, blocks: list) -> list[Issue]:
    issues = []
    for index, block in enumerate(blocks):
        issues += add_block(writer, block)
        if introduces(blocks, index):
            writer.document.paragraphs[-1].paragraph_format.keep_with_next = True
        if isinstance(block, Caption) and writer.has_look:
            align_with_its_table(writer, blocks[index + 1] if block.is_above else blocks[index - 1])
    return issues


def align_with_its_table(writer: WordWriter, captioned) -> None:
    indent = table_grid(writer.design, captioned).indent if isinstance(captioned, Table) else None
    if indent == 0.0 and writer.design.indent:
        writer.document.paragraphs[-1].paragraph_format.left_indent = Pt(indent)


def add_block(writer: WordWriter, block) -> list[Issue]:
    if not isinstance(block, ListItem):
        writer.list_ids.clear()
    body = writer.document.element.body
    before = body[-2] if len(body) > 1 else None
    issues = ADDERS[type(block)](writer, block) or []
    first = next(body.iterchildren(), None) if before is None else before.getnext()
    space_block(writer, block, before, first)
    writer.previous = block
    return issues


def space_block(writer: WordWriter, block, before, first) -> None:
    if not writer.has_look or first is None or first.tag == qn("w:sectPr") or isinstance(block, PageBreak):
        return
    previous = writer.previous or (Paragraph("") if writer.is_continuing else None)
    space = space_above(previous, block, writer.design.spaces)
    if first.tag == qn("w:p"):
        set_space_before(WordParagraph(first, writer.document._body), space)
        return
    if before is None:
        return
    if before.tag == qn("w:p") and writer.previous is not None:
        WordParagraph(before, writer.document._body).paragraph_format.space_after = Mm(space)
        return
    first.addprevious(separator(writer, space))


def set_space_before(paragraph: WordParagraph, space: float) -> None:
    from_style = paragraph.style.paragraph_format.space_before
    if from_style is None or round(from_style.twips) != twips(space):
        paragraph.paragraph_format.space_before = Twips(twips(space))


def separator(writer: WordWriter, space: float):
    paragraph = writer.document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(max(0.0, space * POINTS_PER_MILLIMETRE - SEPARATOR_POINTS))
    paragraph.paragraph_format.line_spacing = Pt(SEPARATOR_POINTS)
    return paragraph._p


def add_kind(writer: WordWriter, block: Kind) -> None:
    add_inline_runs(writer, writer.paragraph("Kind"), block.text)


def add_title(writer: WordWriter, block: Title) -> None:
    add_inline_runs(writer, writer.paragraph("Title"), unbroken(block.text, block.stated_values))


def add_lead(writer: WordWriter, block: Lead) -> None:
    add_inline_runs(writer, writer.paragraph("Subtitle"), block.text)


def add_section(writer: WordWriter, block: Section) -> None:
    paragraph = writer.paragraph(f"Heading {block.level}")
    is_counted = is_numbered_style(paragraph.style) and (block.number == FOLLOWS_THE_STYLE or writer.counts_sections and bool(block.number))
    if is_numbered_style(paragraph.style) and not is_counted:
        write_number(writer, paragraph, block.number)
    add_inline_runs(writer, paragraph, unbroken(without_its_number(block.text) if is_counted else block.text))


def is_numbered_style(style) -> bool:
    return style.element.pPr is not None and style.element.pPr.numPr is not None


def write_number(writer: WordWriter, paragraph: WordParagraph, number: str) -> None:
    properties = paragraph._p.get_or_add_pPr()
    properties.get_or_add_numPr().get_or_add_numId().val = 0
    width = str(twips(writer.number_width / POINTS_PER_MILLIMETRE)) if number else "0"
    indent = properties.get_or_add_ind()
    indent.set(qn("w:left"), width)
    indent.set(qn("w:hanging"), width)
    if number:
        paragraph.paragraph_format.tab_stops.add_tab_stop(Pt(writer.number_width))
        paragraph._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:rPr><w:color {color_attributes(writer.design, NUMBER_COLOR)}/></w:rPr><w:t>{escape(number)}</w:t><w:tab/></w:r>'))


def add_paragraph(writer: WordWriter, block: Paragraph) -> None:
    add_inline_runs(writer, writer.paragraph(BODY_STYLE), block.text)


def add_list_item(writer: WordWriter, item: ListItem) -> None:
    lists = writer.list_ids
    if item.starts_list or item.level == 0 and lists and item.is_numbered not in lists:
        lists.clear()
    if item.is_numbered not in lists:
        lists[item.is_numbered] = start_list(writer.document, item.is_numbered)
    add_inline_runs(writer, add_list_paragraph(writer.document, lists[item.is_numbered], item.level), item.text)


def add_steps(writer: WordWriter, steps: Steps) -> None:
    width, indent = when_width(writer.design, steps), writer.design.indent * POINTS_PER_MILLIMETRE if writer.has_look else 0.0
    stays_whole = is_kept_whole(writer.design, steps)
    for index, step in enumerate(steps.entries):
        paragraph = writer.paragraph(STEP_STYLE)
        shape = paragraph.paragraph_format
        shape.left_indent, shape.first_line_indent = Pt(indent + width), Pt(-width)
        shape.tab_stops.add_tab_stop(Pt(indent + width))
        shape.keep_with_next = stays_whole and index < len(steps.entries) - 1 or None
        when = strip_inline_markers(step.when)
        add_inline_runs(writer, paragraph, f"{f'**{when}**' if when else ''}\t{step.text}")


def add_quote(writer: WordWriter, block: Quote) -> None:
    add_inline_runs(writer, writer.paragraph("Quote"), block.text)


def add_caption(writer: WordWriter, block: Caption) -> None:
    paragraph = writer.paragraph("Caption")
    paragraph.paragraph_format.keep_with_next = block.is_above or None
    add_inline_runs(writer, paragraph, block.text)


def add_fields(writer: WordWriter, strip: FieldStrip) -> None:
    grid, spaces = field_grid(writer.design, strip), writer.design.spaces
    widths = (*grid.widths[:-1], text_width(writer) - sum(grid.widths[:-1]))
    table = add_grid(writer, FIELD_TABLE, len(grid.rows), widths, 0, hides_top=strip.is_under_letterhead, hides_bottom=strip.is_over_section)
    between = (spaces.inside_row if grid.is_stacked else spaces.inside_fields) / 2
    fill = fill_stacked_field if grid.is_stacked else fill_field_row
    for index, (row, pairs) in enumerate(zip(table.rows, grid.rows)):
        top = between if index else 0.0 if strip.is_under_letterhead else spaces.inside_fields
        bottom = spaces.inside_fields if index == len(grid.rows) - 1 else between
        for cell in row.cells:
            set_cell_margins(cell, top=top, bottom=bottom)
        fill(writer, row.cells, pairs)


def fill_field_row(writer: WordWriter, cells, pairs) -> None:
    for cell, pair in zip(cells, pairs):
        add_inline_runs(writer, styled_cell(writer, cell, "Field Label"), pair.label)
        add_inline_runs(writer, cell.add_paragraph(style=writer.style("Field Value")), pair.value)


def fill_stacked_field(writer: WordWriter, cells, pairs) -> None:
    label = styled_cell(writer, cells[0], "Field Label")
    label.paragraph_format.space_before = Pt(writer.design.sizes.table - writer.design.sizes.label)
    add_inline_runs(writer, label, pairs[0].label)
    add_inline_runs(writer, styled_cell(writer, cells[1], "Field Value"), pairs[0].value)


def add_figures(writer: WordWriter, row: FigureRow) -> None:
    grid = figure_grid(writer.design, row)
    table = add_grid(writer, FIGURE_TABLE, 1, grid.widths, 0, hides_top=row.is_under_fields, hides_bottom=row.is_over_section)
    set_cell_margins(table.rows[0].cells[0], left=0)
    for index, (cell, figure) in enumerate(zip(table.rows[0].cells, row.figures)):
        color = writer.design.figure_color if index == 0 else "ink"
        paragraph = styled_cell(writer, cell, "Key Figure")
        phrase = figure.phrase
        add_figure_words(writer, paragraph, phrase.lead_in)
        for text, gap in ((phrase.number[:-1], 0.0), (phrase.number[-1:], unit_gap(phrase))):
            paragraph._p.append(figure_run(writer.design, text, color, grid.size, gap))
        add_figure_words(writer, paragraph, phrase.unit)
        add_inline_runs(writer, cell.add_paragraph(style=writer.style("Key Figure Caption")), figure.caption)


def add_figure_words(writer: WordWriter, paragraph: WordParagraph, words: str) -> None:
    run = paragraph.add_run(words) if words else None
    if run is not None and writer.has_look:
        run.style = "Key Figure Unit"


def figure_run(design: Design, text: str, color: str, size: float, gap_after: float):
    spacing = f'<w:spacing w:val="{twips(gap_after)}"/>' if gap_after else ""
    return parse_xml(f'<w:r {nsdecls("w")}><w:rPr><w:color {color_attributes(design, color)}/>{spacing}<w:sz w:val="{round(size * 2)}"/></w:rPr><w:t>{escape(text)}</w:t></w:r>')


def add_table(writer: WordWriter, block: Table) -> None:
    if not block.rows:
        return
    grid = table_grid(writer.design, block)
    table = add_grid(writer, LOOK_TABLE, len(block.rows), grid.widths, grid.indent)
    for index, (row, texts, voice, alignments) in enumerate(zip(table.rows, block.rows, block.row_voices(), block.row_alignments())):
        for cell, text, alignment in zip(row.cells, texts, alignments):
            add_inline_runs(writer, styled_cell(writer, cell, CELL_STYLES[voice]), text)
            cell.paragraphs[0].alignment = ALIGNMENTS.get(alignment)
            if writer.has_look and voice != "cell":
                insert_in_order(cell._tc.get_or_add_tcPr(), cell_borders_xml(writer.design, voice), CELL_PROPERTIES_AFTER_BORDERS)
            if index in block.group_ends:
                insert_in_order(cell._tc.get_or_add_tcPr(), group_end_xml(writer.design), CELL_PROPERTIES_AFTER_BORDERS)
        is_to_write_in = voice != "header" and bool(block.write_in_columns)
        if is_to_write_in:
            leave_room_to_write(row, writer.design)
        for cell, margins in zip(row.cells, cell_margins(writer.has_look, is_to_write_in, len(row.cells))):
            set_cell_margins(cell, **margins)
    if writer.has_look:
        show_conditions(table, has_total=block.has_total)
    else:
        format_plain_table(table)
    repeat_header_row(table)
    keep_rows_together(table, is_kept_whole(writer.design, block))


def cell_margins(has_look: bool, is_to_write_in: bool, count: int) -> list[dict[str, float]]:
    upright = {"top": 0, "bottom": 0} if is_to_write_in else {}
    return [upright | ({"left": 0} if has_look and index == 0 else {}) for index in range(count)]


def leave_room_to_write(row, design: Design) -> None:
    row.height, row.height_rule = Mm(design.writing_row), WD_ROW_HEIGHT_RULE.AT_LEAST
    for cell in row.cells:
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        shape = cell.paragraphs[0].paragraph_format
        shape.space_before = shape.space_after = Mm(design.spaces.inside_row)


def add_grid(writer: WordWriter, style: str, row_count: int, widths: tuple[float, ...], indent: float, hides_top: bool = False, hides_bottom: bool = False):
    table = writer.document.add_table(rows=row_count, cols=len(widths))
    table.style = style if writer.has_look else "Table Grid"
    if writer.has_look:
        insert_in_order(table._tbl.tblPr, table_borders_xml(writer.design, style, hides_top, hides_bottom), TABLE_PROPERTIES_AFTER_BORDERS)
    set_column_widths(table, widths, indent)
    return table


def insert_in_order(properties, xml: str, successors: tuple[str, ...]) -> None:
    for element in elements(xml):
        properties.insert_element_before(element, *successors)


def styled_cell(writer: WordWriter, cell, style: str) -> WordParagraph:
    cell.paragraphs[0].style = writer.style(style)
    return cell.paragraphs[0]


def text_width(writer: WordWriter) -> float:
    return writer.design.page.text_width * POINTS_PER_MILLIMETRE


def picture_width(writer: WordWriter) -> int:
    return Mm(writer.design.page.text_width - writer.design.indent)


def add_chart(writer: WordWriter, chart: Chart) -> None:
    width = picture_width(writer)
    relationship_id = add_chart_part(writer.document, specification(chart.specification, writer.design.look.reading_scale), writer.has_look)
    drawing_id = next_drawing_id(writer.document)
    writer.paragraph("Picture")._p.append(drawing_run(relationship_id, width, int(width * CHART_HEIGHT_RATIO), drawing_id, f"Chart {drawing_id}"))


def add_rule(writer: WordWriter, _: ThematicBreak) -> None:
    paragraph = writer.paragraph("Rule")
    if not writer.has_look:
        paragraph._p.get_or_add_pPr().append(parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="4" w:space="1" w:color="auto"/></w:pBdr>'))


def add_page_break(writer: WordWriter, _: PageBreak) -> None:
    writer.document.add_page_break()


def add_code_block(writer: WordWriter, block: CodeBlock) -> None:
    paragraph = writer.paragraph("Code")
    lines = block.text.split("\n")
    for position, line in enumerate(lines):
        run = paragraph.add_run(line) if writer.has_look else code_run(writer, paragraph, line)
        if position < len(lines) - 1:
            run.add_break()


def code_run(writer: WordWriter, paragraph: WordParagraph, text: str):
    run = paragraph.add_run(text)
    if writer.has_look:
        run.style = "Code Text"
        return run
    name_fonts(run._r.get_or_add_rPr(), CODE_FONT)
    run.font.size = Pt(CODE_SIZE_POINTS)
    return run


def add_display_equation(writer: WordWriter, equation: Equation) -> None:
    paragraph = writer.paragraph(BODY_STYLE)
    try:
        formula = latex_omml(equation.latex, display=True)
    except LatexNotReadable:
        paragraph.add_run(equation.text)
        return
    paragraph.alignment = ALIGNMENTS["center"]
    display = parse_xml(f'<m:oMathPara xmlns:m="{OMML_NAMESPACE}"/>')
    display.append(formula)
    paragraph._p.append(display)


def add_inline_runs(writer: WordWriter, paragraph: WordParagraph, text: str) -> None:
    if not writer.reads_markdown:
        paragraph.add_run(text)
        return
    for segment in inline_segments(text):
        link = link_parts(segment)
        latex = math_latex(segment)
        if latex is not None:
            add_inline_equation(paragraph, latex, segment)
        elif link:
            add_hyperlink(writer, paragraph, *link)
        elif segment.startswith("**") and segment.endswith("**") and len(segment) > 4:
            stress(writer, paragraph.add_run(segment[2:-2]), "Strong", "bold")
        elif segment.startswith("*") and segment.endswith("*") and len(segment) > 2:
            stress(writer, paragraph.add_run(segment[1:-1]), "Emphasis", "italic")
        elif segment.startswith("`") and segment.endswith("`") and len(segment) > 2:
            code_run(writer, paragraph, segment[1:-1])
        else:
            paragraph.add_run(segment)


def stress(writer: WordWriter, run, style: str, attribute: str) -> None:
    if writer.has_look:
        run.style = style
    else:
        setattr(run, attribute, True)


def add_inline_equation(paragraph: WordParagraph, latex: str, source: str) -> None:
    try:
        paragraph._p.append(latex_omml(latex))
    except LatexNotReadable:
        paragraph.add_run(source)


def add_hyperlink(writer: WordWriter, paragraph: WordParagraph, text: str, target: str) -> None:
    hyperlink = OxmlElement("w:hyperlink")
    if target.startswith("#"):
        hyperlink.set(qn("w:anchor"), target[1:])
    else:
        hyperlink.set(qn("r:id"), paragraph.part.relate_to(target, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
    run = paragraph.add_run(text)
    if writer.has_look:
        run.style = "Hyperlink"
    else:
        run.font.color.rgb, run.font.underline = RGBColor.from_string(HYPERLINK_COLOR), True
    hyperlink.append(run._r)
    paragraph._p.append(hyperlink)


def add_image(writer: WordWriter, image: Image) -> list[Issue]:
    image_path = writer.source_directory / image.source
    problem = local_image_problem(image.source, image_path)
    paragraph = writer.paragraph("Picture")
    if problem is None:
        try:
            picture = paragraph.add_run().add_picture(str(image_path))
        except (UnrecognizedImageError, OSError) as error:
            problem = f"could not be read ({error})"
    if problem is not None:
        stress(writer, paragraph.add_run(image.alt or image.source), "Emphasis", "italic")
        return [IMAGE_UNAVAILABLE.issue(f"image {image.source} {problem}; wrote its alt text instead", image.source)]
    picture._inline.docPr.set("descr", image.alt)
    widest = picture_width(writer)
    if picture.width > widest:
        picture.height, picture.width = int(picture.height * widest / picture.width), widest
    return []


ADDERS = {
    Kind: add_kind, Title: add_title, Lead: add_lead, FieldStrip: add_fields, FigureRow: add_figures, Section: add_section, Paragraph: add_paragraph,
    ListItem: add_list_item, Steps: add_steps, Quote: add_quote, Caption: add_caption, Table: add_table, Chart: add_chart, Image: add_image, ThematicBreak: add_rule,
    PageBreak: add_page_break, CodeBlock: add_code_block, Equation: add_display_equation,
    LetterheadBlock: lambda writer, block: add_letterhead(writer.document, block),
    SignatureBlock: lambda writer, block: add_signature(writer.document, block),
}
