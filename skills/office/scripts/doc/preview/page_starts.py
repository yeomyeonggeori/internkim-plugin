from __future__ import annotations

from pathlib import Path

from docx.shared import Pt
from docx.text.paragraph import Paragraph

from doc.model.body import body_block_elements
from doc.preview.document import DocxModelBuilder
from doc.preview.layout import Layout
from doc.preview.pagination import Paginator, introductions_moved_with_a_table
from fonts.preview import FontRegistry


def start_pages_with_moved_tables(document, saved_path: Path, introductions: list) -> bool:
    builder = DocxModelBuilder(saved_path)
    pages = Paginator(Layout(FontRegistry())).paginate(builder.sections())
    moved = {id(layout.block.source) for layout in introductions_moved_with_a_table(pages)}
    drawn = zip(body_block_elements(builder.document), body_block_elements(document))
    starting = [element for source, element in drawn if id(source) in moved and any(element is introduction for introduction in introductions)]
    for element in starting:
        shape = Paragraph(element, document._body).paragraph_format
        shape.page_break_before, shape.space_before = True, Pt(0)
    return bool(starting)
