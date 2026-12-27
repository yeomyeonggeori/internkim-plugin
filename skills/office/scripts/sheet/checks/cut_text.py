from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from math import ceil

from openpyxl.styles.fonts import DEFAULT_FONT
from openpyxl.utils import get_column_letter

from core.excel_limits import MAXIMUM_ROW_POINTS
from core.office_result import Issue
from sheet.cell_lines import cell_lines
from sheet.cell_room import CELL_PADDING_PIXELS, DEFAULT_ROW_POINTS, INDENT_PIXELS, column_pixels, drawn_pixels, font_request, needed_width, row_points
from sheet.checks.number_display import Room, ValueOf, computed_values, rooms
from sheet.sheet_definitions import TEXT_CUT


HIDDEN_PART_OF_A_LINE = 0.5
WIDEST_COLUMN_OFFERED = 60
LISTED_CELL_LIMIT = 12
SHOWN_TEXT_LENGTH = 40


@dataclass(frozen=True)
class CutText:
    cell: object
    text: str
    points_needed: float = 0
    width_needed: float = 0

    @property
    def sheet(self) -> str:
        return self.cell.parent.title

    @property
    def shown(self) -> str:
        return " ".join(self.text.split())[:SHOWN_TEXT_LENGTH]


def cut_texts(worksheet, value_of: ValueOf) -> Iterator[CutText]:
    for cell, room in rooms(worksheet):
        text = value_of(cell)
        if not isinstance(text, str) or not text.strip() or is_hidden_row(worksheet, cell.row) or cell.alignment.textRotation or cell.alignment.shrink_to_fit:
            continue
        found = text_past_its_row(worksheet, cell, room, text) if cell.alignment.wrap_text else text_past_its_column(worksheet, cell, room, text)
        if found:
            yield found


def text_past_its_row(worksheet, cell, room: Room, text: str) -> CutText | None:
    height = set_height(worksheet, cell.row, room)
    if height is None:
        return None
    line = DEFAULT_ROW_POINTS * (cell.font.sz or DEFAULT_FONT.sz) / DEFAULT_FONT.sz
    needed = line * len(cell_lines(font_request(cell.font), text, room_pixels(room), cell.alignment.indent))
    return CutText(cell, text, points_needed=needed) if needed - height > line * HIDDEN_PART_OF_A_LINE else None


def room_pixels(room: Room) -> float:
    return sum(column_pixels(room.grid.widths[column]) for column in room.columns)


def set_height(worksheet, row: int, room: Room) -> float | None:
    heights = [worksheet.row_dimensions[number].height for number in range(row, row + room.rows)]
    if not room.is_merged:
        return heights[0]
    return sum(height or row_points(worksheet) for height in heights)


def text_past_its_column(worksheet, cell, room: Room, text: str) -> CutText | None:
    if "\n" in text or cell.alignment.horizontal not in (None, "general", "left") or not is_beside_a_value(worksheet, cell.row, room):
        return None
    pixels = drawn_pixels(font_request(cell.font), text) + 2 * CELL_PADDING_PIXELS + INDENT_PIXELS * (cell.alignment.indent or 0)
    return CutText(cell, text, width_needed=needed_width(cell.font, text)) if pixels > room_pixels(room) else None


def is_beside_a_value(worksheet, row: int, room: Room) -> bool:
    beside = next((column for column in range(room.columns[-1] + 1, room.grid.last_column + 1) if column in room.grid.widths), None)
    held = worksheet._cells.get((row, beside)) if beside else None
    return held is not None and held.value not in (None, "")


def is_hidden_row(worksheet, row: int) -> bool:
    return bool(worksheet.row_dimensions[row].hidden) if row in worksheet.row_dimensions else False


def cut_text_issues(workbook, evaluation) -> list[Issue]:
    issues = []
    for worksheet in workbook.worksheets:
        cut = list(cut_texts(worksheet, computed_values(evaluation)))
        short = [text for text in cut if text.points_needed]
        narrow = defaultdict(list)
        for text in cut:
            if text.width_needed:
                narrow[text.cell.column].append(text)
        issues += [short_rows_issue(worksheet, short)] if short else []
        issues += [narrow_column_issue(worksheet, column, texts) for column, texts in sorted(narrow.items())]
    return issues


def short_rows_issue(worksheet, texts: list[CutText]) -> Issue:
    points = {}
    for text in texts:
        points[text.cell.row] = max(points.get(text.cell.row, 0), min(ceil(text.points_needed), MAXIMUM_ROW_POINTS))
    heights = [{"op": "set_row_height", "sheet": worksheet.title, "row": row, "height": needed} for row, needed in sorted(points.items())]
    return TEXT_CUT.issue(f"{len(points)} rows on {worksheet.title} are lower than their wrapped text, so its last lines are hidden: {listed(texts)}", place_of(texts[0]), fix=heights)


def narrow_column_issue(worksheet, column: int, texts: list[CutText]) -> Issue:
    letter, needed = get_column_letter(column), ceil(max(text.width_needed for text in texts))
    message = f"{len(texts)} texts in column {letter} of {worksheet.title} are wider than the column and stop at the filled cell beside them: {listed(texts)}"
    if needed > WIDEST_COLUMN_OFFERED:
        return TEXT_CUT.issue(message, place_of(texts[0]), suggestion=f"wrap the text of column {letter}, or widen the column")
    return TEXT_CUT.issue(message, place_of(texts[0]), fix=[{"op": "set_column_width", "sheet": worksheet.title, "column": letter, "width": needed}])


def place_of(text: CutText) -> str:
    return f"{text.sheet}!{text.cell.coordinate}"


def listed(texts: list[CutText]) -> str:
    hidden = len(texts) - LISTED_CELL_LIMIT
    return ", ".join(text.cell.coordinate for text in texts[:LISTED_CELL_LIMIT]) + (f" and {hidden} more" if hidden > 0 else "")
