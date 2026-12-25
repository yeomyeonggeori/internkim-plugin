from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from functools import cached_property, partial
from itertools import chain
from math import ceil

from openpyxl.styles.fonts import DEFAULT_FONT
from openpyxl.utils import get_column_letter

from core.number_format import displayed
from sheet.cell_room import CELL_PADDING_PIXELS, MAXIMUM_DIGIT_PIXELS, SPACE_BESIDE_A_VALUE, column_width, drawn_pixels, font_request, needed_width, raised_row_points, row_points
from sheet.checks.number_display import Room, ValueOf, computed_values, narrow_numbers, rooms
from sheet.column_fit import wrapped_lines
from sheet.operations.formatting import changed_alignment
from sheet.operations.structure import set_column_width
from sheet.workbook.access import open_workbook
from sheet.workbook.package import Package, main_tag, worksheet_parts


WIDEST_TEXT_COLUMN = 48
SPILLING_ALIGNMENTS = (None, "general", "left")
WIDEST_CHARACTER = 2


class SourceCells:
    def __init__(self, path: str | None):
        self.path = path

    @cached_property
    def sheets(self) -> list:
        return open_workbook(self.path).worksheets if self.path else []

    @cached_property
    def unreadable(self) -> set[tuple[str, str, str]]:
        if not self.path:
            return set()
        shown = open_workbook(self.path, data_only=True)
        value_of = lambda cell: shown[cell.parent.title][cell.coordinate].value
        return {place(cell, value_of) for worksheet in self.sheets for cell, _, _ in unreadable_cells(worksheet, value_of)}

    @cached_property
    def low_rows(self) -> set[tuple[str, int]]:
        return {(worksheet.title, row) for worksheet in self.sheets for row, _ in low_rows(worksheet)}

    def used(self, title: str, column: int) -> bool:
        return any(worksheet.title == title and column <= worksheet.max_column for worksheet in self.sheets)


def place(cell, value_of: ValueOf) -> tuple[str, str, str]:
    return cell.parent.title, cell.coordinate, displayed(value_of(cell), cell.number_format).text


def written_text(cell) -> object:
    return cell.value if cell.data_type == "s" else None


def unreadable_cells(worksheet, value_of: ValueOf) -> Iterator[tuple[object, int, Room]]:
    return chain(narrow_numbers(worksheet, value_of), cut_texts(worksheet, value_of))


def cut_texts(worksheet, value_of: ValueOf) -> Iterator[tuple[object, int, Room]]:
    for cell, room in rooms(worksheet):
        value = value_of(cell) if is_drawn_at_size(cell) else None
        if not isinstance(value, str) or len(value) * WIDEST_CHARACTER * size_share(cell) < room.width:
            continue
        needed = max((needed_width(cell.font, piece) for piece in unbroken_pieces(cell, value)), default=0)
        if needed > room.width and needed > width_with_spill(cell, room):
            yield cell, needed if cell.data_type == "s" else min(needed, WIDEST_TEXT_COLUMN), room


def size_share(cell) -> float:
    return (cell.font.sz or DEFAULT_FONT.sz) / DEFAULT_FONT.sz


def unbroken_pieces(cell, value: str) -> list[str]:
    return value.split() if cell.alignment.wrap_text else [value.replace("\n", "")]


def is_drawn_at_size(cell) -> bool:
    return not (cell.alignment.shrink_to_fit or cell.alignment.textRotation)


def width_with_spill(cell, room: Room) -> float:
    if room.is_merged or cell.alignment.wrap_text or cell.alignment.horizontal not in SPILLING_ALIGNMENTS:
        return room.width
    width = room.width
    for column in range(cell.column + 1, room.grid.last_column + 1):
        if (cell.row, column) in room.grid.merged or not is_open_ground(cell, cell.parent._cells.get((cell.row, column))):
            return width
        width += room.grid.widths.get(column, 0)
    return float("inf") if cell.fill.fill_type is None else width


def is_open_ground(cell, beside) -> bool:
    if beside is None:
        return cell.fill.fill_type is None
    return beside.value is None and fill_index(beside) == fill_index(cell)


def fill_index(cell) -> int:
    return cell._style.fillId if cell._style else 0


def low_rows(worksheet) -> Iterator[tuple[int, float]]:
    rows = defaultdict(list)
    for cell, room in rooms(worksheet):
        rows[cell.row].append((cell, room))
    for row, places in rows.items():
        if worksheet.row_dimensions[row].height is not None or any(is_sized_by_excel(cell, room) for cell, room in places):
            continue
        points = max(needed_points(worksheet, cell, room) for cell, room in places)
        if points > row_points(worksheet):
            yield row, points


def is_sized_by_excel(cell, room: Room) -> bool:
    return not is_drawn_at_size(cell) or bool(cell.alignment.wrap_text) and not room.is_merged


def needed_points(worksheet, cell, room: Room) -> float:
    if room.rows > 1:
        return row_points(worksheet)
    lines = drawn_lines(cell, room) if cell.alignment.wrap_text and isinstance(cell.value, str) else 1
    return lines * raised_row_points(worksheet, cell.font.sz or DEFAULT_FONT.sz)


def drawn_lines(cell, room: Room) -> int:
    pixels = room.width * MAXIMUM_DIGIT_PIXELS - 2 * CELL_PADDING_PIXELS
    return len(wrapped_lines(cell.value, pixels, partial(drawn_pixels, font_request(cell.font))))


def fit_before_saving(workbook, before: SourceCells) -> dict:
    widened = fit_texts(workbook, before)
    raise_rows(workbook, before)
    return widened


def fit_saved_columns(package: Package, workbook, before: SourceCells, evaluation) -> dict:
    widened = widen(newly_unreadable(workbook, before, computed_values(evaluation)))
    write_columns(package, widened)
    return widened


def raise_rows(workbook, before: SourceCells) -> None:
    for worksheet in workbook.worksheets:
        for row, points in low_rows(worksheet):
            if (worksheet.title, row) not in before.low_rows:
                worksheet.row_dimensions[row].height = points


def fit_texts(workbook, before: SourceCells) -> dict:
    cut = newly_unreadable(workbook, before, written_text)
    for cell, needed, _ in cut:
        if needed > WIDEST_TEXT_COLUMN:
            cell.alignment = changed_alignment(cell.alignment, {"wrapText": True})
    return widen(cut)


def newly_unreadable(workbook, before: SourceCells, value_of: ValueOf) -> list[tuple[object, int, Room]]:
    found = [place_found for worksheet in workbook.worksheets for place_found in unreadable_cells(worksheet, value_of)]
    return [(cell, needed, room) for cell, needed, room in found if place(cell, value_of) not in before.unreadable]


def widen(cells: list[tuple[object, int, Room]]) -> dict:
    widths: dict = defaultdict(dict)
    for cell, needed, room in cells:
        roomy = needed + SPACE_BESIDE_A_VALUE
        shortfall = (min(roomy, WIDEST_TEXT_COLUMN) if cell.data_type == "s" else roomy) - room.width
        for column in room.columns if shortfall > 0 else ():
            grown = column_width(cell.parent, column) + shortfall / len(room.columns)
            widths[cell.parent][column] = max(widths[cell.parent].get(column, 0), ceil(grown))
    for worksheet, columns in widths.items():
        for column, width in columns.items():
            set_column_width(worksheet, column, width)
    return widths


def write_columns(package: Package, widened: dict) -> None:
    titles = {worksheet.title: worksheet for worksheet in widened}
    for part, title in worksheet_parts(package).items():
        if title not in titles:
            continue
        root = package.xml(part)
        for written in root.findall(main_tag("cols")):
            root.remove(written)
        columns = root.makeelement(main_tag("cols"), {})
        for column in titles[title].column_dimensions.to_tree():
            columns.append(root.makeelement(main_tag("col"), dict(column.attrib)))
        root.find(main_tag("sheetData")).addprevious(columns)
        package.set_xml(part, root)


def widened_columns(widened: list[dict], before: SourceCells) -> dict[str, dict[str, int]]:
    sheets = defaultdict(dict)
    for worksheet, columns in (entry for widths in widened for entry in widths.items()):
        for column in sorted(filter(partial(before.used, worksheet.title), columns)):
            sheets[worksheet.title][get_column_letter(column)] = columns[column]
    return dict(sheets)
