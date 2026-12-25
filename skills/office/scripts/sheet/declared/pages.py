from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.pagebreak import Break

from core.page_sizes import DEFAULT_PAPER
from core.units import MILLIMETRES_PER_INCH, PIXELS_PER_CENTIMETRE, millimetres_to_pixels
from look.derive import Look
from sheet.cell_room import MAXIMUM_DIGIT_PIXELS, column_pixels, column_width
from sheet.column_fit import is_formula, title_width, unwrapped_widths, width_clear_of_the_next
from sheet.compile_workbook import Compiler
from sheet.declared.layout import ViewSheet
from sheet.declared.placed import Placed
from sheet.declared.plots import NARROWEST_CHART_CENTIMETRES, PlacedChart
from sheet.declared.source_tables import FIRST_ROW, HEADER_ROW
from sheet.declared.styles import BODY_POINTS, TITLE
from sheet.declared.written_sheets import fit_source_rows, fit_view_rows, merge_across
from sheet.operations.objects import apply_page_setup
from sheet.preview.pages import sheet_row_pixels
from sheet.sheet_definitions import READABLE_PRINT_POINTS


COMFORTABLE_PRINT_POINTS = 9
READABLE_SCALE = READABLE_PRINT_POINTS / BODY_POINTS
COMFORTABLE_SCALE = COMFORTABLE_PRINT_POINTS / BODY_POINTS
SCALE_STEP = 0.01
SURE_FIT = 0.985
BARELY_USED = 1 / 3
ROOMY_COLUMN_CENTIMETRES = 4.5
NARROWEST_TABLE_CENTIMETRES = 11
WIDEST_TITLE_CENTIMETRES = 17
TITLE_LINE_SHARE = 1.35
PAGE_COUNT_RANKS = 4
SPACE_BETWEEN_LANES = 4
NARROWEST_TEXT_COLUMN = 18
NARROWING_STEP = 2
FOOTER_POINTS = 8
# ECMA-376 Part 1, 18.3.1.46 headerFooter: Excel refuses a footer of more than 255 characters, codes included
LONGEST_FOOTER_TITLE = 160
PAGE_NUMBERS = "&P / &N"
SHEET_NAME = "&A"


@dataclass(frozen=True)
class PageShape:
    orientation: str
    side_millimetres: float
    top_millimetres: float = 15
    bottom_millimetres: float = 17
    footer_millimetres: float = 8

    @property
    def margins(self) -> dict[str, float]:
        millimetres = {"left": self.side_millimetres, "right": self.side_millimetres, "top": self.top_millimetres, "bottom": self.bottom_millimetres, "header": self.footer_millimetres, "footer": self.footer_millimetres}
        return {side: length / MILLIMETRES_PER_INCH for side, length in millimetres.items()}

    @property
    def content(self) -> tuple[float, float]:
        short, long = DEFAULT_PAPER.millimetres
        width, height = (long, short) if self.orientation == "landscape" else (short, long)
        return millimetres_to_pixels(width - 2 * self.side_millimetres), millimetres_to_pixels(height - self.top_millimetres - self.bottom_millimetres)


@dataclass(frozen=True)
class Pages:
    starts: tuple[int, ...]
    count: int
    last_fill: float


@dataclass(frozen=True)
class PagePlan:
    shape: PageShape
    scale: float
    pages: Pages
    pages_wide: int

    @property
    def is_scaled(self) -> bool:
        return bool(self.pages.starts) or self.pages_wide > 1

    @property
    def percent(self) -> int:
        return int(self.scale * 100)

    @property
    def width(self) -> float:
        across = self.shape.content[0] * self.pages_wide
        return across * SURE_FIT * 100 / self.percent if self.is_scaled else across / self.scale

    @property
    def rank(self) -> tuple:
        return self.pages_wide, self.pages.count > 1, self.scale < COMFORTABLE_SCALE, self.pages.count, self.shape.side_millimetres < SHAPES[0].side_millimetres, -round(self.scale, 2), self.shape.content[0]


SHAPES = tuple(PageShape(orientation, side) for side in (15, 7) for orientation in ("portrait", "landscape"))
WIDEST_SHEET = max(shape.content[0] for shape in SHAPES) / (READABLE_SCALE + SCALE_STEP)


def paginated(blocks: list[tuple[int, int]], heights: dict[int, float], capacity: float, repeated: float) -> Pages:
    starts, count, used, previous_end = [], 1, 0.0, blocks[0][0] - 1
    for first, last in blocks:
        gap, height = (sum(heights[row] for row in range(*span)) for span in ((previous_end + 1, first), (first, last + 1)))
        previous_end = last
        if used and used + gap + height > capacity:
            starts.append(first)
            count, used, gap = count + 1, 0.0, 0.0
        used += gap + height
        while used > capacity:
            count, used = count + 1, used - capacity + repeated
    return Pages(tuple(starts), count, used / capacity)


def page_plan(width: float, blocks: list[tuple[int, int]], heights: dict[int, float], repeated: float = 0.0) -> PagePlan:
    pages_wide = ceil(width / WIDEST_SHEET)
    plans = [plan for shape in SHAPES if (plan := shaped_plan(shape, width, pages_wide, blocks, heights, repeated)) is not None]
    return min(plans, key=lambda plan: plan.rank)


def shaped_plan(shape: PageShape, width: float, pages_wide: int, blocks: list[tuple[int, int]], heights: dict[int, float], repeated: float) -> PagePlan | None:
    content_width, content_height = shape.content
    widest = min(1.0, content_width * pages_wide * SURE_FIT / width)
    if widest < READABLE_SCALE:
        return None

    def at(scale: float) -> PagePlan:
        return PagePlan(shape, scale, paginated(blocks, heights, content_height * SURE_FIT / scale, repeated), pages_wide)

    natural = at(widest)
    if natural.pages.count == 1 or natural.pages.count > 2 and natural.pages.last_fill > BARELY_USED:
        return natural
    smaller = (at(widest - step * SCALE_STEP) for step in range(1, int((widest - READABLE_SCALE) / SCALE_STEP) + 1))
    return next((plan for plan in smaller if plan.pages.count < natural.pages.count), natural)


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


def fit_view_pages(sheet, view_sheet: ViewSheet, views: list[Placed], charts: list[PlacedChart]) -> None:
    natural, tight = (fitted_plan(sheet, view_sheet, views, charts, is_tight) for is_tight in (False, True))
    is_natural = natural.rank[:PAGE_COUNT_RANKS] <= tight.rank[:PAGE_COUNT_RANKS]
    plan = fitted_plan(sheet, view_sheet, views, charts, is_tight=False) if is_natural else tight
    spread_over_the_page(sheet, view_sheet, plan, views, charts)
    fit_view_rows(sheet, views)
    last_row, last_column = last_cell(view_sheet, views, charts)
    wrap_long_title(sheet, last_column)
    set_page(sheet, plan, last_column, last_row)
    if len(views) == 1 and plan.pages.count > 1:
        sheet.print_title_rows = f"{first_header_row(views[0])}:{views[0].header_row}"


def first_header_row(placed: Placed) -> int:
    return placed.group_row or placed.header_row


def last_cell(view_sheet: ViewSheet, views: list[Placed], charts: list[PlacedChart]) -> tuple[int, int]:
    return max(part.last_row for part in [*views, *charts]), view_sheet.lanes[-1].last_column


def fitted_plan(sheet, view_sheet: ViewSheet, views: list[Placed], charts: list[PlacedChart], is_tight: bool) -> PagePlan:
    fit_view_columns(sheet, view_sheet, views, is_tight)
    last_row, last_column = last_cell(view_sheet, views, charts)
    heights = {row: sheet_row_pixels(sheet, row) for row in range(1, last_row + 1)}
    repeated = sum(heights[row] for row in range(first_header_row(views[0]), views[0].header_row + 1)) if len(views) == 1 else 0.0
    width = max(pixels_across(widths_of(sheet, 1, last_column)), narrowest_pixels(sheet, view_sheet, charts))
    return page_plan(width, view_blocks(view_sheet, views, charts, last_row), heights, repeated)


def fit_view_columns(sheet, view_sheet: ViewSheet, views: list[Placed], is_tight: bool) -> None:
    widths: dict[int, float] = {}
    for placed in views:
        for column, width in placed.widths_fitting(is_tight).items():
            widths[column] = max(width, widths.get(column, 0))
    for lane in view_sheet.lanes[:-1]:
        widths[lane.last_column + 1] = SPACE_BETWEEN_LANES
    set_widths(sheet, widths)
    fit_view_rows(sheet, views)


def spread_over_the_page(sheet, view_sheet: ViewSheet, plan: PagePlan, views: list[Placed], charts: list[PlacedChart]) -> None:
    header_rows = [placed.header_row for placed in views]
    if not view_sheet.is_side_by_side:
        spread_columns(sheet, view_sheet.lanes[0].last_column, plan.width, header_rows, narrowest_pixels(sheet, view_sheet, charts))
        return
    lanes = [widths_of(sheet, lane.first_column, lane.last_column) for lane in view_sheet.lanes]
    for widths, pixels in zip(lanes, shares_of(plan.width - column_pixels(SPACE_BETWEEN_LANES), list(map(pixels_across, lanes)))):
        set_widths(sheet, with_parted_headers(sheet, header_rows, widths, stretched(widths, pixels), pixels))


def shares_of(available: float, natural: list[float]) -> list[float]:
    equal = available / len(natural)
    return [equal] * len(natural) if max(natural) <= equal else [available * pixels / sum(natural) for pixels in natural]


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
    centimetres = NARROWEST_CHART_CENTIMETRES if charts else NARROWEST_TABLE_CENTIMETRES
    title = column_pixels(title_width(sheet.cell(1, 1))) if view_sheet.title else 0
    return max(centimetres * PIXELS_PER_CENTIMETRE * len(view_sheet.lanes), min(title, WIDEST_TITLE_CENTIMETRES * PIXELS_PER_CENTIMETRE))


def wrap_long_title(sheet, last_column: int) -> None:
    title = sheet.cell(1, 1)
    across = sum(widths_of(sheet, 1, last_column).values())
    if title.style != TITLE or title_width(title) <= across:
        return
    title.alignment = Alignment(vertical="center", wrap_text=True)
    merge_across(sheet, 1, 1, last_column)
    sheet.row_dimensions[1].height = ceil(title_width(title) / across) * title.font.size * TITLE_LINE_SHARE


def view_blocks(view_sheet: ViewSheet, views: list[Placed], charts: list[PlacedChart], last_row: int) -> list[tuple[int, int]]:
    if view_sheet.is_side_by_side:
        starts = [1, *view_sheet.page_starts]
        return [(start, following - 1) for start, following in zip(starts, [*view_sheet.page_starts, last_row + 1])]
    rows_of_charts: dict[int, int] = {}
    for chart in charts:
        if any(placed.spot.rows_for_charts and placed.first_row <= chart.spot.row <= placed.last_row for placed in views):
            continue
        rows_of_charts[chart.spot.row] = max(chart.last_row, rows_of_charts.get(chart.spot.row, 0))
    first, *rest = sorted([*((placed.first_row, placed.last_row) for placed in views), *rows_of_charts.items()])
    return [(1, first[1]), *rest]


def set_page(sheet, plan: PagePlan, last_column: int, last_row: int) -> None:
    apply_page_setup(sheet, {"paperSize": DEFAULT_PAPER.name, "orientation": plan.shape.orientation, "printArea": f"A1:{get_column_letter(last_column)}{last_row}"})
    for side, inches in plan.shape.margins.items():
        setattr(sheet.page_margins, side, inches)
    if plan.pages_wide > 1:
        break_columns(sheet, plan, last_column)
    if plan.is_scaled:
        apply_page_setup(sheet, {"scale": plan.percent})
        for row in plan.pages.starts:
            sheet.row_breaks.append(Break(id=row - 1))
        return
    apply_page_setup(sheet, {"fitToWidth": 1, "fitToHeight": plan.pages.count})


def set_up_pages(workbook, compiler: Compiler, look: Look) -> None:
    for table in compiler.tables:
        sheet = workbook[table.sheet]
        narrow_text_columns(sheet, [index for index, column in enumerate(table.columns, start=1) if column.role == "dimension"], len(table.columns), table.last_row)
        set_up_table_page(sheet, len(table.columns), table.last_row, table.note_row)
    if compiler.assumptions.entries:
        sheet = workbook[compiler.assumptions.sheet]
        set_up_table_page(sheet, sheet.max_column, sheet.max_row)
    for sheet in workbook.worksheets:
        write_footer(sheet, look)
        for dimension in sheet.column_dimensions.values():
            dimension.reindex()


def set_up_table_page(sheet, last_column: int, last_row: int, note_row: int | None = None) -> None:
    printed_row = note_row or last_row
    heights = {row: sheet_row_pixels(sheet, row) for row in range(1, printed_row + 1)}
    width = pixels_across(widths_of(sheet, 1, last_column))
    plan = page_plan(width, [(1, printed_row)], heights, sum(heights[row] for row in range(1, HEADER_ROW + 1)))
    give_long_text_the_rest(sheet, last_column, last_row, plan.width)
    spread_columns(sheet, last_column, plan.width, [HEADER_ROW])
    fit_source_rows(sheet, last_row)
    set_page(sheet, plan, last_column, printed_row)
    sheet.print_title_rows = f"1:{HEADER_ROW}"


def give_long_text_the_rest(sheet, last_column: int, last_row: int, page_pixels: float) -> None:
    widths = widths_of(sheet, 1, last_column)
    unwrapped = unwrapped_widths(sheet.iter_rows(min_row=FIRST_ROW, max_row=last_row, max_col=last_column))
    missing = {column: unwrapped[column] - width for column, width in widths.items() if unwrapped.get(column, 0) > width}
    rest = max(page_pixels - pixels_across(widths), 0) / MAXIMUM_DIGIT_PIXELS
    share = min(rest / sum(missing.values()), 1) if missing else 0
    set_widths(sheet, {column: widths[column] + wanted * share for column, wanted in missing.items()})


def break_columns(sheet, plan: PagePlan, last_column: int) -> None:
    sheet.print_title_cols = "A:A"
    share, covered, breaks = pixels_across(widths_of(sheet, 1, last_column)) / plan.pages_wide, 0.0, 1
    for column, width in widths_of(sheet, 1, last_column).items():
        if covered + column_pixels(width) > share * breaks and breaks < plan.pages_wide:
            sheet.col_breaks.append(Break(id=column - 1))
            breaks += 1
        covered += column_pixels(width)


def narrow_text_columns(sheet, text_columns: list[int], last_column: int, last_row: int) -> None:
    widths = widths_of(sheet, 1, last_column)
    narrowable = [column for column in text_columns if widths[column] > NARROWEST_TEXT_COLUMN]
    while narrowable and pixels_across(widths) > WIDEST_SHEET:
        widest = max(narrowable, key=widths.get)
        widths[widest] = max(widths[widest] - NARROWING_STEP, NARROWEST_TEXT_COLUMN)
        narrowable = [column for column in narrowable if widths[column] > NARROWEST_TEXT_COLUMN]
    set_widths(sheet, widths)
    fit_source_rows(sheet, last_row)


def write_footer(sheet, look: Look) -> None:
    title = sheet.parent.properties.title
    is_said_beside = title and title != sheet.title and len(title) <= LONGEST_FOOTER_TITLE
    named = SHEET_NAME + (f" · {title.replace('&', '&&')}" if is_said_beside else "")
    for part, text in ((sheet.oddFooter.left, named), (sheet.oddFooter.right, PAGE_NUMBERS)):
        part.text, part.size, part.color = text, FOOTER_POINTS, look.print["muted"]
