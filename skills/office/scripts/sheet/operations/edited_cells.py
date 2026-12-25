from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from itertools import chain

from sheet.cell_room import style_key
from sheet.checks.number_display import grid_of
from sheet.workbook.access import open_workbook


@dataclass(frozen=True)
class CellBefore:
    place: tuple[int, int]
    value: object
    style: bytes


@dataclass(frozen=True)
class SheetBefore:
    title: str
    cells: dict[object, CellBefore]
    merged: frozenset[str]
    widths: dict[int, float]


def cell_before(cell) -> CellBefore:
    return CellBefore((cell.row, cell.column), cell.value, style_key(cell))


def sheets_before(workbook) -> dict[object, SheetBefore]:
    return {worksheet: sheet_before(worksheet, {cell: cell_before(cell) for cell in worksheet._cells.values()}) for worksheet in workbook.worksheets}


def sheet_before(worksheet, cells: dict[object, CellBefore]) -> SheetBefore:
    return SheetBefore(worksheet.title, cells, merged_ranges(worksheet), grid_of(worksheet, {}).widths)


def sheets_before_filling(filled, template) -> dict[object, SheetBefore]:
    return {worksheet: sheet_before(template[worksheet.title], cells_before_filling(worksheet, template[worksheet.title])) for worksheet in filled.worksheets}


def cells_before_filling(worksheet, template_sheet) -> dict[object, CellBefore]:
    return {cell: cell_before(template_sheet._cells[place]) for place, cell in worksheet._cells.items() if place in template_sheet._cells}


def merged_ranges(worksheet) -> frozenset[str]:
    return frozenset(merged.coord for merged in worksheet.merged_cells.ranges)


@dataclass
class EditedCells:
    before: dict[object, SheetBefore]
    source_path: str | None = None
    found: dict[object, list] = field(default_factory=dict)

    @cached_property
    def source(self):
        return open_workbook(self.source_path)

    @cached_property
    def shown_source(self):
        return open_workbook(self.source_path, data_only=True)

    def is_written(self, cell) -> bool:
        sheet = self.before.get(cell.parent)
        return sheet is None or cell not in sheet.cells or sheet.cells[cell].value != cell.value

    def changed(self, worksheet) -> list:
        if worksheet not in self.found:
            self.found[worksheet] = list(changed_cells(worksheet, self.before.get(worksheet)))
        return self.found[worksheet]

    def measured(self, worksheet) -> Iterable:
        sheet = self.before.get(worksheet)
        changed = self.changed(worksheet)
        if sheet is None:
            return changed
        narrowed = {column for column, width in grid_of(worksheet, {}).widths.items() if width < sheet.widths.get(column, 0)}
        reached = (cell for cell in worksheet._cells.values() if cell.data_type == "f" or cell.column in narrowed)
        return dict.fromkeys(chain(changed, texts_left_of(worksheet, changed), reached))

    def had_column(self, worksheet, column: int) -> bool:
        return worksheet in self.before and column <= max(self.before[worksheet].widths, default=0)


def changed_cells(worksheet, before: SheetBefore | None) -> Iterator:
    if before is None:
        yield from worksheet._cells.values()
        return
    anchors = {(merged.min_row, merged.min_col) for merged in worksheet.merged_cells.ranges if merged.coord not in before.merged}
    for place, cell in worksheet._cells.items():
        if cell.value is None:
            continue
        known = before.cells.get(cell)
        if known is None or known.value != cell.value or known.style != style_key(cell) or place in anchors:
            yield cell


def texts_left_of(worksheet, cells: Iterable) -> Iterator:
    for cell in cells:
        beside = (worksheet._cells.get((cell.row, column)) for column in range(cell.column - 1, 0, -1))
        text = next((other for other in beside if other is not None and other.value is not None), None)
        if text is not None and text.data_type == "s":
            yield text
