from __future__ import annotations

from collections.abc import Iterable
from math import ceil
from typing import NamedTuple

from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.pagebreak import Break

from core.page_sizes import DEFAULT_PAPER
from core.units import PIXELS_PER_CENTIMETRE
from look.derive import Look
from sheet.cell_room import MAXIMUM_DIGIT_PIXELS, column_pixels, column_width
from sheet.column_fit import is_formula, title_width, unwrapped_widths, width_clear_of_the_next
from sheet.compile_workbook import Compiler
from sheet.declared.layout import ViewSheet
from sheet.declared.page_plan import SURE_FIT, WIDEST_SHEET, ColumnPages, PagePlan, column_pages, page_plan
from sheet.declared.placed import Placed
from sheet.declared.plots import NARROWEST_CHART_CENTIMETRES, PlacedChart
from sheet.declared.places import HEADER_ROW
from sheet.declared.styles import ROW_POINTS, TITLE
from sheet.declared.written_sheets import fit_source_rows, fit_view_rows, merge_across
from sheet.operations.objects import apply_page_setup
from sheet.preview.pages import sheet_row_pixels


ROOMY_COLUMN_CENTIMETRES = 4.5
NARROWEST_TABLE_CENTIMETRES = 11
WIDEST_TITLE_CENTIMETRES = 17
TITLE_LINE_SHARE = 1.35
PAGE_COUNT_RANKS, MARGIN_RANKS = 4, 5
KEY_COLUMNS = 1
MOST_ROWS_WITHOUT_FREEZING = 28
MOST_COLUMNS_WITHOUT_FREEZING = 12
LOWEST_FROZEN_ROW = 6
NARROWEST_TEXT_COLUMN = 18
NARROWING_STEP = 2
FOOTER_POINTS = 8
# ECMA-376 Part 1, 18.3.1.46 headerFooter: Excel refuses a footer of more than 255 characters, codes included
LONGEST_FOOTER_TITLE = 160
PAGE_NUMBERS = "&P / &N"
SHEET_NAME = "&A"


def set_widths(sheet, widths: dict[int, float]) -> None:
    for column, width in widths.items():
        sheet.column_dimensions[get_column_letter(column)].width = width


def widths_of(sheet, first_column: int, last_column: int) -> dict[int, float]:
    return {column: column_width(sheet, column) for column in range(first_column, last_column + 1)}


def pixels_across(widths: dict[int, float]) -> float:
    return sum(map(column_pixels, widths.values()))


def stretched(widths: dict[int, float], wanted_pixels: float) -> dict[int, float]:
    share = wanted_pixels / pixels_across(widths)
    return {column: int(column_pixels(width) * share) / MAXIMUM_DIGIT_PIXELS for column, width in widths.items()}


def fit_view_pages(sheet, view_sheet: ViewSheet, charts: list[PlacedChart]) -> None:
    natural, tight = (fitted_plan(sheet, view_sheet, charts, is_tight) for is_tight in (False, True))
    is_natural = natural.plan.rank[:PAGE_COUNT_RANKS] <= tight.plan.rank[:PAGE_COUNT_RANKS]
    plan, heights = fitted_plan(sheet, view_sheet, charts, is_tight=False) if is_natural else tight
    if not view_sheet.has_margin_column:
        columns = columns_on_pages(sheet, view_sheet.last_column, view_sheet.title_count)
        give_long_text_the_rest(sheet, view_sheet.last_column, [row for placed in view_sheet.placed for row in placed.body_rows], columns.sheet_width(plan), view_sheet.texts, {column for placed in view_sheet.placed for column in placed.grid_columns})
        spread_columns(sheet, view_sheet.last_column, columns.sheet_width(plan), [placed.header_row for placed in view_sheet.placed if placed.has_header], narrowest_pixels(sheet, view_sheet, charts))
    fit_view_rows(sheet, view_sheet)
    lower_rows(sheet, charts, heights)
    wrap_long_title(sheet, view_sheet.last_column)
    set_page(sheet, plan, view_sheet.last_column, last_printed_row(view_sheet, charts), columns_on_pages(sheet, view_sheet.last_column, view_sheet.title_count))
    if view_sheet.longest_view is not None:
        repeat_header(sheet, view_sheet.longest_view, plan)


def repeat_header(sheet, placed: Placed, plan: PagePlan) -> None:
    if any(first <= placed.header_row <= last for first, last in plan.pages.broken):
        sheet.print_title_rows = f"{first_header_row(placed)}:{placed.header_row}"
    is_long = len(placed.body_rows) > MOST_ROWS_WITHOUT_FREEZING and placed.header_row <= LOWEST_FROZEN_ROW
    is_wide = placed.column_count > MOST_COLUMNS_WITHOUT_FREEZING
    if is_long or is_wide:
        sheet.freeze_panes = f"{'B' if is_wide else 'A'}{placed.header_row + 1 if is_long else 1}"


def first_header_row(placed: Placed) -> int:
    return min([*placed.rows_above_header, placed.header_row])


def last_printed_row(view_sheet: ViewSheet, charts: list[PlacedChart]) -> int:
    return max(part.last_row for part in [*view_sheet.placed, *charts])


class Heights(NamedTuple):
    charts: float = 1
    lines: float = 1


class FittedPlan(NamedTuple):
    plan: PagePlan
    heights: Heights


FULL_HEIGHTS = Heights()
LOWER_LINES = Heights(lines=0.9)
LOWER_CHARTS = (Heights(charts=0.9), Heights(charts=0.8), Heights(charts=0.7), Heights(charts=0.8, lines=0.9), Heights(charts=0.7, lines=0.9))


def lower_rows(sheet, charts: list[PlacedChart], heights: Heights) -> None:
    if heights == FULL_HEIGHTS:
        return
    sheet.sheet_format.defaultRowHeight = ROW_POINTS * heights.lines
    for row in chart_rows(charts):
        sheet.row_dimensions[row].height = ROW_POINTS * heights.charts


def lowered(sheet, pixels: dict[int, float], drawn: set[int], heights: Heights) -> dict[int, float]:
    return {row: height * (heights.charts if row in drawn else 1 if sheet.row_dimensions[row].height else heights.lines) for row, height in pixels.items()}


def chart_rows(charts: list[PlacedChart]) -> set[int]:
    return {row for chart in charts for row in range(chart.spot.row, chart.last_row + 1)}


def fitted_plan(sheet, view_sheet: ViewSheet, charts: list[PlacedChart], is_tight: bool) -> FittedPlan:
    set_widths(sheet, view_sheet.widths(is_tight))
    fit_view_rows(sheet, view_sheet)
    longest, last_row = view_sheet.longest_view, last_printed_row(view_sheet, charts)
    pixels = {row: sheet_row_pixels(sheet, row) for row in range(1, last_row + 1)}
    repeated = sum(pixels[row] for row in range(first_header_row(longest), longest.header_row + 1)) if longest is not None else 0.0
    columns = columns_on_pages(sheet, view_sheet.last_column, view_sheet.title_count)
    width = max(columns.width, narrowest_pixels(sheet, view_sheet, charts))
    blocks, drawn = view_blocks(view_sheet.placed, charts), chart_rows(charts)
    plans = [FittedPlan(page_plan(width, blocks, lowered(sheet, pixels, drawn, heights), repeated, pages_wide=columns.count), heights) for heights in (FULL_HEIGHTS, *(LOWER_CHARTS if drawn else (LOWER_LINES,)))]
    return min(plans, key=lambda fitted: fitted.plan.rank[:MARGIN_RANKS])


def columns_on_pages(sheet, last_column: int, title_count: int) -> ColumnPages:
    return column_pages([column_pixels(width) for width in widths_of(sheet, 1, last_column).values()], title_count)


def spread_columns(sheet, last_column: int, page_pixels: float, header_rows: list[int], narrowest: float = 0.0) -> None:
    widths = widths_of(sheet, 1, last_column)
    roomy = last_column * ROOMY_COLUMN_CENTIMETRES * PIXELS_PER_CENTIMETRE
    spread = stretched(widths, min(page_pixels, max(pixels_across(widths), roomy, narrowest)))
    set_widths(sheet, with_parted_headers(sheet, header_rows, widths, spread, page_pixels))


def with_parted_headers(sheet, header_rows: list[int], natural: dict[int, float], spread: dict[int, float], page_pixels: float) -> dict[int, float]:
    _, *others = spread
    parted = dict(spread)
    for header in (sheet.cell(row, column) for row in header_rows for column in others):
        if isinstance(header.value, str) and not is_formula(header.value) and header.alignment.horizontal == "right":
            parted[header.column] = width_clear_of_the_next(header, parted[header.column])
    slack = {column: max(width - natural[column], 0) for column, width in spread.items() if parted[column] == width}
    excess = max(pixels_across(parted) - page_pixels, 0) / MAXIMUM_DIGIT_PIXELS
    share = min(excess / sum(slack.values()), 1) if any(slack.values()) else 0
    return parted | {column: spread[column] - spare * share for column, spare in slack.items()}


def narrowest_pixels(sheet, view_sheet: ViewSheet, charts: list[PlacedChart]) -> float:
    title = column_pixels(title_width(sheet.cell(1, 1))) if view_sheet.title else 0
    return max((NARROWEST_CHART_CENTIMETRES if charts else NARROWEST_TABLE_CENTIMETRES) * PIXELS_PER_CENTIMETRE, min(title, WIDEST_TITLE_CENTIMETRES * PIXELS_PER_CENTIMETRE))


def wrap_long_title(sheet, last_column: int) -> None:
    title = sheet.cell(1, 1)
    across = sum(widths_of(sheet, 1, last_column).values())
    if title.style != TITLE or title_width(title) <= across:
        return
    title.alignment = Alignment(vertical="center", wrap_text=True)
    merge_across(sheet, 1, 1, last_column)
    sheet.row_dimensions[1].height = ceil(title_width(title) / across) * title.font.size * TITLE_LINE_SHARE


def view_blocks(views: list[Placed], charts: list[PlacedChart]) -> list[tuple[int, int]]:
    rows_of_charts: dict[int, int] = {}
    for chart in charts:
        if any(placed.spot.rows_for_charts and placed.first_row <= chart.spot.row <= placed.last_row for placed in views):
            continue
        rows_of_charts[chart.spot.row] = max(chart.last_row, rows_of_charts.get(chart.spot.row, 0))
    closing = [(placed.closing_rows[0], placed.closing_rows[-1]) for placed in views if placed.closing_rows]
    first, *rest = sorted([*spans_of_views(views), *rows_of_charts.items(), *closing])
    return [(1, first[1]), *rest]


def spans_of_views(views: list[Placed]) -> list[tuple[int, int]]:
    spans, first_row = [], None
    for placed in sorted(views, key=lambda placed: placed.first_row):
        first_row = first_row or placed.first_row
        if placed.has_header:
            spans.append((first_row, placed.last_row_before_closing))
            first_row = None
    return spans if first_row is None else [*spans, (first_row, views[-1].last_row_before_closing)]


def set_page(sheet, plan: PagePlan, last_column: int, last_row: int, columns: ColumnPages | None = None) -> None:
    apply_page_setup(sheet, {"paperSize": DEFAULT_PAPER.name, "orientation": plan.shape.orientation, "printArea": f"A1:{get_column_letter(last_column)}{last_row}"})
    for side, inches in plan.shape.margins.items():
        setattr(sheet.page_margins, side, inches)
    if columns is not None and columns.count > 1:
        break_columns(sheet, columns)
    if plan.is_scaled:
        widest = plan.shape.content[0] * SURE_FIT / columns.width if columns is not None else plan.scale
        apply_page_setup(sheet, {"scale": min(plan.percent, int(widest * 100))})
        for row in plan.pages.starts:
            sheet.row_breaks.append(Break(id=row - 1))
        return
    apply_page_setup(sheet, {"fitToWidth": 1, "fitToHeight": plan.pages.count})


def set_up_pages(workbook, compiler: Compiler, look: Look) -> None:
    for table in compiler.listed_tables:
        sheet = workbook[table.sheet]
        narrow_text_columns(sheet, [index for index, column in enumerate(table.columns, start=1) if column.role == "dimension" and not column.is_computed], len(table.shown_columns), table.last_row, table.header_row)
        set_up_table_page(sheet, len(table.shown_columns), table.last_row, table.last_printed_row, table.header_row)
    for sheet in (workbook[name] for name in compiler.input_sheets):
        set_up_table_page(sheet, sheet.max_column, sheet.max_row, sheet.max_row)
    for sheet in workbook.worksheets:
        write_footer(sheet, look)
        for dimension in sheet.column_dimensions.values():
            dimension.reindex()


def set_up_table_page(sheet, last_column: int, last_row: int, printed_row: int, header_row: int = HEADER_ROW) -> None:
    heights = {row: sheet_row_pixels(sheet, row) for row in range(1, printed_row + 1)}
    columns = columns_on_pages(sheet, last_column, KEY_COLUMNS)
    repeated = range(1 if header_row == HEADER_ROW else header_row, header_row + 1)
    plan = page_plan(columns.width, [(1, printed_row)], heights, sum(heights[row] for row in repeated), pages_wide=columns.count)
    give_long_text_the_rest(sheet, last_column, range(header_row + 1, last_row + 1), columns.sheet_width(plan), {})
    spread_columns(sheet, last_column, columns.sheet_width(plan), [header_row])
    fit_source_rows(sheet, last_row, header_row)
    set_page(sheet, plan, last_column, printed_row, columns_on_pages(sheet, last_column, KEY_COLUMNS))
    sheet.print_title_rows = f"{repeated[0]}:{repeated[-1]}"


def give_long_text_the_rest(sheet, last_column: int, rows: Iterable[int], page_pixels: float, texts: dict[tuple[int, int], object], kept: Iterable[int] = ()) -> None:
    widths = widths_of(sheet, 1, last_column)
    unwrapped = unwrapped_widths(([sheet.cell(row, column) for column in range(1, last_column + 1)] for row in rows), texts)
    missing = {column: unwrapped[column] - width for column, width in widths.items() if column not in kept and unwrapped.get(column, 0) > width}
    rest = max(page_pixels - pixels_across(widths), 0) / MAXIMUM_DIGIT_PIXELS
    share = min(rest / sum(missing.values()), 1) if missing else 0
    set_widths(sheet, {column: widths[column] + wanted * share for column, wanted in missing.items()})


def break_columns(sheet, columns: ColumnPages) -> None:
    if columns.title_count:
        sheet.print_title_cols = f"A:{get_column_letter(columns.title_count)}"
    for start in columns.starts:
        sheet.col_breaks.append(Break(id=start - 1))


def narrow_text_columns(sheet, text_columns: list[int], last_column: int, last_row: int, header_row: int) -> None:
    widths = widths_of(sheet, 1, last_column)
    narrowable = [column for column in text_columns if widths[column] > NARROWEST_TEXT_COLUMN]
    while narrowable and pixels_across(widths) > WIDEST_SHEET:
        widest = max(narrowable, key=widths.get)
        widths[widest] = max(widths[widest] - NARROWING_STEP, NARROWEST_TEXT_COLUMN)
        narrowable = [column for column in narrowable if widths[column] > NARROWEST_TEXT_COLUMN]
    set_widths(sheet, widths)
    fit_source_rows(sheet, last_row, header_row)


def is_cut_title(sheet) -> bool:
    heading = sheet.cell(1, 1).value
    return isinstance(heading, str) and len(sheet.title) < len(heading) <= LONGEST_FOOTER_TITLE and heading.startswith(sheet.title)


def write_footer(sheet, look: Look) -> None:
    title = sheet.parent.properties.title
    heading = sheet.cell(1, 1).value if is_cut_title(sheet) else sheet.title
    is_said_beside = title and title != heading and len(title) <= LONGEST_FOOTER_TITLE
    named = (SHEET_NAME if heading == sheet.title else heading.replace("&", "&&")) + (f" · {title.replace('&', '&&')}" if is_said_beside else "")
    for part, text in ((sheet.oddFooter.left, named), (sheet.oddFooter.right, PAGE_NUMBERS)):
        part.text, part.size, part.color = text, FOOTER_POINTS, look.print["muted"]
