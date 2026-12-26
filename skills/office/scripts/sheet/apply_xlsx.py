#!/usr/bin/env python3
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from core.office_arguments import route_arguments
from core.office_operations import Review, run_apply
from core.office_result import Result, run_command
from sheet.compiled_cells import compiled_cells_beside
from sheet.hand_sheets import dress_sheet
from sheet.operations.operation_set import SHEET_OPERATIONS, SheetEditing, load_editing, save_editing


def main() -> Result:
    arguments = route_arguments("apply", "xlsx")
    editing = load_editing(arguments.file, arguments.allow_loss)
    result = run_apply(arguments, SHEET_OPERATIONS, lambda _: editing, save_editing, compiled_cells_review(arguments.file, editing))
    fitted = {name: sizes for name, sizes in (("widenedColumns", editing.widened), ("grownRows", editing.grown)) if sizes}
    return replace(result, details={**result.details, **fitted}) if fitted else result


def compiled_cells_review(path: str, editing: SheetEditing) -> Callable[[SheetEditing], Review] | None:
    compiled = compiled_cells_beside(path)
    if compiled is None:
        return None
    before = compiled.values(editing.workbook)
    editing.compiled_sheets = compiled.sheets

    def review(edited: SheetEditing) -> Review:
        compiled.require_unchanged(before, edited.workbook)
        added = edited.hand_made
        for sheet in added:
            dress_sheet(sheet, model=next(other for other in edited.workbook.worksheets if other.title in compiled.sheets))
        return Review(details={"handMade": [sheet.title for sheet in added]} if added else {})

    return review


if __name__ == "__main__":
    raise SystemExit(run_command(main))
