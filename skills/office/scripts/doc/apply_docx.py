#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from doc.operations.tracking import DEFAULT_TRACKING_AUTHOR
from doc.operations.editing import DocxEditing, load_editing, save_editing
from doc.operations.neighbour_form import settle_written
from doc.operations.operation_set import DOCX_OPERATIONS
from doc.preview.page_starts import start_pages_with_moved_tables
from core.office_arguments import route_arguments
from core.office_operations import run_apply
from core.office_result import Result, run_command


def main() -> Result:
    arguments = route_arguments("apply", "docx", author=DEFAULT_TRACKING_AUTHOR)
    tracking_author = (arguments.author.strip() or DEFAULT_TRACKING_AUTHOR) if arguments.track else None
    return run_apply(arguments, DOCX_OPERATIONS, lambda path: load_editing(path, tracking_author), save_settled)


def save_settled(editing: DocxEditing, path: str) -> None:
    introductions = settle_written(editing)
    save_editing(editing, path)
    if introductions and start_pages_with_moved_tables(editing.document, Path(path), introductions):
        save_editing(editing, path)


if __name__ == "__main__":
    raise SystemExit(run_command(main))
