from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
import datetime
import re

from openpyxl.styles.fonts import DEFAULT_FONT
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.worksheet.print_settings import PrintArea

from core.number_format import Displayed, displayed
from render.office_preview import PageGeometry, Preview, escaped, page_section, pixels, positioned, style_attribute
from core.units import emu_to_pixels, inches_to_pixels, millimetres_to_pixels, points_to_pixels
from fonts.registry import OFFICE_KOREAN_FAMILY
from fonts.preview import FontRegistry, FontRequest, css_font_family, draws_scripts_apart, script_font_family, script_runs
from sheet.cell_lines import cell_lines, drawn_points
from sheet.cell_room import CELL_PADDING_PIXELS, INDENT_PIXELS, column_pixels, default_column_width, font_request, is_general, on_one_line, raised_row_points, row_points
from sheet.operations.formatting import STACKED_ROTATION, rotation_degrees
from core.office_result import Issue
from sheet.sheet_definitions import READABLE_PRINT_POINTS, SHEET_PRINTS_SMALL, SHEET_PRINTS_WIDE
from sheet.operations.objects import EXCEL_DEFAULT_FIT_PAGES, is_fitted_to_pages
from sheet.operations.charts import DEFAULT_ANCHOR_GAP, anchor_cell
from sheet.preview.colors import css_color, theme_family, theme_palette
from sheet.preview.conditional import ConditionalStyles
from sheet.preview.charts import chart_html, chart_kind, chart_title, drawing_box, image_html, is_whole
from sheet.preview.text_runs import VISIBLE_PIXELS, TextRun, is_text, text_runs
from core.page_sizes import DEFAULT_PAPER, PAPER_BY_SPREADSHEET_CODE


FIT_SEARCH_STEPS = 30
CELL_SEAT_PIXELS = 2
ROUNDING_PIXELS = 1
GENERAL_DECIMALS = 9
GRIDLINE = "1px solid #d0d0d0"
BORDER_STYLES = {
    "thin": ("1px", "solid"), "hair": ("1px", "solid"), "medium": ("2px", "solid"), "thick": ("3px", "solid"), "double": ("3px", "double"),
    "dashed": ("1px", "dashed"), "dotted": ("1px", "dotted"), "mediumDashed": ("2px", "dashed"), "dashDot": ("1px", "dashed"),
    "mediumDashDot": ("2px", "dashed"), "dashDotDot": ("1px", "dotted"), "mediumDashDotDot": ("2px", "dotted"), "slantDashDot": ("2px", "dashed"),
}
HORIZONTAL = {"left": "flex-start", "center": "center", "right": "flex-end", "centerContinuous": "center", "justify": "flex-start", "fill": "flex-start", "distributed": "center"}
VERTICAL = {"top": "flex-start", "center": "center", "bottom": "flex-end", "justify": "flex-start", "distributed": "center"}
HEADER_SIDES = ("left", "center", "right")
HEADER_POINTS = 9
HEADER_CODES = (("&P", "{page}"), ("&N", "{pages}"), ("&A", "{sheet}"), ("&F", "{file}"), ("&D", "{date}"), ("&T", ""), ("&B", ""), ("&I", ""), ("&U", ""), ("&&", "&"))
HEADER_FORMATTING = re.compile(r'&K[0-9A-Fa-f]{6}|&"[^"]*"|&\d+|&[SXYEOHG]')


@dataclass
class SheetFrame:
    worksheet: object
    values: object
    columns: list[int]
    rows: list[int]
    widths: dict[int, float]
    heights: dict[int, float]
    merges: dict[tuple[int, int], tuple[int, int]]
    covered: set
    runs: dict[tuple[int, int], TextRun]
    filled_columns: range
    title_rows: list[int] = field(default_factory=list)
    title_columns: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class PrintLayout:
    frame: SheetFrame
    geometry: PageGeometry
    scale: float
    column_chunks: list[list[int]]


@dataclass(frozen=True)
class PrintExtent:
    column_widths: list[float]
    height: float


@dataclass(frozen=True)
class ChartMove:
    chart: int
    anchor: str


@dataclass(frozen=True)
class PageFit:
    orientation: str
    width_pages: int


@dataclass(frozen=True)
class PrintPlan:
    moves: list[ChartMove]
    fit: PageFit | None
    scale: float
    body_points: float


class SheetPreviewer:
    def __init__(self, workbook, values, file_name: str, palette: tuple, fonts: FontRegistry, preview: Preview):
        self.workbook = workbook
        self.values = values
        self.file_name = file_name
        self.palette = palette
        self.title_family = theme_family(workbook.loaded_theme, "majorFont")
        self.text_family = theme_family(workbook.loaded_theme, "minorFont")
        self.fonts = fonts
        self.preview = preview
        self.page_painted = False
        self.page_drawings: list[dict] = []
        self.page_contents: list[dict] = []
        self.print_issues: list[Issue] = []
        self.formula_matches: dict[int, set] = {}

    def sheet_pages(self, worksheet, sheet_values) -> list[tuple[PageGeometry, list[int], list[int], float, SheetFrame]]:
        layout = self.print_layout(worksheet, sheet_values)
        if layout is None:
            return []
        frame, geometry, scale = layout.frame, layout.geometry, layout.scale
        self.print_issues.extend(print_layout_issues(worksheet, layout))
        row_chunks = chunks_under_titles(frame.rows, frame.heights, frame.title_rows, geometry.content_height / scale, break_places(worksheet.row_breaks))
        return [(geometry, columns, rows, scale, frame) for columns in layout.column_chunks for rows in row_chunks if holds_cells_or_text(frame, columns, rows)]

    def print_layout(self, worksheet, sheet_values) -> PrintLayout | None:
        frame = self.frame(worksheet, sheet_values)
        if frame is None:
            return None
        geometry = page_geometry(worksheet)
        scale = print_scale(worksheet, frame_extent(frame), geometry)
        column_chunks = chunks_under_titles(frame.columns, frame.widths, frame.title_columns, geometry.content_width / scale, chosen_column_breaks(worksheet))
        return PrintLayout(frame, geometry, scale, column_chunks)

    def frame(self, worksheet, sheet_values) -> SheetFrame | None:
        bounds = print_bounds(worksheet, sheet_values)
        if bounds is None:
            return None
        merges, covered = merge_maps(worksheet)
        width_of = sheet_column_pixels(worksheet)
        runs = {(run.row, run.column): run for run in text_runs(worksheet, sheet_values, covered, width_of) if not row_hidden(worksheet, run.row)}
        min_column, min_row, max_column, max_row = bounds if worksheet.print_area else reached_bounds(bounds, runs)
        column_settings = column_dimension_map(worksheet)
        columns = [column for column in range(min_column, max_column + 1) if not column_settings.get(column, {}).get("hidden")]
        rows = [row for row in range(min_row, max_row + 1) if not row_hidden(worksheet, row)]
        widths = {column: column_pixels(column_settings.get(column, {}).get("width") or default_column_width(worksheet)) for column in columns}
        # Excel's row AutoFit ignores merged cells (Microsoft support, "Change the column width or row height in Excel")
        held = {cells[0].row: cells for cells in sheet_values.iter_rows()}
        heights = {row: row_height(worksheet, row, held.get(row, ()), covered, width_of) for row in rows}
        printed_runs = {(row, column): run for (row, column), run in runs.items() if row in heights and column in widths}
        return SheetFrame(worksheet, sheet_values, columns, rows, widths, heights, merges, covered, printed_runs, range(bounds[0], bounds[2] + 1), print_title_rows(worksheet, rows), print_title_columns(worksheet, columns))

    def page_html(self, page_number: int, page_count: int, geometry: PageGeometry, columns: list[int], rows: list[int], scale: float, frame: SheetFrame) -> str:
        grid = self.grid_html(frame, columns, rows, scale)
        if not self.page_painted:
            self.preview.blank_pages.append(f"page {page_number} ({frame.worksheet.title})")
        self.page_contents.append(page_content(page_number, frame, columns, rows, self.page_drawings))
        grid_width = sum(frame.widths[column] for column in columns) * scale
        left = geometry.margin_left + max(0.0, (geometry.content_width - grid_width) / 2) if frame.worksheet.print_options.horizontalCentered else geometry.margin_left
        parts = [positioned(left, geometry.margin_top, grid_width, grid)]
        substitutions = {"page": page_number, "pages": page_count, "sheet": frame.worksheet.title, "file": self.file_name, "date": datetime.date.today().isoformat()}
        parts.extend(self.header_footer_html(frame.worksheet, geometry, substitutions))
        return page_section(page_number, geometry, "".join(parts))

    def header_footer_html(self, worksheet, geometry: PageGeometry, substitutions: dict) -> list[str]:
        parts = []
        for block, top in ((worksheet.oddHeader, geometry.header_distance), (worksheet.oddFooter, geometry.height - geometry.footer_distance - 16)):
            for side in HEADER_SIDES:
                part = getattr(block, side)
                if part is not None and part.text:
                    content = header_text(part.text).format(**substitutions)
                    request = FontRequest(DEFAULT_FONT.name, OFFICE_KOREAN_FAMILY, part.size or HEADER_POINTS)
                    self.fonts.use(request, content)
                    font = {"font-size": pixels(points_to_pixels(request.size)), "font-family": css_font_family(request.latin, request.east_asia), "color": f"#{part.color.lower()}" if part.color else None}
                    parts.append(positioned(geometry.margin_left, top, geometry.content_width, script_spans(request, content), {"text-align": side, "white-space": "pre", **font}))
        return parts

    def grid_html(self, frame: SheetFrame, columns: list[int], rows: list[int], scale: float) -> str:
        column_index = {column: index for index, column in enumerate(columns)}
        row_index = {row: index for index, row in enumerate(rows)}
        conditional = ConditionalStyles(frame.worksheet, frame.values, self.palette, self.formula_matches)
        backgrounds, texts = [], []
        for row in rows:
            for column in columns:
                if (row, column) in frame.covered and (row, column) not in frame.merges:
                    continue
                background, text = self.cell_html(frame, row, column, columns, rows, column_index, row_index, scale, conditional)
                backgrounds.append(background)
                texts.append(text)
        texts.extend(self.carried_html(frame, run, columns, row_index, scale, conditional) for run in frame.runs.values() if run.row in row_index and run.column not in column_index and run.is_seen_in(columns))
        overlays = self.drawings_html(frame, columns, rows, scale)
        self.page_painted = bool(overlays) or any(backgrounds) or any(texts)
        declarations = {
            "position": "relative",
            "display": "grid",
            "grid-template-columns": " ".join(pixels(frame.widths[column] * scale) for column in columns),
            "grid-template-rows": " ".join(pixels(frame.heights[row] * scale) for row in rows),
            "width": pixels(sum(frame.widths[column] for column in columns) * scale),
        }
        return f"<div{style_attribute(declarations)}>{''.join(backgrounds)}{''.join(texts)}{overlays}</div>"

    def cell_html(self, frame: SheetFrame, row: int, column: int, columns: list[int], rows: list[int], column_index: dict, row_index: dict, scale: float, conditional: ConditionalStyles) -> tuple[str, str]:
        worksheet = frame.worksheet
        cell = worksheet.cell(row=row, column=column)
        value = frame.values.cell(row=row, column=column).value
        last_row, last_column = frame.merges.get((row, column), (row, column))
        row_span = sum(1 for candidate in rows if row <= candidate <= last_row)
        column_span = sum(1 for candidate in columns if column <= candidate <= last_column)
        placement = {"grid-column": f"{column_index[column] + 1} / span {max(column_span, 1)}", "grid-row": f"{row_index[row] + 1} / span {max(row_span, 1)}"}
        extra = conditional.style_for(row, column, value)
        background = {**placement, "box-sizing": "border-box", "background": extra.get("background") or fill_color(cell, self.palette), **self.border_css(frame, row, column, last_row, last_column, scale)}
        bar = extra.get("bar")
        bar_html = f'<div{style_attribute({"width": f"{bar[0]:.1f}%", "height": "70%", "background": bar[1], "margin-top": "2px"})}></div>' if bar else ""
        text = displayed(value, cell.number_format)
        width = sum(frame.widths[candidate] for candidate in columns if column <= candidate <= last_column) * scale
        painted = bar_html or any(name.startswith("border") or (name == "background" and value_set) for name, value_set in background.items())
        background_html = f"<div{style_attribute(background)}>{bar_html}</div>" if painted else ""
        return background_html, self.text_html(cell, text, value, placement, width, scale, extra, frame, row, column, columns)

    def carried_html(self, frame: SheetFrame, run: TextRun, columns: list[int], row_index: dict, scale: float, conditional: ConditionalStyles) -> str:
        cell = frame.worksheet.cell(row=run.row, column=run.column)
        value = frame.values.cell(row=run.row, column=run.column).value
        placement = {"grid-row": f"{row_index[run.row] + 1} / span 1"}
        return self.text_html(cell, displayed(value, cell.number_format), value, placement, 0, scale, conditional.style_for(run.row, run.column, value), frame, run.row, run.column, columns)

    def text_html(self, cell, text: Displayed, value, placement: dict, width: float, scale: float, extra: dict, frame: SheetFrame, row: int, column: int, columns: list[int]) -> str:
        if not text.text:
            return ""
        font = cell.font
        is_bold = bool(font.b or extra.get("bold"))
        request = replace(font_request(font, scale), bold=is_bold)
        alignment = cell.alignment
        turned = rotation_style(alignment.textRotation)
        horizontal = alignment.horizontal or ("right" if text.is_number else "center" if isinstance(value, bool) else "left")
        wraps = bool(alignment.wrap_text) and isinstance(value, str)
        if alignment.textRotation == STACKED_ROTATION:
            content = stacked(text.text)
        elif wraps:
            content = text.text if turned else "\n".join(cell_lines(replace(font_request(font), bold=is_bold), text.text, width / scale, alignment.indent))
        else:
            content = on_one_line(text.text)
        room = max(width - 2 * CELL_PADDING_PIXELS * scale, 1)
        if alignment.shrink_to_fit and not wraps and not turned:
            request = self.shrunk(request, content, room)
        elif text.is_number and not alignment.textRotation:
            content = self.fitted_number(cell, value, content, request, room)
        self.fonts.use(request, content)
        run = frame.runs.get((row, column))
        declarations = {
            **placement,
            "display": "flex",
            "justify-content": "center" if turned else HORIZONTAL.get(horizontal, "flex-start"),
            "align-items": "center" if turned else VERTICAL.get(alignment.vertical or "bottom", "flex-end"),
            "padding": f"0 {pixels(CELL_PADDING_PIXELS * scale)}",
            "padding-bottom": pixels(CELL_SEAT_PIXELS * scale) if (alignment.vertical or "bottom") == "bottom" else None,
            "padding-left": pixels((CELL_PADDING_PIXELS + INDENT_PIXELS * (alignment.indent or 0)) * scale) if alignment.indent else None,
            "box-sizing": "border-box",
            "clip-path": None if is_slanted(alignment.textRotation) else f"inset(-{ROUNDING_PIXELS}px)",
            "white-space": "pre",
            "font-family": css_font_family(request.latin, request.east_asia),
            "font-size": pixels(points_to_pixels(request.size)),
            "font-weight": "700" if is_bold else None,
            "font-style": "italic" if font.i else None,
            "color": extra.get("color") or text.color or css_color(font.color, self.palette),
            "line-height": pixels(self.fonts.line_height(request)),
            "text-align": horizontal if horizontal in ("left", "center", "right") else None,
        }
        span = {"text-decoration": text_decoration(font), **turned}
        if run is not None:
            seen = [candidate for candidate in columns if run.first_column <= candidate <= run.last_column]
            declarations |= {"grid-column": f"{columns.index(seen[0]) + 1} / span {len(seen)}", "justify-content": "flex-start", "padding": "0", "padding-left": None}
            span |= {"margin-left": pixels((run.start + pixels_between(frame, seen[0], column)) * scale), "flex-shrink": "0"}
        words = f"<span{style_attribute(span)}>{script_spans(request, content)}</span>"
        return f"<div{style_attribute(declarations)}>{turned_line(words) if turned else words}</div>"

    def shrunk(self, request: FontRequest, content: str, room: float) -> FontRequest:
        return replace(request, size=request.size * room / max(self.fonts.width(request, content), room))

    def fitted_number(self, cell, value, content: str, request: FontRequest, room: float) -> str:
        rounded = (f"{value:.{decimals}f}" for decimals in range(GENERAL_DECIMALS, -1, -1)) if is_general(cell.number_format) and isinstance(value, float) else ()
        shown = next((text for text in (content, *rounded) if self.fonts.width(request, text) <= room), None)
        return shown or "#" * max(1, int(room // max(self.fonts.width(request, "#"), 1)))

    def border_css(self, frame: SheetFrame, row: int, column: int, last_row: int, last_column: int, scale: float) -> dict:
        worksheet = frame.worksheet
        first = worksheet.cell(row=row, column=column).border
        last = worksheet.cell(row=last_row, column=last_column).border
        sides = {"top": first.top, "left": first.left, "bottom": last.bottom, "right": last.right}
        declarations = {}
        gridlines = bool(frame.worksheet.print_options.gridLines)
        for side, border in sides.items():
            value = border_value(border, self.palette)
            neighbor = neighbor_border(worksheet, row, column, side) if side in ("left", "top") else None
            if neighbor is not None and (value is None or border_value(neighbor, self.palette) == value):
                continue
            if value is None and gridlines and side in ("right", "bottom"):
                value = GRIDLINE
            if value is not None:
                declarations[f"border-{side}"] = value
        return declarations

    def drawings_html(self, frame: SheetFrame, columns: list[int], rows: list[int], scale: float) -> str:
        body_rows = [row for row in rows if row not in frame.title_rows]
        page_width = sum(frame.widths[column] for column in columns) * scale
        body_height = sum(frame.heights[row] for row in body_rows) * scale
        title_height = sum(frame.heights[row] for row in rows if row in frame.title_rows) * scale
        self.page_drawings = []
        html = []
        for chart in getattr(frame.worksheet, "_charts", []):
            box = drawing_box(chart.anchor, frame, columns, body_rows, scale)
            if box is not None:
                families = (self.fonts.chart_family(family) for family in (self.title_family, self.text_family))
                html.append(chart_html(chart, box, self.values, self.palette, self.preview, scale, *families))
                self.page_drawings.append({"chart": chart_title(chart) or None, "type": chart_kind(chart), "shown": "whole" if is_whole(box, page_width, body_height) else "part, cut at the page edge"})
        for image in getattr(frame.worksheet, "_images", []):
            box = drawing_box(image.anchor, frame, columns, body_rows, scale, image)
            if box is not None:
                html.append(image_html(image, box))
                self.page_drawings.append({"image": True, "shown": "whole" if is_whole(box, page_width, body_height) else "part, cut at the page edge"})
        if not html:
            return ""
        clip = {"position": "absolute", "left": "0", "top": pixels(title_height), "width": pixels(page_width), "height": pixels(body_height), "overflow": "hidden"}
        return f"<div{style_attribute(clip)}>{''.join(html)}</div>"


def page_geometry(worksheet) -> PageGeometry:
    setup = worksheet.page_setup
    width_inches, height_inches = PAPER_BY_SPREADSHEET_CODE.get(int(setup.paperSize or DEFAULT_PAPER.spreadsheet_code), DEFAULT_PAPER).inches
    if page_orientation(worksheet) == "landscape":
        width_inches, height_inches = height_inches, width_inches
    margins = worksheet.page_margins
    return PageGeometry(
        width=inches_to_pixels(width_inches),
        height=inches_to_pixels(height_inches),
        margin_top=inches_to_pixels(margins.top if margins.top is not None else 0.75),
        margin_right=inches_to_pixels(margins.right if margins.right is not None else 0.7),
        margin_bottom=inches_to_pixels(margins.bottom if margins.bottom is not None else 0.75),
        margin_left=inches_to_pixels(margins.left if margins.left is not None else 0.7),
        header_distance=inches_to_pixels(margins.header if margins.header is not None else 0.3),
        footer_distance=inches_to_pixels(margins.footer if margins.footer is not None else 0.3),
    )


def page_orientation(worksheet) -> str:
    return "landscape" if worksheet.page_setup.orientation == "landscape" else "portrait"


def page_content(page_number: int, frame: SheetFrame, columns: list[int], rows: list[int], drawings: list[dict]) -> dict:
    body_rows = [row for row in rows if row not in frame.title_rows] or rows
    repeats_columns = columns[0] in frame.title_columns and columns != list(range(columns[0], columns[-1] + 1))
    body_columns = [column for column in columns if not repeats_columns or column not in frame.title_columns] or columns
    cells = f"{get_column_letter(body_columns[0])}{body_rows[0]}:{get_column_letter(body_columns[-1])}{body_rows[-1]}"
    content = {"page": page_number, "sheet": frame.worksheet.title, "cells": cells}
    titles = [row for row in rows if row in frame.title_rows]
    if titles:
        content["repeatedRows"] = f"{titles[0]}:{titles[-1]}"
    if repeats_columns:
        content["repeatedColumns"] = f"{get_column_letter(frame.title_columns[0])}:{get_column_letter(frame.title_columns[-1])}"
    if drawings:
        content["drawings"] = drawings
    return content


def chunks_under_titles(items: list[int], sizes: dict[int, float], titles: list[int], limit: float, breaks: set) -> list[list[int]]:
    body = [item for item in items if item not in titles]
    first, *rest = chunks(body, [sizes[item] for item in body], limit - sum(sizes[title] for title in titles), breaks)
    return [sorted(titles + first), *(titles + later for later in rest)]


def break_places(breaks) -> set[int]:
    return {brk.id for brk in breaks.brk} if breaks else set()


def chosen_column_breaks(worksheet) -> set[int]:
    return set() if is_fitted_to_pages(worksheet) else break_places(worksheet.col_breaks)


def text_decoration(font) -> str | None:
    return " ".join(name for name, flag in (("underline", font.u and font.u != "none"), ("line-through", font.strike)) if flag) or None


def stacked(text: str) -> str:
    return "\n".join(text)


def rotation_style(rotation: int | None) -> dict:
    if not rotation or rotation == STACKED_ROTATION:
        return {}
    return {"display": "inline-block", "transform": f"rotate({-rotation_degrees(rotation)}deg)"}


# takumi-pdf before 0.20.0 leaves out the text of a transformed block on every page after the first, and keeps that of a transformed inline box (kane50613/takumi issue 2457).
def turned_line(html: str) -> str:
    return f'<div style="flex-shrink:0">{html}</div>'


def is_slanted(rotation: int | None) -> bool:
    return bool(rotation_style(rotation)) and rotation_degrees(rotation) % 90 != 0


def fill_color(cell, palette: tuple) -> str | None:
    fill = cell.fill
    if getattr(fill, "patternType", None) != "solid":
        return None
    return css_color(fill.fgColor, palette)


def border_value(side, palette: tuple) -> str | None:
    if side is None or not side.style:
        return None
    width, style = BORDER_STYLES.get(side.style, ("1px", "solid"))
    return f"{width} {style} {css_color(side.color, palette) or '#000000'}"


def neighbor_border(worksheet, row: int, column: int, side: str):
    if side == "left" and column > 1:
        border = worksheet.cell(row=row, column=column - 1).border.right
    elif side == "top" and row > 1:
        border = worksheet.cell(row=row - 1, column=column).border.bottom
    else:
        return None
    return border if border is not None and border.style else None


def pixels_between(frame: SheetFrame, first: int, second: int) -> float:
    if first > second:
        return -pixels_between(frame, second, first)
    return sum(frame.widths[column] for column in frame.columns if first <= column < second)


def holds_cells_or_text(frame: SheetFrame, columns: list[int], rows: list[int]) -> bool:
    body = [column for column in columns if column not in frame.title_columns] or columns
    return any(column in frame.filled_columns for column in body) or any(run.row in rows and run.is_seen_in(body) for run in frame.runs.values())


def row_height(worksheet, row: int, held: Iterable, covered: set[tuple[int, int]], width_of: Callable[[int], float]) -> float:
    dimension = worksheet.row_dimensions.get(row) if hasattr(worksheet.row_dimensions, "get") else None
    if dimension is not None and dimension.height:
        return points_to_pixels(dimension.height)
    shown = [cell for cell in held if cell.value is not None and width_of(cell.column)]
    points = [cell_points(worksheet, cell, width_of(cell.column), (row, cell.column) in covered) for cell in shown]
    return points_to_pixels(max(points, default=raised_row_points(worksheet, DEFAULT_FONT.sz)))


def cell_points(worksheet, held, width: float, is_merged: bool) -> float:
    cell = worksheet.cell(row=held.row, column=held.column)
    wraps = cell.alignment.wrap_text and is_text(held) and not is_merged
    return drawn_points(worksheet, cell, displayed(held.value, cell.number_format).text if wraps else None, width)


def reached_bounds(bounds: tuple[int, int, int, int], runs: dict[tuple[int, int], TextRun]) -> tuple[int, int, int, int]:
    first_column, first_row, last_column, last_row = bounds
    return min([first_column, *(run.first_column for run in runs.values())]), first_row, max([last_column, *(run.last_column for run in runs.values())]), last_row


def print_bounds(worksheet, sheet_values) -> tuple[int, int, int, int] | None:
    area = worksheet.print_area
    if area:
        return PrintArea.from_string(area).sorted()[0].bounds
    return used_bounds(worksheet, sheet_values, [*sheet_charts(worksheet), *getattr(worksheet, "_images", [])])


def used_bounds(worksheet, sheet_values, drawings: list) -> tuple[int, int, int, int] | None:
    used = [(cell.row, cell.column) for row in sheet_values.iter_rows() for cell in row if cell.value not in (None, "")]
    used += [(merged.max_row, merged.max_col) for merged in worksheet.merged_cells.ranges]
    used += [corner for top, left, bottom, right in drawing_spans(worksheet, drawings) for corner in ((top, left), (bottom, right))]
    if not used:
        return None
    return min(column for _, column in used), min(row for row, _ in used), max(column for _, column in used), max(row for row, _ in used)


def sheet_charts(worksheet) -> list:
    return list(getattr(worksheet, "_charts", []))


def drawing_spans(worksheet, drawings: list) -> list[tuple[int, int, int, int]]:
    spans = [drawing_span(worksheet, drawing) for drawing in drawings]
    return [span for span in spans if span is not None]


def drawing_span(worksheet, drawing) -> tuple[int, int, int, int] | None:
    start = getattr(drawing.anchor, "_from", None)
    end = getattr(drawing.anchor, "to", None)
    extent = getattr(drawing.anchor, "ext", None)
    if start is not None and end is not None:
        return start.row + 1, start.col + 1, max(start.row + 1, last_cell_reached(end.row, end.rowOff)), max(start.col + 1, last_cell_reached(end.col, end.colOff))
    if start is not None and extent is not None:
        columns = cells_spanned(start.col + 1, emu_to_pixels(extent.width + (start.colOff or 0)), sheet_column_pixels(worksheet))
        rows = cells_spanned(start.row + 1, emu_to_pixels(extent.height + (start.rowOff or 0)), lambda row: sheet_row_pixels(worksheet, row))
        return start.row + 1, start.col + 1, start.row + rows, start.col + columns
    return None


def last_cell_reached(marker_index: int, offset_emu: int | None) -> int:
    return marker_index + 1 if emu_to_pixels(offset_emu or 0) >= VISIBLE_PIXELS else marker_index


def cells_spanned(first: int, length: float, pixels_of) -> int:
    count, covered = 0, 0.0
    while covered < length - VISIBLE_PIXELS:
        covered += max(pixels_of(first + count), 1)
        count += 1
    return max(count, 1)


def sheet_column_pixels(worksheet):
    settings = column_dimension_map(worksheet)
    default = default_column_width(worksheet)
    return lambda column: 0 if settings.get(column, {}).get("hidden") else column_pixels(settings.get(column, {}).get("width") or default)


def sheet_row_pixels(worksheet, row: int) -> float:
    if row_hidden(worksheet, row):
        return 0
    dimension = worksheet.row_dimensions.get(row) if hasattr(worksheet.row_dimensions, "get") else None
    if dimension is not None and dimension.height:
        return points_to_pixels(dimension.height)
    return points_to_pixels(row_points(worksheet))


def column_dimension_map(worksheet) -> dict[int, dict]:
    settings = {}
    for dimension in worksheet.column_dimensions.values():
        start = dimension.min or 0
        end = dimension.max or start
        for column in range(start, end + 1):
            settings[column] = {"width": dimension.width if dimension.customWidth or dimension.width else None, "hidden": dimension.hidden}
    return settings


def row_hidden(worksheet, row: int) -> bool:
    dimension = worksheet.row_dimensions.get(row) if hasattr(worksheet.row_dimensions, "get") else None
    return bool(dimension is not None and dimension.hidden)


def merge_maps(worksheet) -> tuple[dict, set]:
    merges, covered = {}, set()
    for merged in worksheet.merged_cells.ranges:
        merges[(merged.min_row, merged.min_col)] = (merged.max_row, merged.max_col)
        covered.update((row, column) for row in range(merged.min_row, merged.max_row + 1) for column in range(merged.min_col, merged.max_col + 1))
    return merges, covered


def print_title_rows(worksheet, rows: list[int]) -> list[int]:
    titles = worksheet.print_title_rows
    if not titles:
        return []
    start, _, end = titles.replace("$", "").partition(":")
    return [row for row in rows if int(start) <= row <= int(end or start)]


def print_title_columns(worksheet, columns: list[int]) -> list[int]:
    titles = worksheet.print_title_cols
    if not titles:
        return []
    start, _, end = titles.replace("$", "").partition(":")
    return [column for column in columns if column_index_from_string(start) <= column <= column_index_from_string(end or start)]


def sheet_print_issues(workbook) -> list[Issue]:
    previewer = SheetPreviewer(workbook, workbook, "", theme_palette(workbook.loaded_theme), FontRegistry(), Preview(title=""))
    layouts = [(worksheet, previewer.print_layout(worksheet, worksheet)) for worksheet in workbook.worksheets if worksheet.sheet_state == "visible"]
    return [issue for worksheet, layout in layouts if layout is not None for issue in print_layout_issues(worksheet, layout)]


def print_layout_issues(worksheet, layout: PrintLayout) -> list[Issue]:
    return [*print_width_issues(worksheet, layout), *print_size_issues(worksheet, layout)]


def print_width_issues(worksheet, layout: PrintLayout) -> list[Issue]:
    pages_wide = len(layout.column_chunks)
    if pages_wide <= chosen_width_pages(worksheet):
        return []
    first_page = layout.column_chunks[0]
    rest = [column for chunk in layout.column_chunks[1:] for column in chunk]
    message = (
        f"{worksheet.title} prints {pages_wide} pages wide: columns {get_column_letter(first_page[0])}-{get_column_letter(first_page[-1])} fill the first page "
        f"and {get_column_letter(rest[0])}-{get_column_letter(rest[-1])} print on {'a page' if pages_wide == 2 else 'pages'} of their own, so each printed row is cut apart"
    )
    plan = readable_print_plan(worksheet, layout, body_points(layout.frame))
    return [print_layout_issue(SHEET_PRINTS_WIDE, message, worksheet, plan)]


def print_size_issues(worksheet, layout: PrintLayout) -> list[Issue]:
    points = body_points(layout.frame)
    if layout.scale >= readable_scale(points):
        return []
    plan = readable_print_plan(worksheet, layout, points)
    message = (
        f"{worksheet.title} prints at {percent(layout.scale)} of full size, so its {format_points(points)} pt body text prints at {format_points(points * layout.scale)} pt, "
        f"under the {READABLE_PRINT_POINTS} pt that stays readable on paper: {shrink_cause(worksheet, layout, plan)}"
    )
    return [print_layout_issue(SHEET_PRINTS_SMALL, message, worksheet, plan)]


def print_layout_issue(kind, message: str, worksheet, plan: PrintPlan) -> Issue:
    return kind.issue(message, worksheet.title, plan_suggestion(worksheet, plan), plan_operations(worksheet, plan))


def readable_scale(points: float) -> float:
    return min(1.0, READABLE_PRINT_POINTS / points)


def body_points(frame: SheetFrame) -> float:
    rows, columns = set(frame.rows), set(frame.columns)
    sizes = Counter(
        cell.font.sz or DEFAULT_FONT.sz
        for row in frame.values.iter_rows() for cell in row
        if cell.value not in (None, "") and cell.row in rows and cell.column in columns
    )
    return float(sizes.most_common(1)[0][0] if sizes else DEFAULT_FONT.sz)


def readable_print_plan(worksheet, layout: PrintLayout, points: float) -> PrintPlan:
    moves, extent = beside_chart_moves(worksheet, layout.frame)
    minimum = readable_scale(points)
    current = print_scale(worksheet, extent, layout.geometry)
    if current >= minimum and pages_across(extent.column_widths, current, layout.geometry.content_width) <= chosen_width_pages(worksheet):
        return PrintPlan(moves, None, current, points)
    fit, scale = readable_fit(worksheet, extent, layout.geometry, minimum)
    return PrintPlan(moves, fit, scale, points)


def beside_chart_moves(worksheet, frame: SheetFrame) -> tuple[list[ChartMove], PrintExtent]:
    charts = sheet_charts(worksheet)
    images = list(getattr(worksheet, "_images", []))
    content = used_bounds(worksheet, frame.values, images)
    beside = [] if worksheet.print_area else [index for index, chart in enumerate(charts) if is_beside(drawing_span(worksheet, chart), content)]
    if not beside:
        return [], frame_extent(frame)
    kept = reached_bounds(used_bounds(worksheet, frame.values, [*images, *(chart for index, chart in enumerate(charts) if index not in beside)]), frame.runs)
    sizes = [chart_pixels(charts[index], frame) for index in beside]
    row_pixels = points_to_pixels(row_points(worksheet))
    return stacked_moves(beside, sizes, kept, row_pixels), moved_extent(worksheet, frame, kept, sizes, row_pixels)


def is_beside(span: tuple[int, int, int, int] | None, content: tuple[int, int, int, int] | None) -> bool:
    if span is None or content is None:
        return False
    top, _, _, right = span
    _, _, last_column, last_row = content
    return right > last_column and top <= last_row


def chart_pixels(chart, frame: SheetFrame) -> tuple[float, float]:
    box = drawing_box(chart.anchor, frame, frame.columns, frame.rows, 1.0) if hasattr(chart.anchor, "_from") else None
    if box is not None:
        return box.width, box.height
    return millimetres_to_pixels(chart.width * 10), millimetres_to_pixels(chart.height * 10)


def stacked_moves(indexes: list[int], sizes: list[tuple[float, float]], kept: tuple[int, int, int, int], row_pixels: float) -> list[ChartMove]:
    first_column, _, _, last_row = kept
    moves, row = [], last_row + DEFAULT_ANCHOR_GAP
    for index, (_, height) in zip(indexes, sizes):
        moves.append(ChartMove(index, f"{get_column_letter(first_column)}{row}"))
        row += int(height // row_pixels) + DEFAULT_ANCHOR_GAP
    return moves


def moved_extent(worksheet, frame: SheetFrame, kept: tuple[int, int, int, int], sizes: list[tuple[float, float]], row_pixels: float) -> PrintExtent:
    first_column, _, last_column, last_row = kept
    widths = [frame.widths[column] for column in frame.columns if first_column <= column <= last_column]
    widest = max(width for width, _ in sizes)
    default_width = max(column_pixels(default_column_width(worksheet)), 1)
    column = last_column + 1
    while sum(widths) < widest:
        widths.append(frame.widths.get(column, default_width))
        column += 1
    kept_height = sum(frame.heights[row] for row in frame.rows if row <= last_row)
    moved_height = sum(height + (DEFAULT_ANCHOR_GAP - 1) * row_pixels for _, height in sizes)
    return PrintExtent(widths, kept_height + moved_height)


def frame_extent(frame: SheetFrame) -> PrintExtent:
    return PrintExtent([frame.widths[column] for column in frame.columns], sum(frame.heights.values()))


def readable_fit(worksheet, extent: PrintExtent, geometry: PageGeometry, minimum: float) -> tuple[PageFit, float]:
    current = page_orientation(worksheet)
    orientations = list(dict.fromkeys([current, "landscape"]))
    widest_pages = pages_across(extent.column_widths, 1.0, geometry.content_width)
    for pages in range(1, widest_pages + 1):
        for orientation in orientations:
            fit = PageFit(orientation, pages)
            scale = fitted_scale(extent, oriented(geometry, orientation, current), pages, 0)
            if scale >= minimum:
                return fit, scale
    return fit, scale


def oriented(geometry: PageGeometry, orientation: str, current: str) -> PageGeometry:
    return geometry if orientation == current else replace(geometry, width=geometry.height, height=geometry.width)


def shrink_cause(worksheet, layout: PrintLayout, plan: PrintPlan) -> str:
    columns = f"columns {get_column_letter(layout.frame.columns[0])}-{get_column_letter(layout.frame.columns[-1])}"
    if plan.moves:
        charts = sheet_charts(worksheet)
        named = ", ".join(f"chart {move.chart} at {anchor_cell(charts[move.chart])}" for move in plan.moves)
        return f"{named}, beside the data, widens the printed page to {columns}"
    if is_fitted_to_pages(worksheet):
        return f"its page setup fits {columns} onto {fitted_pages_text(worksheet)}"
    return f"its page setup prints at a scale of {worksheet.page_setup.scale}%"


def fitted_pages_text(worksheet) -> str:
    width, height = fitted_page_count(worksheet.page_setup.fitToWidth), fitted_page_count(worksheet.page_setup.fitToHeight)
    parts = [f"{pages_text(width)} wide" if width else "", f"{pages_text(height)} tall" if height else ""]
    return " and ".join(part for part in parts if part)


def plan_suggestion(worksheet, plan: PrintPlan) -> str:
    steps = [f'move chart {move.chart} under the data with edit_chart "anchor": "{move.anchor}"' for move in plan.moves]
    if plan.fit is not None:
        turned = " in landscape" if plan.fit.orientation != page_orientation(worksheet) else ""
        steps.append(f"fit the columns onto {pages_text(plan.fit.width_pages)} wide{turned}")
    return f"apply the operations in fix: they {' and '.join(steps)}, so the sheet prints at {percent(plan.scale)} and its body text at {format_points(plan.body_points * plan.scale)} pt"


def plan_operations(worksheet, plan: PrintPlan) -> list[dict]:
    moves = [{"op": "edit_chart", "sheet": worksheet.title, "chart": move.chart, "anchor": move.anchor} for move in plan.moves]
    return moves + ([page_fit_operation(worksheet, plan.fit)] if plan.fit is not None else [])


def page_fit_operation(worksheet, fit: PageFit) -> dict:
    operation = {"op": "set_page_setup", "sheet": worksheet.title}
    if fit.orientation != page_orientation(worksheet):
        operation["orientation"] = fit.orientation
    operation["fitToWidth"] = fit.width_pages
    if is_fitted_to_pages(worksheet) and fitted_page_count(worksheet.page_setup.fitToHeight):
        operation["fitToHeight"] = 0
    return operation


def pages_text(count: int) -> str:
    return "1 page" if count == 1 else f"{count} pages"


def percent(scale: float) -> str:
    return f"{scale:.0%}"


def format_points(points: float) -> str:
    return f"{points:.1f}".removesuffix(".0")


def chosen_width_pages(worksheet) -> int:
    if not is_fitted_to_pages(worksheet) and worksheet.print_title_cols:
        return 1 + len(chosen_column_breaks(worksheet))
    if not is_fitted_to_pages(worksheet) or worksheet.page_setup.fitToWidth is None:
        return 1
    return max(1, int(worksheet.page_setup.fitToWidth))


def print_scale(worksheet, extent: PrintExtent, geometry: PageGeometry) -> float:
    if not is_fitted_to_pages(worksheet):
        return (worksheet.page_setup.scale or 100) / 100
    return fitted_scale(extent, geometry, fitted_page_count(worksheet.page_setup.fitToWidth), fitted_page_count(worksheet.page_setup.fitToHeight))


def fitted_page_count(pages) -> int:
    return EXCEL_DEFAULT_FIT_PAGES if pages is None else int(pages)


def fitted_scale(extent: PrintExtent, geometry: PageGeometry, width_pages: int, height_pages: int) -> float:
    scales = [1.0]
    if width_pages:
        scales.append(width_fit_scale(extent.column_widths, geometry.content_width, width_pages))
    if height_pages and extent.height:
        scales.append(geometry.content_height * height_pages / extent.height)
    return min(scales)


def width_fit_scale(widths: list[float], content_width: float, pages: int) -> float:
    total = sum(widths)
    if not total or pages_across(widths, 1.0, content_width) <= pages:
        return 1.0
    fitting, failing = 0.0, min(1.0, content_width * pages / total)
    if pages_across(widths, failing, content_width) <= pages:
        return failing
    for _ in range(FIT_SEARCH_STEPS):
        middle = (fitting + failing) / 2
        fitting, failing = (middle, failing) if pages_across(widths, middle, content_width) <= pages else (fitting, middle)
    return fitting


def pages_across(widths: list[float], scale: float, content_width: float) -> int:
    return len(chunks(list(range(len(widths))), [width * scale for width in widths], content_width, set()))


def chunks(items: list[int], sizes: list[float], limit: float, breaks_after: set) -> list[list[int]]:
    groups, current, used = [], [], 0.0
    for item, size in zip(items, sizes):
        if current and used + size > limit + 0.5:
            groups.append(current)
            current, used = [], 0.0
        current.append(item)
        used += size
        if item in breaks_after:
            groups.append(current)
            current, used = [], 0.0
    if current:
        groups.append(current)
    return groups or [[]]


def header_text(text: str) -> str:
    cleaned = HEADER_FORMATTING.sub("", text.replace("{", "{{").replace("}", "}}"))
    for code, replacement in HEADER_CODES:
        cleaned = cleaned.replace(code, replacement)
    return cleaned


def script_spans(request: FontRequest, text: str) -> str:
    if not draws_scripts_apart(request, text):
        return escaped(text)
    return "".join(f'<span{style_attribute({"font-family": script_font_family(request, piece)})}>{escaped(piece)}</span>' for piece in script_runs(text))
