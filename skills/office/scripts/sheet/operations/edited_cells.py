from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from itertools import chain

from openpyxl.utils import get_column_letter

from sheet.cell_room import style_key
from sheet.checks.number_display import grid_of
from sheet.workbook.access import open_workbook
from sheet.workbook.package import Package
from sheet.workbook.row_heights import RowHeight, automatic_rows


@dataclass(frozen=True)
class CellBefore:
    place: tuple[int, int]
    value: object
    style: bytes


@dataclass(frozen=True)
class RowBefore:
    row: int
    height: RowHeight


@dataclass(frozen=True)
class SheetBefore:
    title: str
    cells: dict[object, CellBefore]
    merged: frozenset[str]
    widths: dict[int, float]
    rows: dict[object, RowBefore]


def cell_before(cell) -> CellBefore:
    return CellBefore((cell.row, cell.column), cell.value, style_key(cell))


def sheets_before(workbook, package: Package) -> dict[object, SheetBefore]:
    automatic = automatic_rows(package)
    return {worksheet: sheet_before(worksheet, {cell: cell_before(cell) for cell in worksheet._cells.values()}, rows_before(worksheet, worksheet, automatic)) for worksheet in workbook.worksheets}


def sheet_before(worksheet, cells: dict[object, CellBefore], rows: dict[object, RowBefore]) -> SheetBefore:
    return SheetBefore(worksheet.title, cells, merged_ranges(worksheet), grid_of(worksheet, {}).widths, rows)


def rows_before(worksheet, source, automatic: dict[str, set[int]]) -> dict[object, RowBefore]:
    heights = {row: dimension.height for row, dimension in source.row_dimensions.items() if dimension.height is not None}
    held = {row: RowBefore(row, RowHeight(height, row in automatic.get(source.title, ()))) for row, height in heights.items()}
    return {dimension: held[row] for row, dimension in worksheet.row_dimensions.items() if row in held}


def sheets_before_filling(filled, template, package: Package) -> dict[object, SheetBefore]:
    automatic, sources = automatic_rows(package), {worksheet: template[worksheet.title] for worksheet in filled.worksheets}
    return {worksheet: sheet_before(source, cells_before_filling(worksheet, source), rows_before(worksheet, source, automatic)) for worksheet, source in sources.items()}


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

    def source_sheet(self, worksheet):
        return self.source[self.before[worksheet].title]

    def shown_before(self, cell) -> object:
        return self.shown_source[cell.parent.title]._cells[cell.row, cell.column].value if cell.data_type == "f" else cell.value

    def coordinate_before(self, cell) -> str | None:
        known = self.before[cell.parent].cells.get(cell)
        return known and f"{get_column_letter(known.place[1])}{known.place[0]}"

    def source_row(self, worksheet, row: int) -> int:
        return self.before[worksheet].rows[worksheet.row_dimensions[row]].row

    def kept_heights(self, worksheet) -> dict[int, RowHeight]:
        known = self.before[worksheet].rows if worksheet in self.before else {}
        held = {row: (dimension.height, known[dimension].height) for row, dimension in worksheet.row_dimensions.items() if dimension in known}
        return {row: height for row, (points, height) in held.items() if points == height.points}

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
