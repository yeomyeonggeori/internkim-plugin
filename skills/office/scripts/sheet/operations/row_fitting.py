from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from openpyxl.styles.fonts import DEFAULT_FONT

from core.units import pixels_to_points
from sheet.cell_lines import cell_lines
from sheet.cell_room import FONTS, INDENT_PIXELS, MAXIMUM_DIGIT_PIXELS, font_request, raised_row_points, row_points
from sheet.checks.number_display import Room, ValueOf, computed_values, rooms
from sheet.column_fit import drawn_line_count
from sheet.operations.edited_cells import EditedCells
from sheet.operations.fitting import is_drawn_at_size
from sheet.workbook.package import Package
from sheet.workbook.row_heights import RowHeight, write_heights


@dataclass(frozen=True)
class CellNeed:
    cell: object
    is_merged: bool
    row_points: float = 0.0
    text_points: float = 0.0
    widest_text_points: float = 0.0

    def is_more_than(self, before: CellNeed | None) -> bool:
        return before is None or self.row_points > before.row_points or self.text_points > before.text_points


def fit_saved_rows(package: Package, workbook, edited: EditedCells, evaluation) -> dict[str, dict[str, float]]:
    kept = {worksheet: edited.kept_heights(worksheet) for worksheet in workbook.worksheets}
    fitted = {worksheet: dict(fitted_heights(worksheet, edited, computed_values(evaluation), heights)) for worksheet, heights in kept.items()}
    write_heights(package, {worksheet.title: automatic(heights) | fitted[worksheet] for worksheet, heights in kept.items()})
    grown = {worksheet.title: {str(row): height.points for row, height in sorted(heights.items()) if row in kept[worksheet] and not height.is_automatic} for worksheet, heights in fitted.items()}
    return {title: rows for title, rows in grown.items() if rows}


def keep_automatic_heights(package: Package, workbook, edited: EditedCells) -> None:
    write_heights(package, {worksheet.title: automatic(edited.kept_heights(worksheet)) for worksheet in workbook.worksheets})


def automatic(heights: dict[int, RowHeight]) -> dict[int, RowHeight]:
    return {row: height for row, height in heights.items() if height.is_automatic}


def fitted_heights(worksheet, edited: EditedCells, value_of: ValueOf, kept: dict[int, RowHeight]) -> Iterator[tuple[int, RowHeight]]:
    changed = set(edited.changed(worksheet))
    unsized = {cell.row for cell in changed if not has_height(worksheet, cell.row)}
    yield from low_rows(worksheet, unsized, value_of)
    held = {cell.row for cell in edited.measured(worksheet) if cell.row in kept and (cell in changed or cell.alignment.wrap_text)}
    if held:
        yield from refitted_rows(worksheet, held, edited, value_of, kept)


def has_height(worksheet, row: int) -> bool:
    dimension = worksheet.row_dimensions.get(row)
    return dimension is not None and dimension.height is not None


def low_rows(worksheet, rows: set[int], value_of: ValueOf) -> Iterator[tuple[int, RowHeight]]:
    for row, places in rooms_by_row(worksheet, rows).items():
        if any(is_sized_by_excel(cell, room) for cell, room in places):
            continue
        points = max(cell_need(cell, room, value_of).row_points for cell, room in places)
        if points > row_points(worksheet):
            yield row, RowHeight(round(points, 2), False)


def is_sized_by_excel(cell, room: Room) -> bool:
    return not is_drawn_at_size(cell) or bool(cell.alignment.wrap_text) and not room.is_merged


def refitted_rows(worksheet, rows: set[int], edited: EditedCells, value_of: ValueOf, kept: dict[int, RowHeight]) -> Iterator[tuple[int, RowHeight]]:
    source_rows = {row: edited.source_row(worksheet, row) for row in rows}
    now = needs_by_row(worksheet, rows, value_of)
    before = needs_by_row(edited.source_sheet(worksheet), set(source_rows.values()), edited.shown_before)
    for row in sorted(rows):
        fitted = refitted(kept[row], now.get(row, []), before.get(source_rows[row], []), edited)
        if fitted != kept[row]:
            yield row, fitted


def refitted(kept: RowHeight, now: list[CellNeed], before: list[CellNeed], edited: EditedCells) -> RowHeight:
    needed_before = {need.cell.coordinate: need for need in before}
    outgrown = [need for need in now if has_outgrown(kept.points, need, needed_before.get(edited.coordinate_before(need.cell)))]
    if not kept.is_automatic:
        return RowHeight(max([kept.points, *(round(need.row_points, 2) for need in outgrown)]), False)
    points = automatic_points(kept.points, [need for need in now if not need.is_merged], [need for need in before if not need.is_merged])
    merged = max((need.row_points for need in outgrown if need.is_merged), default=0.0)
    return RowHeight(round(merged, 2), False) if merged > points else RowHeight(points, True)


def has_outgrown(points: float, now: CellNeed, before: CellNeed | None) -> bool:
    fitted_before = before is None or before.text_points <= points
    return fitted_before and now.widest_text_points > points and now.is_more_than(before)


def automatic_points(points: float, now: list[CellNeed], before: list[CellNeed]) -> float:
    if not now or before and tallest(now) == tallest(before):
        return points
    needed = tallest(now)[0]
    return round(max(points * needed / tallest(before)[0] if before else points, needed), 2)


def tallest(needs: list[CellNeed]) -> tuple[float, float]:
    return max(need.row_points for need in needs), max(need.text_points for need in needs)


def needs_by_row(worksheet, rows: set[int], value_of: ValueOf) -> dict[int, list[CellNeed]]:
    return {row: [cell_need(cell, room, value_of) for cell, room in places if room.rows == 1 and is_drawn_at_size(cell)] for row, places in rooms_by_row(worksheet, rows).items()}


def rooms_by_row(worksheet, rows: set[int]) -> dict[int, list[tuple[object, Room]]]:
    places = defaultdict(list)
    for cell, room in rooms(worksheet, [cell for (row, _), cell in worksheet._cells.items() if row in rows]):
        places[cell.row].append((cell, room))
    return places


def cell_need(cell, room: Room, value_of: ValueOf) -> CellNeed:
    if room.rows > 1:
        return CellNeed(cell, room.is_merged)
    value = value_of(cell)
    text = value if cell.alignment.wrap_text and isinstance(value, str) else ""
    width, indent = room.width * MAXIMUM_DIGIT_PIXELS, cell.alignment.indent or 0
    request = font_request(cell.font)
    line = pixels_to_points(FONTS.line_height(request))
    most_lines = drawn_line_count(cell.font, text, width - INDENT_PIXELS * indent)
    size = cell.font.sz or DEFAULT_FONT.sz
    return CellNeed(cell, room.is_merged, raised_row_points(cell.parent, size, most_lines), line * len(cell_lines(request, text, width, indent)), line * most_lines)
