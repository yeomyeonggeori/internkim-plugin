from __future__ import annotations

from dataclasses import dataclass
import html
from pathlib import Path
from typing import Callable

from PIL import Image as PillowImage, UnidentifiedImageError

from doc.blocks.composition import running_kind, running_title
from doc.blocks.design import Design
from doc.blocks.html import SizedImage, document_css, document_html
from doc.doc_definitions import GLYPH_NOT_COVERED, IMAGE_UNAVAILABLE
from doc.blocks.pagination import MAXIMUM_PAGINATION_PASSES, stranded_block

from doc.blocks.latex_math import math_text, text_with_math_drawn
from doc.blocks.markdown import CodeBlock, Equation, Image, Paragraph, Table, local_image_problem
from doc.blocks.writing_grid import is_a_sheet_to_fill
from fonts.registry import MONOSPACE, SANS_BODY, BundledFamily, default_family, resolved_face, shipped_family
from core.office_operations import save_atomically
from core.office_result import BOLD_FONT_UNAVAILABLE, Issue, OfficeFailure
from fonts.font_files import bold_sibling, mapped_code_points
from render.renderer import RENDER_FAILED, RENDERER_UNAVAILABLE, DocumentPdfRequest, FontFile, RenderFailed, RendererUnavailable, render_document_pdf as render_pdf
from core.units import CSS_PIXELS_PER_INCH, millimetres_to_pixels
from balance.fit import fit_rhythm
from balance.measure import measure_pdf
from balance.rhythm import Rhythm


CHOSEN_FAMILY = "Document"
PAGE_COUNT = '<span class="pageNumber"></span> / <span class="totalPages"></span>'
DEFAULT_DOTS_PER_INCH = 96
TAKUMI_BAND_INSET_PIXELS = 20


@dataclass(frozen=True)
class DocumentFonts:
    font_path: Path | None = None
    family_name: str | None = None


def render_document_pdf(blocks: list, output_path: Path, source_directory: Path, title: str, design: Design, font_path: Path | None = None) -> list[Issue]:
    issues: list[Issue] = []
    sized = [sized_image(block, source_directory, design, issues) if isinstance(block, Image) else block for block in blocks]
    text = markdown_source_text(blocks)
    fonts = covering_fonts(DocumentFonts(font_path), text, issues) if font_path else checked_coverage(look_fonts(design), text, issues)
    draw(output_path, lambda drawn_path: render_fitted(sized, drawn_path, title, fonts, design))
    return issues


def look_fonts(design: Design) -> list[FontFile]:
    seeds = design.look.seeds
    families = [shipped_family(name) or resolved_face(name).family for name in (seeds.text, seeds.display, seeds.figures)]
    return [font for family in dict.fromkeys((*families, default_family(SANS_BODY), default_family(MONOSPACE))) for font in family_fonts(family)]


def covering_fonts(chosen: DocumentFonts, text: str, issues: list[Issue]) -> list[FontFile]:
    return checked_coverage(chosen_fonts(chosen, issues) + family_fonts(default_family(MONOSPACE)), text, issues)


def checked_coverage(fonts: list[FontFile], text: str, issues: list[Issue]) -> list[FontFile]:
    missing = uncovered_characters(text, fonts)
    if missing:
        issues.append(GLYPH_NOT_COVERED.issue(f"no font the PDF carries draws {' '.join(missing)}; each shows as an empty box", "".join(missing)))
    return fonts


def draw(output_path: Path, render: Callable[[Path], None]) -> None:
    try:
        save_atomically(lambda temporary_path: render(Path(temporary_path)), str(output_path))
    except RendererUnavailable as reason:
        raise OfficeFailure(RENDERER_UNAVAILABLE.issue(f"{output_path.name} was not written: {reason}", str(output_path)))
    except RenderFailed as reason:
        raise OfficeFailure(RENDER_FAILED.issue(f"{output_path.name} was not drawn: {reason}", str(output_path)))


def render_fitted(blocks: list, output_path: Path, title: str, fonts: list[FontFile], design: Design) -> None:
    drawn: list[Rhythm] = []

    def draw_at(rhythm: Rhythm):
        render_keeping_together(blocks, output_path, title, fonts, design.at(rhythm))
        drawn.append(rhythm)
        return measure_pdf(output_path, design.page.body)

    if not design.page.is_balanced:
        draw_at(Rhythm())
        return
    chosen = fit_rhythm(draw_at, is_a_sheet_to_fill(blocks))
    if drawn[-1] != chosen:
        draw_at(chosen)


def render_keeping_together(blocks: list, output_path: Path, title: str, fonts: list[FontFile], design: Design) -> None:
    blocks_on_new_page: frozenset[int] = frozenset()
    for _ in range(MAXIMUM_PAGINATION_PASSES):
        render_pdf(render_request(blocks, output_path, title, fonts, design, blocks_on_new_page))
        stranded = stranded_block(output_path, blocks, design.page.body, blocks_on_new_page)
        if stranded is None:
            return
        blocks_on_new_page |= {stranded}


def render_request(blocks: list, output_path: Path, title: str, fonts: list[FontFile], design: Design, blocks_on_new_page: frozenset[int]) -> DocumentPdfRequest:
    page = design.page
    return DocumentPdfRequest(
        html=document_html(blocks, design, blocks_on_new_page),
        css=document_css(design),
        output_path=output_path,
        title=title,
        fonts=tuple(fonts),
        language=design.language,
        size={"width": millimetres_to_pixels(page.width), "height": millimetres_to_pixels(page.height)},
        margin={side: millimetres_to_pixels(getattr(page, side)) for side in ("top", "right", "bottom", "left")},
        header=running_line(design, running_kind(blocks), running_title(blocks), "top") if page.has_running_lines and running_title(blocks) else None,
        footer=running_line(design, "", PAGE_COUNT, "bottom") if page.has_running_lines else None,
    )


def running_line(design: Design, start: str, end: str, edge: str) -> str:
    page = design.page
    inset = max(0.0, millimetres_to_pixels(page.bands[edge]) - TAKUMI_BAND_INSET_PIXELS)
    band = f"padding: 0 {page.right}mm 0 {page.left}mm; padding-{edge}: {inset:.2f}px"
    ends = "".join(f"<span>{text if text == PAGE_COUNT else html.escape(text)}</span>" for text in (start, end))
    return f'<div class="running running-line" style="{band}">{ends}</div>'


def chosen_fonts(chosen: DocumentFonts, issues: list[Issue]) -> list[FontFile]:
    body = family_fonts(default_family(SANS_BODY))
    if chosen.font_path is None:
        family = resolved_face(chosen.family_name).family if chosen.family_name else default_family(SANS_BODY)
        return family_fonts(family) + ([] if family is default_family(SANS_BODY) else body)
    font_path = chosen.font_path
    bold_path = bold_sibling(font_path)
    if bold_path is None:
        issues.append(BOLD_FONT_UNAVAILABLE.issue(f"no bold face found beside {font_path}; headings render without bold", str(font_path)))
        return [FontFile(CHOSEN_FAMILY, font_path, 400)] + body
    return [FontFile(CHOSEN_FAMILY, font_path, 400), FontFile(CHOSEN_FAMILY, bold_path, 700)] + body


def family_fonts(family: BundledFamily) -> list[FontFile]:
    return [FontFile(family.name, family.path(face), face.weight, generic=family.generic) for face in family.faces]


def uncovered_characters(text: str, fonts: list[FontFile]) -> list[str]:
    covered = frozenset().union(*(mapped_code_points(path) for path in {font.path for font in fonts}))
    return sorted({character for character in text if not character.isspace() and ord(character) not in covered})


def sized_image(image: Image, source_directory: Path, design: Design, issues: list[Issue]):
    image_path = source_directory / image.source
    problem = local_image_problem(image.source, image_path)
    if problem is None:
        try:
            width, height = image_size_pixels(image_path)
        except (UnidentifiedImageError, OSError) as error:
            problem = f"could not be read ({error})"
    if problem is not None:
        issues.append(IMAGE_UNAVAILABLE.issue(f"image {image.source} {problem}; wrote its alt text instead", image.source))
        return replace_with_alt(image)
    scale = min(1.0, millimetres_to_pixels(design.page.text_width - design.indent) / width)
    return SizedImage(image.alt, image_path.read_bytes(), image_path.suffix, round(width * scale), round(height * scale))


def replace_with_alt(image: Image):
    return Paragraph(f"*{image.alt or image.source}*")


def image_size_pixels(image_path: Path) -> tuple[int, int]:
    with PillowImage.open(image_path) as image:
        dots_per_inch = float(image.info.get("dpi", (DEFAULT_DOTS_PER_INCH,))[0] or DEFAULT_DOTS_PER_INCH)
        factor = CSS_PIXELS_PER_INCH / dots_per_inch
        return round(image.width * factor), round(image.height * factor)


def markdown_source_text(blocks: list) -> str:
    return "\n".join(text for block in blocks for text in block_texts(block))


def block_texts(block) -> list[str]:
    if isinstance(block, Table):
        return [text_with_math_drawn(cell) for row in block.rows for cell in row]
    if isinstance(block, Equation):
        return [math_text(block.latex, display=True)]
    if isinstance(block, CodeBlock):
        return [block.text]
    return [text_with_math_drawn(getattr(block, "text", ""))]
