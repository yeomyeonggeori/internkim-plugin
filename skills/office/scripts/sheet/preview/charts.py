from __future__ import annotations

import colorsys
from dataclasses import dataclass, replace
from itertools import count
from math import ceil, floor, log10

from openpyxl.utils import range_boundaries

from charts.kinds import PERCENT_GROUPING, STACKED_GROUPINGS, plot_kind
from charts.look import GENERAL_FORMAT, LABEL_FLAGS, ChartLook, LabelLook, LineLook, TextLook, document_look
from charts.svg import MOST_GRID_LINES, ChartModel, ChartSeries, chart_svg, nice_step, plotted_values
from sheet.operations.charts import REVERSED_ORIENTATION
from sheet.preview.text_runs import VISIBLE_PIXELS
from render.office_preview import data_uri, pixels, style_attribute
from core.units import emu_to_pixels, points_to_pixels
from core.office_theme import ACCENT_SLOTS, THEME_SLOTS
from sheet.workbook.theme_colors import DRAWN_SLOTS


ACCENT_POSITIONS = tuple(THEME_SLOTS.index(slot) for slot in ACCENT_SLOTS)
# ECMA-376 Part 1, 20.1.4.1.24 latin: +mj-lt names the theme's major Latin font
THEME_TITLE_FONT = "+mj-lt"
SLOT_DRAWN_AS = {drawn: slot for slot, drawn in DRAWN_SLOTS.items()}
WHOLE_PERCENT = 100000
PIXELS_AROUND_THE_PLOT, PIXELS_PER_AXIS_LABEL, FEWEST_AXIS_LABELS = 75, 18, 3
AXIS_STEP_DIGITS = (1, 2, 5)
DRAWN_PLOT_KINDS = ("column", "bar", "line", "area", "pie", "doughnut", "scatter")


@dataclass(frozen=True)
class Box:
    left: float
    top: float
    width: float
    height: float


def drawing_box(anchor, frame, columns: list[int], body_rows: list[int], scale: float, image=None) -> Box | None:
    start = getattr(anchor, "_from", None)
    if start is None or not columns or not body_rows:
        return None
    left = axis_position(start.col + 1, columns[0], frame.columns, frame.widths) + emu_to_pixels(start.colOff or 0)
    top = axis_position(start.row + 1, body_rows[0], frame.rows, frame.heights) + emu_to_pixels(start.rowOff or 0)
    end = getattr(anchor, "to", None)
    extent = getattr(anchor, "ext", None)
    if end is not None:
        width = axis_position(end.col + 1, columns[0], frame.columns, frame.widths) + emu_to_pixels(end.colOff or 0) - left
        height = axis_position(end.row + 1, body_rows[0], frame.rows, frame.heights) + emu_to_pixels(end.rowOff or 0) - top
    elif extent is not None:
        width, height = emu_to_pixels(extent.width), emu_to_pixels(extent.height)
    else:
        width, height = (image.width, image.height) if image is not None else (480, 288)
    box = Box(left * scale, top * scale, max(width, 1) * scale, max(height, 1) * scale)
    page_width = sum(frame.widths[column] for column in columns) * scale
    page_height = sum(frame.heights[row] for row in body_rows) * scale
    return box if overlaps(box, page_width, page_height) else None


def axis_position(target: int, first_on_page: int, frame_items: list[int], sizes: dict) -> float:
    if target >= first_on_page:
        return sum(sizes[item] for item in frame_items if first_on_page <= item < target)
    return -sum(sizes[item] for item in frame_items if target <= item < first_on_page)


def overlaps(box: Box, page_width: float, page_height: float) -> bool:
    return (
        box.left < page_width - VISIBLE_PIXELS
        and box.left + box.width > VISIBLE_PIXELS
        and box.top < page_height - VISIBLE_PIXELS
        and box.top + box.height > VISIBLE_PIXELS
    )


def is_whole(box: Box, page_width: float, page_height: float) -> bool:
    return (
        box.left >= -VISIBLE_PIXELS
        and box.top >= -VISIBLE_PIXELS
        and box.left + box.width <= page_width + VISIBLE_PIXELS
        and box.top + box.height <= page_height + VISIBLE_PIXELS
    )


def image_html(image, box: Box) -> str:
    data = image._data()
    kind = (getattr(image, "format", None) or "png").lower()
    return f'<img src="{data_uri(f"image/{kind}", data)}"{style_attribute(absolute(box))}>'


def absolute(box: Box) -> dict:
    return {"position": "absolute", "left": pixels(box.left), "top": pixels(box.top), "width": pixels(box.width), "height": pixels(box.height)}


def chart_html(chart, box: Box, values_workbook, palette: tuple, preview, scale: float, title_family: str, text_family: str) -> str:
    model = chart_model(chart, values_workbook, preview)
    look = own_look(chart, chart_look(chart, model, palette), palette, scale)
    if takes_title_font(chart.title):
        look = replace(look, title=replace(look.title, family=title_family))
    look = replace(look, major_unit=look.major_unit or unit_with_room(model, look.value_limits, box.height / scale))
    return f"<div{style_attribute(absolute(box))}>{chart_svg(model, box.width, box.height, look, text_family)}</div>"


def own_look(chart, look: ChartLook, palette: tuple, scale: float) -> ChartLook:
    category_axis, value_axis = getattr(chart, "x_axis", None), getattr(chart, "y_axis", None)
    has_labels_only = bool(getattr(value_axis, "delete", False))
    gridlines = getattr(value_axis, "majorGridlines", None)
    axis_line = getattr(getattr(category_axis, "spPr", None), "ln", None)
    return replace(
        look,
        title=own_text(title_properties(chart.title), look.title, palette, scale),
        text=own_text(default_properties(getattr(category_axis, "txPr", None)), look.text, palette, scale),
        title_is_leading=starts_at_left(chart.title),
        legend_is_leading=starts_at_left(chart.legend),
        legend_position=getattr(chart.legend, "position", None) if starts_at_left(chart.legend) else look.legend_position,
        frame=None if is_unframed(chart.graphical_properties) else look.frame,
        gridlines=None if gridlines is None and value_axis is not None else painted_line(gridlines, palette) or look.gridlines,
        axis_line=solid_color(axis_line, palette) or look.axis_line,
        lines=line_looks(chart, scale),
        value_axis_shown=look.value_axis_shown and not has_labels_only,
        labels=tuple(own_labels(plot_labels(chart), labels, palette, scale) for labels in look.labels),
    )


def line_looks(chart, scale: float) -> tuple[LineLook, ...]:
    unnamed = {entry.idx for entry in getattr(chart.legend, "legendEntry", None) or [] if entry.delete}
    return tuple(line_look(item, index not in unnamed, scale) for index, item in enumerate(chart_items(chart)))


def line_look(item, is_named: bool, scale: float) -> LineLook:
    line, marker = getattr(item.graphicalProperties, "line", None), getattr(item, "marker", None)
    default = LineLook()
    width = 0 if getattr(line, "noFill", None) else emu_to_pixels(line.w) * scale if getattr(line, "w", None) else default.width
    is_unmarked = marker is not None and marker.symbol is None
    radius = 0 if is_unmarked else points_to_pixels(marker.size) * scale / 2 if marker is not None and marker.size else default.marker
    return LineLook(width, radius, getattr(line, "prstDash", None) not in (None, "solid"), is_named)


def plot_labels(chart):
    return next((plot.dLbls for plot in chart_plots(chart) if getattr(plot, "dLbls", None) is not None), None)


def own_labels(written, look: LabelLook | None, palette: tuple, scale: float) -> LabelLook | None:
    if written is None or look is None:
        return look
    default = look.default
    return replace(look, default=replace(default, format_code=written.numFmt or default.format_code, text=own_text(default_properties(written.txPr), default.text, palette, scale)))


def painted_line(element, palette: tuple) -> str | None:
    return solid_color(getattr(getattr(element, "spPr", None), "ln", None), palette)


def is_unframed(properties) -> bool:
    return bool(properties is not None and properties.noFill and properties.ln is not None and properties.ln.noFill)


def starts_at_left(element) -> bool:
    layout = getattr(getattr(element, "layout", None), "manualLayout", None)
    return layout is not None and layout.xMode == "edge" and layout.x == 0


def takes_title_font(title) -> bool:
    latin = getattr(title_properties(title), "latin", None)
    return latin is not None and latin.typeface == THEME_TITLE_FONT


def title_properties(title):
    paragraphs = title.tx.rich.p if title is not None and title.tx is not None and title.tx.rich is not None else []
    return next((run.rPr for paragraph in paragraphs for run in (paragraph.r or []) if run.rPr is not None), None)


def default_properties(rich_text):
    return next((paragraph.pPr.defRPr for paragraph in (rich_text.p if rich_text is not None else []) if paragraph.pPr is not None), None)


def own_text(properties, look: TextLook, palette: tuple, scale: float) -> TextLook:
    if properties is None:
        return look
    size = points_to_pixels(properties.sz / 100) * scale if properties.sz else look.size
    return replace(look, color=solid_color(properties, palette) or look.color, size=size, bold=look.bold if properties.b is None else bool(properties.b))


def chart_look(chart, model: ChartModel, palette: tuple) -> ChartLook:
    colors = point_colors(chart_items(chart), palette) if model.is_round else tuple(series_color(item, palette, index) for index, item in enumerate(chart_items(chart)))
    look = document_look(colors or round_colors(palette), len(model.series), model.is_round, model.stacked, chart.legend is not None, label_mode(chart))
    gap_width = next((plot.gapWidth for plot in chart_plots(chart) if getattr(plot, "gapWidth", None) is not None), None)
    value_axis, *further_axes = [getattr(plot, "y_axis", None) for plot in chart_plots(chart)]
    look = replace(look, reversed_categories=is_reversed(getattr(chart, "x_axis", None)), major_unit=getattr(value_axis, "majorUnit", None), axis_format=own_format(value_axis) or look.axis_format, secondary_format=written_format(further_axes[0]) if further_axes else None)
    look = replace(look, value_limits=automatic_line_limits(model, look.major_unit))
    return replace(look, gap_width=gap_width) if gap_width is not None else look


def unit_with_room(model: ChartModel, limits: tuple[float | None, float | None], height: float) -> float | None:
    low, high = limits
    values = [0.0, *plotted_values(model, list(model.series))] if low is None else [low, high]
    span = max(values) - min(values)
    if not span or any(series.kind != "line" for series in model.series):
        return None
    narrowest, most_labels = span / MOST_GRID_LINES, max(floor((height - PIXELS_AROUND_THE_PLOT) / PIXELS_PER_AXIS_LABEL), FEWEST_AXIS_LABELS)
    steps = (digit * 10.0 ** exponent for exponent in count(floor(log10(narrowest))) for digit in AXIS_STEP_DIGITS)
    return next(step for step in steps if step >= narrowest and ceil(max(values) / step) - floor(min(values) / step) + 1 <= most_labels)


# Microsoft support article 214075, how chart axis limits are calculated: an axis leaves zero when its values differ by less than a sixth of the highest
def automatic_line_limits(model: ChartModel, major_unit: float | None) -> tuple[float | None, float | None]:
    values = [value for series in model.series for value in series.values if value is not None]
    if model.stacked or not values or any(series.kind != "line" for series in model.series):
        return None, None
    lowest, highest = min(values), max(values)
    spread = highest - lowest
    if lowest <= 0 or not 0 < spread < highest / 6:
        return None, None
    step = major_unit or nice_step(spread * 1.5)
    return floor((lowest - spread / 2) / step) * step, ceil(highest / step) * step


def written_format(axis) -> str:
    return getattr(getattr(axis, "numFmt", None), "formatCode", None) or GENERAL_FORMAT


def own_format(axis) -> str | None:
    written = written_format(axis)
    return None if written == GENERAL_FORMAT else written


def is_reversed(axis) -> bool:
    return getattr(getattr(axis, "scaling", None), "orientation", None) == REVERSED_ORIENTATION


def chart_plots(chart) -> list:
    return list(getattr(chart, "_charts", None) or [chart])


def chart_items(chart) -> list:
    return [item for plot in chart_plots(chart) for item in plot.series]


def series_kind(plot, preview) -> str:
    kind = plot_series_kind(plot)
    if kind in DRAWN_PLOT_KINDS:
        return kind
    preview.approximate(f"{plot.tagname} drawn as lines over its categories")
    return "line"


def plot_series_kind(plot) -> str:
    return plot_kind(plot.tagname, getattr(plot, "barDir", None)) or plot.tagname


def is_stacked(plot) -> bool:
    return getattr(plot, "grouping", None) in STACKED_GROUPINGS


def axis_identifier(plot) -> int | None:
    axis = getattr(plot, "y_axis", None)
    return getattr(axis, "axId", None)


def chart_model(chart, values_workbook, preview) -> ChartModel:
    plots = chart_plots(chart)
    series = []
    for plot in plots:
        kind = series_kind(plot, preview)
        for item in plot.series:
            values = numbers(getattr(item, "val", None) or getattr(item, "yVal", None), values_workbook)
            across = tuple(0.0 if value is None else value for value in numbers(getattr(item, "xVal", None), values_workbook))
            series.append(ChartSeries(series_name(item, values_workbook, len(series)), values, kind, across))
    return ChartModel(
        categories=tuple(chart_categories(chart, values_workbook)),
        category_groups=category_groups(chart, values_workbook),
        series=tuple(series),
        title=chart_title(chart),
        stacked=any(is_stacked(plot) for plot in plots),
        percent_stacked=any(getattr(plot, "grouping", None) == PERCENT_GROUPING for plot in plots),
        secondary_axis=len({axis_identifier(plot) for plot in plots}) > 1,
        axis_titles=(axis_title(chart, "x_axis"), axis_title(chart, "y_axis")),
    )


def axis_title(chart, axis_name: str) -> str:
    return title_text(getattr(getattr(chart, axis_name, None), "title", None))


def numbers(source, values_workbook) -> tuple[float, ...]:
    reference = source.numRef.f if source is not None and source.numRef is not None else None
    return tuple(float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None for value in reference_values(reference, values_workbook))


def label_mode(chart) -> str:
    labels = plot_labels(chart)
    shown = {flag for flags in LABEL_FLAGS.values() for flag in flags if labels is not None and getattr(labels, flag)}
    exact = next((mode for mode, flags in LABEL_FLAGS.items() if set(flags) == shown), None)
    return exact or ("value" if "showVal" in shown else "none")


def series_name(item, values_workbook, index: int) -> str:
    name_reference = item.tx.strRef.f if item.tx is not None and item.tx.strRef is not None else None
    names = reference_values(name_reference, values_workbook)
    return str(names[0]) if names else (item.tx.v if item.tx is not None and item.tx.v else f"계열 {index + 1}")


def point_colors(items: list, palette: tuple) -> tuple:
    points = list(getattr(items[0], "dPt", None) or []) if items else []
    painted = {point.idx: solid_color(point.graphicalProperties, palette) for point in points}
    if not any(painted.values()):
        return round_colors(palette)
    defaults = round_colors(palette)
    count = max(painted) + 1
    return tuple(painted.get(index) or defaults[index % len(defaults)] for index in range(count))


def solid_color(properties, palette: tuple) -> str | None:
    fill = getattr(properties, "solidFill", None) if properties is not None else None
    if fill is None:
        return None
    if getattr(fill, "schemeClr", None) is not None:
        return scheme_color(fill.schemeClr, palette)
    rgb = getattr(fill, "srgbClr", None)
    value = rgb if isinstance(rgb, str) else getattr(rgb, "val", None)
    return f"#{value.lower()}" if value else None


def scheme_color(color, palette: tuple) -> str | None:
    slot = SLOT_DRAWN_AS.get(color.val, color.val)
    if slot not in THEME_SLOTS:
        return None
    red, green, blue = (channel / 255 for channel in bytes.fromhex(palette[THEME_SLOTS.index(slot)]))
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    shaded = min(1.0, lightness * (color.lumMod or WHOLE_PERCENT) / WHOLE_PERCENT + (color.lumOff or 0) / WHOLE_PERCENT)
    return "#" + "".join(f"{round(channel * 255):02x}" for channel in colorsys.hls_to_rgb(hue, shaded, saturation))


def round_colors(palette: tuple) -> tuple:
    return tuple(f"#{palette[slot].lower()}" for slot in ACCENT_POSITIONS)


def reference_values(reference: str | None, values_workbook) -> list:
    if not reference:
        return []
    sheet_name, _, cells = reference.rpartition("!")
    sheet_name = sheet_name.strip("'") or values_workbook.active.title
    if sheet_name not in values_workbook.sheetnames:
        return []
    worksheet = values_workbook[sheet_name]
    min_column, min_row, max_column, max_row = range_boundaries(cells.replace("$", ""))
    return [worksheet.cell(row=row, column=column).value for row in range(min_row, max_row + 1) for column in range(min_column, max_column + 1)]


def series_color(item, palette: tuple, index: int) -> str:
    properties = getattr(item, "graphicalProperties", None) or getattr(item, "spPr", None)
    marker = getattr(getattr(item, "marker", None), "graphicalProperties", None)
    color = solid_color(properties, palette) or solid_color(getattr(properties, "line", None), palette) or solid_color(marker, palette)
    if color:
        return color
    return f"#{palette[ACCENT_POSITIONS[index % len(ACCENT_POSITIONS)]].lower()}"


def category_levels(reference: str, values_workbook) -> list[list]:
    first_column, _, last_column, _ = range_boundaries(reference.rpartition("!")[2].replace("$", ""))
    count, values = last_column - first_column + 1, reference_values(reference, values_workbook)
    return [values[level::count] for level in range(count)]


def category_groups(chart, values_workbook) -> tuple[tuple[str, int], ...]:
    source = next((item.cat for item in chart_items(chart) if item.cat is not None and item.cat.multiLvlStrRef is not None), None)
    if source is None:
        return ()
    outer, *_ = category_levels(source.multiLvlStrRef.f, values_workbook)
    starts = [index for index, value in enumerate(outer) if index == 0 or value is not None]
    return tuple((str(outer[start] or ""), end - start) for start, end in zip(starts, [*starts[1:], len(outer)]))


def chart_categories(chart, values_workbook) -> list[str]:
    for item in chart_items(chart):
        source = item.cat
        if source is None:
            continue
        if source.multiLvlStrRef is not None:
            return ["" if value is None else str(value) for value in category_levels(source.multiLvlStrRef.f, values_workbook)[-1]]
        reference = source.strRef.f if source.strRef is not None else source.numRef.f if source.numRef is not None else None
        values = reference_values(reference, values_workbook)
        if values:
            return ["" if value is None else str(value) for value in values]
    return []


def chart_kind(chart) -> str:
    return "+".join(dict.fromkeys(plot_series_kind(plot) for plot in chart_plots(chart)))


def chart_title(chart) -> str:
    return title_text(chart.title)


def title_text(title) -> str:
    if title is None or title.tx is None or title.tx.rich is None:
        return ""
    return "".join(run.t or "" for paragraph in title.tx.rich.p for run in (paragraph.r or []))
