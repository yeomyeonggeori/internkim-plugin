#!/usr/bin/env python3
from __future__ import annotations

import os
from pathlib import Path

from core.office_arguments import route_arguments
from core.office_operations import apply_batch, save_atomically
from core.office_result import OfficeFailure, Result, read_json_file, run_command
from core.source_snapshot import write_source
from look.choose import FileSubject, look_details, look_for
from schemas.known_values import load_runtime_context
from sheet.operations.operation_set import SHEET_OPERATIONS, SheetEditing, save_editing
from schemas.blank_paths import blanked, replacement_map, withdrawn_marked
from sheet.declaration_claims import declaration_claims, without_withdrawn_lines
from sheet.workbook_declaration import DECLARATION_REQUIRED


def create_declared(arguments, written, declaration_path):
    declaration = without_withdrawn_lines(blanked(written, arguments.blank, replacement_map(arguments.replace or [])))
    from sheet.compile_workbook import compile_declaration
    from sheet.declared.chart_look import leave_charts_untitled
    from sheet.declared.pages import set_up_pages
    from sheet.declared_workbook import compiled_ranges, declared_workbook, finish_charts, shown_contents

    context = load_runtime_context()
    compiler = compile_declaration(declaration, context.attachments if context else ())
    output_path = Path(os.path.expanduser(arguments.output))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    given_look = Path(arguments.look).expanduser() if arguments.look else None
    look = look_for(output_path, subject_of(declaration, output_path), given_look)
    workbook, operations = declared_workbook(compiler, look)
    blanks = withdrawn_marked(compiler.blanks, declaration_claims(written), arguments.blank, [])
    editing = SheetEditing(workbook, None, package_patches=[leave_charts_untitled])
    apply_batch(SHEET_OPERATIONS, editing, operations)
    finish_charts(workbook, compiler)
    set_up_pages(workbook, compiler, look)
    issues = save_atomically(lambda temporary_path: save_editing(editing, temporary_path), str(output_path))
    contents = shown_contents(str(output_path), compiler)
    snapshot = {"declaration": declaration_path, "compiled": compiled_ranges(compiler), "blanks": blanks, "claims": declaration_claims(declaration), **contents, "charts": declaration.get("charts") or []}
    write_source(output_path, snapshot)
    return Result(summary=created_summary(output_path, blanks, [f"{typed['name']} {' '.join(typed['cells'])}" for page in compiler.pages for typed in page.typed_cells]), output_path=str(output_path), issues=(*compiler.issues, *issues), details={"blanks": blanks, "views": contents["views"], **marked_in_tables(contents["tables"]), "look": look_details(look, output_path, given_look)})


def marked_in_tables(tables: list[dict]) -> dict[str, list[dict]]:
    marked = [{"table": table["name"], **mark} for table in tables for mark in table.get("marked", [])]
    return {"markedInTables": marked} if marked else {}


def created_summary(output_path: Path, blanks: list[dict], typed_cells: list[str]) -> str:
    left_blank = f"{len(blanks)} blank input cells for the person to fill or send: {', '.join(blank['label'] for blank in blanks)}" if blanks else "no blank cells"
    typed = f"; the document marks no inputs, so name in the reply the cells to change, which the rest follows: {', '.join(typed_cells)}" if typed_cells else ""
    return f"created {output_path}; {left_blank}{typed}"


def subject_of(declaration: dict, output_path: Path) -> FileSubject:
    parts = [part for name in ("documents", "views", "schedules") for part in declaration.get(name) or []]
    return FileSubject(declaration.get("title") or output_path.stem, tuple([part["title"] for part in parts] + [table["name"] for table in declaration.get("tables") or []]))


def declaration_source(arguments) -> tuple[object, str]:
    path = str(Path(arguments.source).expanduser().resolve())
    source = read_json_file(arguments.source)
    if isinstance(source, dict) and isinstance(source.get("declaration"), str) and "kind" not in source:
        return read_json_file(source["declaration"]), source["declaration"]
    return source, path


def main():
    arguments = route_arguments("create", "xlsx")
    source, declaration_path = declaration_source(arguments)
    if not isinstance(source, dict) or source.get("kind") != "workbook":
        raise OfficeFailure(DECLARATION_REQUIRED.issue(f"{arguments.source} is not a workbook declaration; a new workbook is compiled from one", arguments.source))
    return create_declared(arguments, source, declaration_path)


if __name__ == "__main__":
    raise SystemExit(run_command(main))
