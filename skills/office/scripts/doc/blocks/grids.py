from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import accumulate, product
from math import ceil, sqrt

from core.figure_phrase import FigurePhrase
from core.text_script import spaces_beside_figures
from doc.blocks.composition import FieldPair, FieldStrip, FigureRow, KeyFigure, Section
from doc.blocks.design import BOLD, POINTS_PER_MILLIMETRE, SECTION_VOICES, VOICES, WIDTHS, WRITING_WIDTH, WRITING_WIDTH_MINIMUM, Design
from doc.blocks.latex_math import text_with_math_drawn
from doc.blocks.markdown import Table, inline_segments, link_parts, strip_inline_markers
from doc.blocks.steps import Steps
from doc.model.table_columns import cell_figure, columns_to_tick, holds_a_mark, holds_figures


FIRST_COLUMN_MINIMUM = 34.0
FIGURE_COLUMN_MINIMUM = 18.0
COLUMN_MINIMUM = 14.0
STRETCHED_SHARE = 0.86
FIELD_ROWS_MAXIMUM = 3
FIELD_COLUMNS_MINIMUM = 3
FIELD_LABEL_SHARE = 0.3
FIGURE_SIZE_MINIMUM = 13.0
FIGURE_SIZE_STEP = 0.5
WRAPPED_LINES = 1.5
MEASURING_SLACK = 1.5
SPACE_BESIDE_A_FIGURE = 0.25
ROWS_KEPT_WHOLE = 12
HEIGHT_KEPT_WHOLE = 0.7


@dataclass(frozen=True)
class FieldGrid:
    rows: tuple[tuple[FieldPair, ...], ...]
    widths: tuple[float, ...]
    is_stacked: bool


@dataclass(frozen=True)
class FigureGrid:
    widths: tuple[float, ...]
    size: float
    is_wrapped: bool


@dataclass(frozen=True)
class TableGrid:
    widths: tuple[float, ...]
    indent: float


def drawn_text(text: str) -> str:
    segments = [(link_parts(segment) or (segment,))[0] for segment in inline_segments(text)]
    return text_with_math_drawn(strip_inline_markers("".join(segments)))


def widest(design: Design, voice: str, text: str, space_beside_a_figure: float = SPACE_BESIDE_A_FIGURE) -> float:
    added_space = design.voice_size(VOICES[voice]) * space_beside_a_figure
    return max((line_width(design, voice, line) + spaces_beside_figures(line) * added_space for line in text.split("\n")), default=0.0) + MEASURING_SLACK


def line_width(design: Design, voice: str, line: str) -> float:
    return sum(design.text_width(replace(VOICES[voice], weight=BOLD) if segment.startswith("*") else VOICES[voice], drawn_text(segment)) for segment in inline_segments(line))


def text_width_points(design: Design) -> float:
    return design.page.text_width * POINTS_PER_MILLIMETRE


def number_width(design: Design, sections: list[Section]) -> float:
    widths = [widest(design, SECTION_VOICES[section.level - 1], section.number) for section in sections if section.number]
    return max(widths) + WIDTHS.number * POINTS_PER_MILLIMETRE if widths else 0.0


def field_grid(design: Design, strip: FieldStrip) -> FieldGrid:
    available, gap = text_width_points(design), WIDTHS.field * POINTS_PER_MILLIMETRE
    pairs = strip.pairs
    for row_count in range(1, 1 if strip.is_stacked else FIELD_ROWS_MAXIMUM + 1):
        columns = ceil(len(pairs) / row_count)
        rows = tuple(pairs[start:start + columns] for start in range(0, len(pairs), columns))
        widths = tuple(max(pair_width(design, row[column]) for row in rows if column < len(row)) + (gap if column < columns - 1 else 0) for column in range(columns))
        if sum(widths) <= available and (row_count == 1 or columns >= FIELD_COLUMNS_MINIMUM):
            return FieldGrid(rows, widths, False)
    label = max(widest(design, "field-label", pair.label) for pair in pairs) + WIDTHS.field_label * POINTS_PER_MILLIMETRE
    label = min(label, available * FIELD_LABEL_SHARE)
    return FieldGrid(tuple((pair,) for pair in pairs), (label, available - label), True)


def is_kept_whole(design: Design, block) -> bool:
    if isinstance(block, Steps):
        return len(block.entries) <= ROWS_KEPT_WHOLE
    if not isinstance(block, Table):
        return True
    is_short = bool(block.write_in_columns) or len(block.rows) <= ROWS_KEPT_WHOLE
    return is_short and table_height(design, block) <= design.page.body.height * HEIGHT_KEPT_WHOLE


def table_height(design: Design, table: Table) -> float:
    widths = table_grid(design, table).widths
    writing_row = design.writing_row * POINTS_PER_MILLIMETRE if table.write_in_columns else 0.0
    return sum(max(text_height(design, voice, row, widths), 0.0 if voice == "header" else writing_row) for voice, row in zip(table.row_voices(), table.rows))


def text_height(design: Design, voice: str, row: list[str], widths: tuple[float, ...]) -> float:
    lines = max(sum(ceil(line_width(design, voice, line) / (width - column_gap(index))) or 1 for line in cell.split("\n")) for index, (cell, width) in enumerate(zip(row, widths)))
    return lines * design.voice_size(VOICES[voice]) * design.voice_leading(VOICES[voice]) + 2 * design.spaces.inside_row * POINTS_PER_MILLIMETRE


def when_width(design: Design, steps: Steps) -> float:
    widest_when = max(widest(design, "step-when", step.when) for step in steps.entries) + WIDTHS.column * POINTS_PER_MILLIMETRE
    return min(widest_when, text_width_points(design) * FIELD_LABEL_SHARE)


def pair_width(design: Design, pair: FieldPair) -> float:
    return max(widest(design, "field-label", pair.label), widest(design, "field-value", pair.value))


def figure_grid(design: Design, row: FigureRow) -> FigureGrid:
    whole, full = text_width_points(design), design.sizes.figure
    steps = max(0, int((full - FIGURE_SIZE_MINIMUM) / FIGURE_SIZE_STEP))
    for space, step in product((SPACE_BESIDE_A_FIGURE, 0.0), range(steps + 1)):
        size = full - step * FIGURE_SIZE_STEP
        needed = [one_line_width(design, figure, size / full, space) for figure in row.figures]
        if sum(needed) <= whole:
            return FigureGrid(evened(needed, whole), round(size, 1), False)
    width = whole / len(row.figures)
    size = min(wrapped_size(design, figure.phrase, width - figure_padding()) for figure in row.figures)
    return FigureGrid((width,) * len(row.figures), max(FIGURE_SIZE_MINIMUM, round(size, 1)), True)


def figure_padding() -> float:
    return 2 * WIDTHS.column * POINTS_PER_MILLIMETRE


def one_line_width(design: Design, figure: KeyFigure, scale: float, space_beside_a_figure: float = 0.0) -> float:
    phrase = figure.phrase
    words = words_width(design, phrase.lead_in) + words_width(design, phrase.unit) + unit_gap(phrase) * POINTS_PER_MILLIMETRE
    longest_word = max((widest(design, "figure-caption", word) for word in figure.caption.split()), default=0.0)
    before_the_unit = spaces_beside_figures(phrase.number[-1:] + phrase.unit[:1]) * design.sizes.figure * space_beside_a_figure
    return figure_padding() + max(words + (widest(design, "figure", phrase.number, space_beside_a_figure) + before_the_unit) * scale, longest_word)


def evened(needed: list[float], available: float) -> tuple[float, ...]:
    wide: set[int] = set()
    while True:
        share = (available - sum(needed[index] for index in wide)) / (len(needed) - len(wide))
        wider = {index for index, width in enumerate(needed) if index not in wide and width > share + MEASURING_SLACK}
        if not wider:
            return tuple(needed[index] if index in wide else share for index in range(len(needed)))
        wide |= wider


def wrapped_size(design: Design, phrase: FigurePhrase, room: float) -> float:
    if " " in phrase.number:
        longest_word = max(phrase.number.split(), key=lambda word: widest(design, "figure", word))
        return min(fitting_size(design, longest_word, room), fitting_size(design, phrase.number, room * WRAPPED_LINES))
    return fitting_size(design, phrase.number, room - words_width(design, phrase.lead_in))


def fitting_size(design: Design, number: str, room: float) -> float:
    return design.sizes.figure * min(1.0, room / widest(design, "figure", number))


def words_width(design: Design, words: str) -> float:
    return widest(design, "figure-unit", words) if words else 0.0


def unit_gap(phrase: FigurePhrase) -> float:
    return WIDTHS.unit if phrase.unit[:1].isalpha() else 0.0


def with_shared_edges(design: Design, blocks: list) -> list:
    if not design.indent:
        return blocks
    sections = list(accumulate(isinstance(block, Section) and block.level == 1 for block in blocks))
    widened = {section for section, block in zip(sections, blocks) if isinstance(block, Table) and block.rows and not table_grid(design, block).indent}
    return [replace(block, takes_full_width=True) if isinstance(block, Table) and section in widened else block for section, block in zip(sections, blocks)]


def table_grid(design: Design, table: Table) -> TableGrid:
    if table.widths_points:
        return TableGrid(table.widths_points, 0.0)
    whole, indent = text_width_points(design), 0.0 if table.takes_full_width else design.indent * POINTS_PER_MILLIMETRE
    natural = [content_width(design, table, index) for index in range(len(table.rows[0]))]
    comfortable = [max(width, minimum_width(design, table, index)) for index, width in enumerate(natural)]
    if sum(comfortable) <= whole:
        indent = indent if sum(comfortable) <= whole - indent else 0.0
        return TableGrid(tuple(stretched(comfortable, table, whole - indent)), indent)
    open_columns = columns_open_to_write(table)
    wanted = [comfortable[index] if index in open_columns else width for index, width in enumerate(natural)]
    on_one_line = [narrowest_width(design, table, index) if index in open_columns else width for index, width in enumerate(natural)]
    if open_columns and sum(on_one_line) <= whole:
        return TableGrid(tuple(stretched(on_one_line, table, whole)), 0.0)
    shortest = [min(width, narrowest_width(design, table, index)) for index, width in enumerate(wanted)]
    return TableGrid(tuple(shared(wanted, shortest, whole)), 0.0)


def content_width(design: Design, table: Table, index: int) -> float:
    return column_gap(index) + max(widest(design, voice, cell) for voice, cell in voiced_cells(table, index))


def minimum_width(design: Design, table: Table, index: int) -> float:
    return column_gap(index) + minimum_measure(table, index) * POINTS_PER_MILLIMETRE + label_width(design, table, index)


def columns_open_to_write(table: Table) -> list[int]:
    leading = [table.rows[1], *(table.rows[end + 1] for end in table.group_ends)] if table.group_ends else table.rows[1:]
    return [index for index in table.write_in_columns if not all(holds_a_mark(row[index]) for row in leading)]


def label_width(design: Design, table: Table, index: int) -> float:
    if index not in columns_open_to_write(table):
        return 0.0
    return max((widest(design, voice, cell) for voice, cell in voiced_cells(table, index)[1:]), default=0.0)


def minimum_measure(table: Table, index: int) -> float:
    if index in columns_open_to_write(table):
        return WRITING_WIDTH
    if index == 0:
        return COLUMN_MINIMUM if holds_figures(table.rows[1:], 0) else FIRST_COLUMN_MINIMUM
    return FIGURE_COLUMN_MINIMUM if is_figure_column(table, index) else COLUMN_MINIMUM


def column_gap(index: int) -> float:
    return WIDTHS.column * POINTS_PER_MILLIMETRE if index else 0.0


def voiced_cells(table: Table, index: int) -> list[tuple[str, str]]:
    return [(voice, row[index]) for voice, row in zip(table.row_voices(), table.rows)]


def is_figure_column(table: Table, index: int) -> bool:
    return table.alignments[index] == "right"


def narrowest_width(design: Design, table: Table, index: int) -> float:
    unbroken = unbroken_width(design, table, index)
    if index not in columns_open_to_write(table):
        return unbroken
    return max(unbroken, column_gap(index) + label_width(design, table, index) + WRITING_WIDTH_MINIMUM * POINTS_PER_MILLIMETRE)


def unbroken_width(design: Design, table: Table, index: int) -> float:
    pieces = [(voice, piece) for voice, cell in voiced_cells(table, index) for piece in ([cell] if stays_on_one_line(table, index, cell) else drawn_text(cell).split())]
    return column_gap(index) + max((widest(design, voice, piece) for voice, piece in pieces), default=0.0)


def stays_on_one_line(table: Table, index: int, cell: str) -> bool:
    return is_figure_column(table, index) and (index not in table.columns_with_words or cell_figure(cell) is not None)


def stretched(widths: list[float], table: Table, available: float) -> list[float]:
    open_columns = columns_open_to_write(table)
    widened = open_columns and [*open_columns, *columns_to_tick(table.rows)] or [index for index in range(len(widths)) if not is_figure_column(table, index)] or range(len(widths))
    if sum(widths) < available * STRETCHED_SHARE and not open_columns:
        return widths
    spare = (available - sum(widths)) / len(widened)
    return [width + (spare if index in widened else 0) for index, width in enumerate(widths)]


def shared(natural: list[float], shortest: list[float], available: float) -> list[float]:
    if sum(shortest) >= available:
        return [width * available / sum(shortest) for width in shortest]
    open_columns, widths = set(range(len(natural))), list(natural)
    while True:
        room = available - sum(widths[index] for index in range(len(natural)) if index not in open_columns)
        weight = sum(sqrt(natural[index]) for index in open_columns)
        offers = {index: room * sqrt(natural[index]) / weight for index in open_columns}
        settled = {index: natural[index] if natural[index] <= offer else shortest[index] for index, offer in offers.items() if not shortest[index] < offer < natural[index]}
        if not settled:
            return [offers.get(index, widths[index]) for index in range(len(natural))]
        index = min(settled, key=lambda candidate: settled[candidate] == natural[candidate])
        widths[index] = settled[index]
        open_columns.discard(index)
        if not open_columns:
            return [width * available / sum(widths) for width in widths]
