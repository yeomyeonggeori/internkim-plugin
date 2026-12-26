#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from balance.measure import measure_docx
from balance.rhythm import Rhythm
from doc.blocks.composition import composed, document_title
from doc.blocks.design import Design, Page
from doc.blocks.docx import word_document
from doc.blocks.fences import require_valid_fences
from doc.blocks.fitting import fitted_rhythm
from doc.blocks.html_page import html_page
from doc.blocks.latex_math import math_issues
from doc.blocks.markdown import parse_markdown
from doc.blocks.pdf import render_document_pdf
from doc.checks.authored import require_sound
from doc.document_look import LookChoice, document_design
from fonts.docx_embedding import save_document
from core.office_arguments import route_arguments
from core.office_inputs import read_text_input
from core.office_result import Issue, Result, run_command
from look.choose import look_details
from look.families import embedding_issues


KEPT_FREE_FOR_OTHER_VIEWERS = 0.04


def main() -> Result:
    arguments = route_arguments("create", "md")
    markdown_path = Path(arguments.source)
    output_path = Path(arguments.output)
    blocks = parse_markdown(read_text_input(arguments.source))
    require_valid_fences(blocks, markdown_path.name)
    issues, details = export_document(composed(blocks), output_path, markdown_path.parent, look_choice(arguments))
    return Result(summary=f"created {output_path} from {markdown_path}", output_path=str(output_path), issues=tuple(issues), details=details)


def look_choice(arguments) -> LookChoice:
    draws_with_a_file = arguments.font_path and arguments.output.lower().endswith(".pdf")
    return LookChoice(Path(arguments.look) if arguments.look else None, arguments.font or "", arguments.font_size, Path(arguments.font_path) if draws_with_a_file else None)


def export_document(blocks: list, output_path: Path, source_directory: Path, choice: LookChoice = LookChoice(), page: Page = Page()) -> tuple[list[Issue], dict]:
    issues = require_sound(blocks)
    design = document_design(blocks, output_path, choice, page)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    issues += write_document(blocks, output_path, source_directory, design, choice.font_path)
    return issues, {"look": look_details(design.look, output_path, choice.path)}


def write_document(blocks: list, output_path: Path, source_directory: Path, design: Design, font_path: Path | None = None) -> list[Issue]:
    output_format = output_path.suffix.lower().lstrip(".")
    title = document_title(blocks) or output_path.stem
    if output_format == "pdf":
        written = render_document_pdf(blocks, output_path, source_directory, title, design, font_path)
    elif output_format == "html":
        output_path.write_text(html_page(blocks, design, title, source_directory), encoding="utf-8")
        written = []
    else:
        written = write_docx(blocks, output_path, source_directory, design)
    return [*math_issues(blocks, output_format), *written]


def write_docx(blocks: list, output_path: Path, source_directory: Path, design: Design) -> list[Issue]:
    def draw_at(rhythm: Rhythm):
        word_document(blocks, design.at(rhythm), source_directory)[0].save(output_path)
        return measure_docx(output_path)

    rhythm, fit_issues = fitted_rhythm(blocks, design, draw_at, KEPT_FREE_FOR_OTHER_VIEWERS)
    document, issues = word_document(blocks, design.at(rhythm), source_directory)
    save_document(document, output_path)
    return [*issues, *fit_issues, *embedding_issues(design.look, output_path)]


if __name__ == "__main__":
    raise SystemExit(run_command(main))
