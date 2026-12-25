from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from docx.document import Document
from docx.oxml.ns import qn

from core.page_sizes import Paper
from doc.blocks.composition import Section, is_letter, running_title
from doc.blocks.design import Design, Page, is_east_asian_text
from doc.blocks.pdf import CHOSEN_FAMILY, markdown_source_text
from doc.blocks.word_styles import has_look
from doc.model.text import visible_text
from look.choose import FileSubject, look_for, look_path_for, written_look
from look.derive import Look
from look.facts import brand_color
from look.plain import PLAIN, plain_look


@dataclass(frozen=True)
class LookChoice:
    path: Path | None = None
    font: str = ""
    font_size: float | None = None
    font_path: Path | None = None

    @property
    def family(self) -> str:
        return CHOSEN_FAMILY if self.font_path else self.font


def document_design(blocks: list, output_path: Path, choice: LookChoice = LookChoice(), page: Page = Page()) -> Design:
    look = existing_look(output_path, choice) if is_letter(blocks) else look_for(output_path, subject_of(blocks, output_path), choice.path)
    return design_in(look, blocks, choice, page)


def plain_design(blocks: list, choice: LookChoice = LookChoice(), page: Page = Page()) -> Design:
    return design_in(plain_look(), blocks, choice, page)


def design_in(look: Look, blocks: list, choice: LookChoice, page: Page) -> Design:
    return Design(
        look=in_family(look, choice.family) if choice.family else look,
        page=page,
        is_east_asian=is_east_asian_text(markdown_source_text(blocks)),
        has_sections=any(isinstance(block, Section) for block in blocks),
        body_size=choice.font_size,
    )


def open_document_design(document: Document, path: Path) -> Design:
    size = document.styles.element.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}/{qn('w:rPr')}/{qn('w:sz')}")
    return Design(
        look=existing_look(path),
        page=open_page(document.sections[-1]),
        is_east_asian=is_east_asian_text(visible_text(document.element.body)),
        has_sections=has_look(document) and any(paragraph.style.name == "Heading 1" for paragraph in document.paragraphs),
        body_size=int(size.get(qn("w:val"))) / 2 if size is not None else None,
    )


def open_page(section) -> Page:
    paper = Paper("", section.page_width.mm, section.page_height.mm, 0)
    return Page(paper, section.top_margin.mm, section.right_margin.mm, section.bottom_margin.mm, section.left_margin.mm)


def existing_look(output_path: Path, choice: LookChoice = LookChoice()) -> Look:
    path = choice.path or look_path_for(output_path)
    return written_look(path) if path.is_file() else plain_look(brand_color())


def subject_of(blocks: list, output_path: Path) -> FileSubject:
    return FileSubject(running_title(blocks) or output_path.stem, tuple(block.text for block in blocks if isinstance(block, Section)))


def in_family(look: Look, family: str) -> Look:
    return Look(replace(look.seeds, display=family, text=family, figures=family), look.source)


def look_details(look: Look, output_path: Path, choice: LookChoice = LookChoice()) -> dict:
    path = choice.path or look_path_for(output_path)
    return {"look": {"source": look.source} | ({} if look.source == PLAIN else {"path": str(path)})}
