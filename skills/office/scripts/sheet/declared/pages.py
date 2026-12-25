from __future__ import annotations

from openpyxl.styles.fonts import DEFAULT_FONT
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.pagebreak import Break

from core.page_sizes import DEFAULT_PAPER
from core.units import PIXELS_PER_CENTIMETRE, inches_to_pixels
from fonts.preview import FontRegistry
from render.office_preview import Preview
from sheet.column_fit import column_width, fit_table_rows, title_width
from sheet.compile_workbook import Compiler
from sheet.declared.source_tables import FIRST_ROW, HEADER_ROW
from sheet.operations.objects import MARGINS, apply_page_setup
from sheet.preview.colors import theme_palette
from sheet.preview.pages import SheetPreviewer, body_points, column_pixels, fitted_scale, frame_extent, oriented, page_orientation, readable_fit, readable_scale
from sheet.sheet_definitions import READABLE_PRINT_POINTS


COMFORTABLE_PRINT_POINTS = 9
WIDEST_PAGE_MARGINS = "narrow"
PAGE_ATTEMPTS = (("normal", COMFORTABLE_PRINT_POINTS), (WIDEST_PAGE_MARGINS, COMFORTABLE_PRINT_POINTS), (WIDEST_PAGE_MARGINS, READABLE_PRINT_POINTS))
NARROWEST_TEXT_COLUMN = 18
NARROWING_STEP = 2
PAGE_FILL = 0.97
SURELY_WITHIN_WIDTH = 0.9


def set_up_pages(workbook, compiler: Compiler) -> None:
    previewer = SheetPreviewer(workbook, workbook, "", theme_palette(workbook.loaded_theme), FontRegistry(), Preview(title=""))
    number_columns(workbook)
    for table in compiler.tables:
        sheet = workbook[table.sheet]
        apply_page_setup(sheet, {"paperSize": DEFAULT_PAPER.name, "printTitleRows": f"1:{HEADER_ROW}"})
        narrow_text_columns(sheet, previewer, [index for index, column in enumerate(table.columns, start=1) if column.role == "dimension"], table.last_row)
        fit_sheet(sheet, previewer)
    if compiler.assumptions.entries:
        sheet = workbook[compiler.assumptions.sheet]
        apply_page_setup(sheet, {"paperSize": DEFAULT_PAPER.name, "printTitleRows": f"1:{HEADER_ROW}"})
        fit_sheet(sheet, previewer)
    for name in dict.fromkeys(placed.sheet for placed in compiler.views):
        set_up_view_sheet(workbook[name], previewer, compiler)


def widest_page_centimetres() -> float:
    margins = MARGINS[WIDEST_PAGE_MARGINS]
    printed = DEFAULT_PAPER.exact_pixels["height"] - inches_to_pixels(margins["left"] + margins["right"])
    return printed / PIXELS_PER_CENTIMETRE * PAGE_FILL * DEFAULT_FONT.size / COMFORTABLE_PRINT_POINTS


def number_columns(workbook) -> None:
    for sheet in workbook.worksheets:
        for dimension in sheet.column_dimensions.values():
            dimension.reindex()


def set_up_view_sheet(sheet, previewer: SheetPreviewer, compiler: Compiler) -> None:
    blocks = printed_blocks(sheet.title, compiler)
    views = [placed for placed in compiler.views if placed.sheet == sheet.title]
    apply_page_setup(sheet, {"paperSize": DEFAULT_PAPER.name, "printArea": f"A1:{get_column_letter(printed_columns(sheet, compiler))}{max(last for _, last in blocks)}"})
    layout = fit_sheet(sheet, previewer)
    if len(layout.column_chunks) > 1 and any(chart.sheet == sheet.title for chart in compiler.charts):
        apply_page_setup(sheet, {"orientation": "landscape"})
        layout = previewer.print_layout(sheet, sheet)
    page_height = layout.geometry.content_height * PAGE_FILL / layout.scale
    if len(views) == 1 and block_height(layout.frame, blocks[0]) > page_height:
        apply_page_setup(sheet, {"printTitleRows": f"1:{views[0].header_row}"})
        page_height -= block_height(layout.frame, (1, views[0].header_row))
    page_starts = rows_starting_pages(layout.frame, blocks, page_height)
    if page_starts and fits_one_page(layout):
        apply_page_setup(sheet, {"fitToHeight": 1})
        return
    if page_starts and sum(layout.frame.widths.values()) < layout.geometry.content_width * SURELY_WITHIN_WIDTH:
        apply_page_setup(sheet, {"scale": 100})
    for row in page_starts:
        sheet.row_breaks.append(Break(id=row - 1))


def fits_one_page(layout) -> bool:
    wanted = min(1.0, COMFORTABLE_PRINT_POINTS / body_points(layout.frame))
    return fitted_scale(frame_extent(layout.frame), layout.geometry, 1, 1) >= wanted


def fit_sheet(sheet, previewer: SheetPreviewer):
    for margins, points in PAGE_ATTEMPTS:
        apply_page_setup(sheet, {"margins": margins})
        layout = previewer.print_layout(sheet, sheet)
        fit, _ = readable_fit(sheet, frame_extent(layout.frame), layout.geometry, min(1.0, points / body_points(layout.frame)))
        if fit.width_pages == 1:
            break
    if fit.width_pages > 1:
        sheet.print_title_cols = "A:A"
    apply_page_setup(sheet, {"orientation": fit.orientation, "fitToWidth": fit.width_pages, "fitToHeight": 0})
    return previewer.print_layout(sheet, sheet)


def narrow_text_columns(sheet, previewer: SheetPreviewer, text_columns: list[int], last_row: int) -> None:
    apply_page_setup(sheet, {"margins": WIDEST_PAGE_MARGINS})
    layout = previewer.print_layout(sheet, sheet)
    landscape = oriented(layout.geometry, "landscape", page_orientation(sheet))
    widest_page = landscape.content_width / readable_scale(body_points(layout.frame))
    widths = {column: column_width(sheet, column) for column in layout.frame.columns}
    narrowable = [column for column in text_columns if widths[column] > NARROWEST_TEXT_COLUMN]
    while narrowable and sum(column_pixels(width) for width in widths.values()) > widest_page:
        widest = max(narrowable, key=widths.get)
        widths[widest] = max(widths[widest] - NARROWING_STEP, NARROWEST_TEXT_COLUMN)
        narrowable = [column for column in narrowable if widths[column] > NARROWEST_TEXT_COLUMN]
    for column in text_columns:
        sheet.column_dimensions[get_column_letter(column)].width = widths[column]
    fit_table_rows(sheet, HEADER_ROW, max(last_row, FIRST_ROW))


def printed_columns(sheet, compiler: Compiler) -> int:
    views = [placed for placed in compiler.views if placed.sheet == sheet.title]
    titles = [sheet.cell(row, 1) for row in {1, *(placed.title_row for placed in views)}]
    return max(*(placed.width for placed in views), *(columns_under(sheet, title_width(title)) for title in titles), *(chart.last_column for chart in compiler.charts if chart.sheet == sheet.title))


def columns_under(sheet, width: float) -> int:
    column, covered = 1, column_width(sheet, 1)
    while covered < width:
        column += 1
        covered += column_width(sheet, column)
    return column


def printed_blocks(sheet_name: str, compiler: Compiler) -> list[tuple[int, int]]:
    views = [(placed.title_row, placed.last_row) for placed in compiler.views if placed.sheet == sheet_name]
    rows_of_charts: dict[int, int] = {}
    for chart in compiler.charts:
        if chart.sheet == sheet_name:
            rows_of_charts[chart.anchor_row] = max(chart.last_row, rows_of_charts.get(chart.anchor_row, 0))
    first, *rest = sorted([*views, *rows_of_charts.items()])
    return [(1, first[1]), *rest]


def block_height(frame, block: tuple[int, int]) -> float:
    return sum(frame.heights.get(row, 0) for row in range(block[0], block[1] + 1))


def rows_starting_pages(frame, blocks: list[tuple[int, int]], page_height: float) -> list[int]:
    starts, used, previous_end = [], 0.0, 0
    for block in blocks:
        gap = block_height(frame, (previous_end + 1, block[0] - 1))
        height = block_height(frame, block)
        previous_end = block[1]
        if used and used + gap + height > page_height:
            starts.append(block[0])
            used, gap = 0.0, 0.0
        used = (used + gap + height) % page_height if used + gap + height > page_height else used + gap + height
    return starts
