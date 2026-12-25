#!/usr/bin/env python3
from __future__ import annotations

import os
from pathlib import Path

from core.office_arguments import route_arguments
from core.office_result import INVALID_VALUE, Issue, OfficeFailure, Result, read_json_file, run_command
from core.office_schema import require_valid
from core.units import MILLIMETRES_PER_INCH, POINTS_PER_INCH
from doc.blocks.composition import composed
from doc.blocks.design import Page
from doc.blocks.markdown import Heading, ListItem, PageBreak, Paragraph, Table
from doc.doc_definitions import DOCUMENT_SPECIFICATION
from doc.document_look import LookChoice
from doc.export_document import export_document


LIST_MARKERS = {"bullets": "-", "numbered": "1."}


def main() -> Result:
    arguments = route_arguments("create", "docx")
    specification = read_specification(arguments.source)
    output_path = Path(os.path.expanduser(arguments.output))
    choice = LookChoice(Path(arguments.look) if arguments.look else None, (specification.get("fontName") or "").strip(), specification.get("fontSize"))
    issues, details = export_document(composed(specification_blocks(specification)), output_path, Path.cwd(), choice, document_page(specification.get("page") or {}))
    return Result(summary=f"created {output_path}", output_path=str(output_path), issues=tuple(issues), details=details)


def read_specification(specification_path: str) -> dict:
    specification = read_json_file(specification_path)
    require_valid(DOCUMENT_SPECIFICATION, specification, "spec")
    require_rectangular_tables(specification["blocks"], "spec.blocks")
    return specification


def require_rectangular_tables(blocks: list[dict], location: str) -> None:
    problems = [
        problem
        for index, block in enumerate(blocks)
        if block["type"] == "table"
        for problem in table_width_problems(block["rows"], f"{location}[{index}].rows")
    ]
    if problems:
        raise OfficeFailure(*problems)


def table_width_problems(rows: list[list], location: str) -> list[Issue]:
    width = len(rows[0])
    if width == 0:
        return [INVALID_VALUE.issue(f"{location}[0]: table rows must contain at least one column", f"{location}[0]")]
    return [
        INVALID_VALUE.issue(f"{location}[{index}]: has {len(row)} cells but the header row has {width}", f"{location}[{index}]")
        for index, row in enumerate(rows)
        if len(row) != width
    ]


def document_page(page: dict) -> Page:
    layout = Page(is_landscape=page.get("orientation") == "landscape")
    margin = page.get("marginInches")
    return layout if margin is None else layout.with_margins(float(margin) * MILLIMETRES_PER_INCH)


def specification_blocks(specification: dict) -> list:
    title = (specification.get("title") or "").strip()
    return [*([Heading(1, title)] if title else []), *(block for entry in specification["blocks"] for block in entry_blocks(entry))]


def entry_blocks(entry: dict) -> list:
    kind = entry["type"]
    if kind == "heading":
        return [Heading(int(entry.get("level") or 1) + 1, entry.get("text") or "")]
    if kind == "paragraph":
        return [Paragraph(entry.get("text") or "")]
    if kind in LIST_MARKERS:
        return [ListItem(LIST_MARKERS[kind], 0, item.strip(), starts_list=index == 0) for index, item in enumerate(entry.get("items") or [])]
    if kind == "table":
        return [table_block(entry)]
    return [PageBreak()]


def table_block(entry: dict) -> Table:
    rows = [["" if value is None else str(value) for value in row] for row in entry["rows"]]
    widths = entry.get("columnWidthsInches") or []
    return Table(rows, widths_points=tuple(float(width) * POINTS_PER_INCH for width in widths) if len(widths) == len(rows[0]) else ())


if __name__ == "__main__":
    raise SystemExit(run_command(main))
