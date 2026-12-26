#!/usr/bin/env python3
from __future__ import annotations

import os
from pathlib import Path

from core.office_arguments import route_arguments
from core.office_result import Result, read_json_file, run_command
from core.office_schema import require_valid
from core.page_sizes import DEFAULT_PAPER, PAPER_BY_NAME
from doc.blocks.composition import composed
from doc.blocks.design import Page
from doc.blocks.markdown import Heading, ListItem, Paragraph, Table
from doc.document_look import LookChoice
from doc.export_document import export_document
from pdf.pdf_definitions import PDF_SPECIFICATION


def read_specification(specification_path: str) -> dict:
    specification = read_json_file(specification_path)
    require_valid(PDF_SPECIFICATION, specification, "spec")
    return specification


def optional_text(value):
    return (value or "").strip()


def specification_blocks(specification: dict) -> list:
    blocks = []
    title = optional_text(specification.get("title"))
    if title:
        blocks.append(Heading(1, title))
    subtitle = optional_text(specification.get("subtitle"))
    if subtitle:
        blocks.append(Paragraph(subtitle))
    for section in specification.get("sections") or []:
        blocks.extend(section_blocks(section))
    return blocks


def section_blocks(section: dict) -> list:
    title = optional_text(section.get("title"))
    blocks = [Heading(2, title)] if title else []
    blocks.extend(Paragraph(paragraph.strip()) for paragraph in section.get("paragraphs") or [])
    blocks.extend(ListItem("-", 0, bullet.strip()) for bullet in section.get("bullets") or [])
    table = section.get("table")
    if table:
        blocks.append(table_block(table))
    return blocks


def table_block(table: dict) -> Table:
    headers = [cell_text(header) for header in table["headers"]]
    rows = [[cell_text(row[index]) if index < len(row) else "" for index in range(len(headers))] for row in table.get("rows") or []]
    return Table([headers, *rows])


def cell_text(value) -> str:
    return "" if value is None else str(value)


def specification_page(specification: dict) -> Page:
    page = Page(PAPER_BY_NAME[specification.get("format") or DEFAULT_PAPER.name], has_running_lines=specification.get("pageNumbers") is not False)
    margin = specification.get("marginMillimeters")
    return page if margin is None else page.with_margins(float(margin))


def look_choice(specification: dict, look: str | None) -> LookChoice:
    font_path = optional_text(specification.get("fontPath"))
    return LookChoice(Path(look) if look else None, optional_text(specification.get("fontName")), None, Path(font_path) if font_path else None)


def main():
    arguments = route_arguments("create", "pdf")
    specification = read_specification(arguments.source)
    output_path = Path(os.path.expanduser(arguments.output))
    issues, details = export_document(composed(specification_blocks(specification)), output_path, Path.cwd(), look_choice(specification, arguments.look), specification_page(specification))
    return Result(summary=f"created {output_path}", output_path=str(output_path), issues=tuple(issues), details=details)


if __name__ == "__main__":
    raise SystemExit(run_command(main))
