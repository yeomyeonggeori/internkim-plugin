from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import cached_property
from itertools import groupby

from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from core.number_format import displayed, sections
from schemas.expression import Path, referenced_paths
from sheet.cell_room import MAXIMUM_DIGIT_PIXELS, column_pixels
from sheet.column_fit import INDENT_WIDTH, LINE_POINTS, HeaderFit, drawn_line_count, padding, text_characters
from sheet.declared import styles
from sheet.declared.assumptions import Assumptions
from sheet.declared.declared_names import DeclaredNames
from sheet.declared.documents import Document
from sheet.declared.formula_language import SENTENCE_FUNCTIONS, SheetParser
from sheet.declared.moments import is_moment, moment_format
from sheet.declared.page_plan import SURE_FIT, PagePlan, PageShape, page_plan
from sheet.declared.placed import ROWS_BETWEEN_PARTS, marked_partial
from sheet.declared.places import FiguresPlace, GroupedPlace, ListPlace
from sheet.declared.sentences import SLOT, Operand, SentenceReader, moment_operand
from sheet.declared.source_tables import Column, SourceTable, exact_number, invalid, plain_number, typed_word
from sheet.declared.spans import leading_spans, spans_fitting, widths_filling
from sheet.declared.units import NOTHING_DUE, NumberFormat, Unit, figures_in, labelled_format, written_number
from sheet.declared.vocabulary import MOMENT_TYPES
from sheet.declared.view_formulas import SUBTOTAL_CODES


NUMBER_WORDS = {"ko": "번호", "en": "No."}
SUBTOTAL_WORDS = {"ko": "{group} 소계", "en": "{group} subtotal"}
FEWEST_NUMBERED_LINES = 10
NUMBER_COLUMN_CHARACTERS = 6
FACTS_ACROSS, FACTS_ACROSS_A_NARROW_TABLE, NARROW_TABLE_COLUMNS = 3, 2, 5
BOLD_SHARE = 1.18
TITLE_SHARE_OF_BODY = 3.0
SENDER_SHARE_OF_BODY = BOLD_SHARE * styles.LEADING_FACT_POINTS / styles.BODY_POINTS
SPACE_AROUND_NUMBERS = 3
NARROWEST_FIGURE_TO_WRITE = 9
ROW_HEIGHTS = {styles.DOCUMENT_TITLE: 40, styles.DOCUMENT_SENDER: 40, styles.FACT_NAME: 15, styles.FACT: 27, styles.LEADING_FACT: 27, styles.DOCUMENT_HEADER: 24, styles.HEADER: 22, styles.GRAND_TOTAL: 28}
FONTS = {styles.DOCUMENT_HEADER: (styles.HEADER_POINTS, True), styles.HEADER: (styles.HEADER_POINTS, True), styles.LEADING_FACT: (styles.LEADING_FACT_POINTS, True), styles.DOCUMENT_SENDER: (styles.LEADING_FACT_POINTS, True), styles.DOCUMENT_TITLE: (TITLE_SHARE_OF_BODY * styles.BODY_POINTS / BOLD_SHARE, True), styles.NOTE: (styles.NOTE_POINTS, False)}
VERTICAL = {styles.FACT_NAME: "bottom", styles.FACT: "top", styles.LEADING_FACT: "top"}
SPACE_POINTS = 10
NOTHING_IN_WORDS = f'"{NOTHING_DUE}"'
FIRST_FACT_ROW = 3
ROWS_OFF_THE_PAGE = 2
PORTRAIT, LANDSCAPE = PageShape("portrait", 15), PageShape("landscape", 15)
MOST_COLUMNS_UPRIGHT = 9
PIXELS_PER_POINT = 96 / 72


@dataclass(frozen=True)
class Block:
    row: int
    first: int
    last: int
    content: object
    style: str
    horizontal: str = "left"
    number_format: str | None = None
    shown: str = ""
    wraps: bool = False
    indent: int = 0

    @property
    def vertical(self) -> str:
        return VERTICAL.get(self.style, "center")

    def height(self, widths: list[float], font: Font | None = None) -> float:
        font = font or styles.text("ink", *FONTS.get(self.style, (styles.BODY_POINTS, False)))
        room = sum(map(column_pixels, widths[self.first - 1:self.last])) - self.indent * INDENT_WIDTH * MAXIMUM_DIGIT_PIXELS
        lines = drawn_line_count(font, self.shown, room) if self.wraps else 1
        return ROW_HEIGHTS.get(self.style, styles.ROW_POINTS) + LINE_POINTS * font.sz / styles.BODY_POINTS * (lines - 1)


@dataclass(frozen=True)
class Fact:
    name: str
    content: object
    shown: str
    number_format: str | None
    is_computed: bool


def typed_figure(value: object) -> int | float | None:
    if isinstance(value, str):
        written = written_number(value)
        return plain_number(written[0]) if written is not None else None
    return value if isinstance(value, (int, float)) else None


def typed_value(entry: dict) -> object:
    value = entry.get("value")
    return typed_word(value.strip()) if isinstance(value, str) and value.strip() else value


def labelled_code(label: str, code: str) -> str:
    lead = f'"{label.replace(chr(34), "")} "'
    return ";".join(lead + section for section in sections(code))


@dataclass(frozen=True)
class DocumentReads:
    columns: dict[str, set[str]]
    assumptions: set[str]
    read_nowhere: frozenset[str] = frozenset()


def names_in_facts(document: Document, names: DeclaredNames) -> set[str]:
    facts = document.entry.get("facts") or []
    known = (*names.every, *(entry["name"] for entry in facts))
    slots = [slot for entry in facts if isinstance(entry.get("value"), str) for slot in SLOT.findall(entry["value"])]
    return {name for slot in slots for name in referenced_paths(SheetParser(slot, document.location, known, SENTENCE_FUNCTIONS).parse())}


class DocumentPage:
    def __init__(self, document: Document, sheet: str, names: DeclaredNames, reads: DocumentReads, language: str, scale: float):
        self.document = document
        self.sheet = sheet
        self.names = names
        self.assumptions: Assumptions = names.assumptions
        self.reads = reads
        self.language = language
        self.items = document.items
        self.columns = [column for column in self.items.columns if column.name != self.items.heading_column]
        leads_with_text = not self.columns[0].holds_numbers and self.columns[0].type not in MOMENT_TYPES
        self.first_item_column = 1 + int(leads_with_text and self.items.row_count >= FEWEST_NUMBERED_LINES)
        self.shape = PORTRAIT if len(self.natural_widths) <= MOST_COLUMNS_UPRIGHT else LANDSCAPE
        self.width_pixels = self.shape.content[0] * SURE_FIT / scale
        self.height_pixels = self.shape.content[1] * SURE_FIT / scale
        self.widths = widths_filling(self.natural_widths, self.stretching, self.width_pixels / MAXIMUM_DIGIT_PIXELS)
        self.last_column = len(self.widths)
        self.lay_out()

    @property
    def facts(self) -> list[Fact]:
        return self.facts_reading({name: replace(operand, text=self.fact_address(index)) for index, (name, operand) in self.typed_facts.items()})

    def facts_reading(self, typed: dict[str, Operand]) -> list[Fact]:
        return [self.fact(entry, f"{self.document.location}.facts[{index}]", typed) for index, entry in enumerate(self.document.entry.get("facts") or [])]

    @cached_property
    def typed_facts(self) -> dict[int, tuple[str, Operand]]:
        given = [(index, entry["name"], typed_value(entry)) for index, entry in enumerate(self.document.entry.get("facts") or [])]
        return {index: (name, moment_operand("", value)) for index, name, value in given if is_moment(value)}

    def fact_address(self, index: int) -> str:
        line, column = divmod(index, len(self.fact_spans))
        return f"${get_column_letter(self.fact_spans[column][0] + 1)}${FIRST_FACT_ROW + 2 * line + 1}"

    @property
    def is_numbered(self) -> bool:
        return self.first_item_column > 1

    @property
    def stretching(self) -> list[bool]:
        return [*([False] if self.is_numbered else []), *(not column.holds_numbers and column.type not in MOMENT_TYPES for column in self.columns)]

    @cached_property
    def natural_widths(self) -> list[float]:
        return [*([NUMBER_COLUMN_CHARACTERS] if self.is_numbered else []), *(self.natural_width(column) for column in self.columns)]

    def natural_width(self, column: Column) -> float:
        header = HeaderFit(styles.HEADER_POINTS / styles.BODY_POINTS, is_tight=True).width(self.items.header(column))
        shown = [text_characters(self.shown_cell(self.items, position, column)) + self.indent_of(self.items, column) * INDENT_WIDTH for position in range(len(self.items.rows))] + [NARROWEST_FIGURE_TO_WRITE if self.items.blank_rows else 0]
        if column.name == self.amount_column.name:
            shown += [text_characters(self.shown_total(step)) * BOLD_SHARE * styles.GRAND_TOTAL_POINTS / styles.BODY_POINTS for step in self.steps]
        return max([header, *shown]) + padding(0) + (0 if column.type == "text" else SPACE_AROUND_NUMBERS)

    @property
    def steps(self) -> list[Column]:
        return self.document.totals.columns if self.document.totals else []

    @cached_property
    def amount_column(self) -> Column:
        numbers = {f"{self.items.name}.{column.name}": column for column in self.columns if column.holds_numbers}
        added_up = [numbers[name] for step in self.steps for name in referenced_paths(step.expression) if name in numbers]
        return next(iter([*added_up, *reversed(numbers.values())]), self.columns[-1])

    def index_of(self, column: Column) -> int:
        return self.first_item_column + self.columns.index(column)

    @property
    def amount_index(self) -> int:
        return self.index_of(self.amount_column)

    @cached_property
    def given_steps(self) -> dict[str, str]:
        return {step.name: step.expression.name for step in self.steps[:-1] if isinstance(step.expression, Path) and step.expression.name in self.assumptions.entries}

    @cached_property
    def rates(self) -> dict[str, str]:
        rates: dict[str, str] = {}
        for step in self.steps:
            percents = [name for name in dict.fromkeys(referenced_paths(step.expression)) if name in self.assumptions.entries and self.assumptions.unit(name).type == "percent"]
            if len(percents) == 1 and percents[0] not in rates.values() and self.amount_index > 2:
                rates[step.name] = percents[0]
        return rates

    @cached_property
    def rates_without_a_step(self) -> list[str]:
        beside_a_step = {*self.rates.values(), *self.given_steps.values()}
        return [name for name in self.assumptions.names if name in self.reads.assumptions | self.reads.read_nowhere and name not in beside_a_step and self.assumptions.value(name) is not None]

    @cached_property
    def printed_rates(self) -> list[str]:
        return [name for name in self.rates_without_a_step if not self.gives_already(name)]

    @cached_property
    def rates_off_the_page(self) -> list[str]:
        return [name for name in self.rates_without_a_step if name in self.reads.assumptions and name not in self.printed_rates]

    @cached_property
    def rates_left_out(self) -> list[str]:
        return [name for name in self.rates_without_a_step if name not in self.printed_rates and name not in self.rates_off_the_page]

    @cached_property
    def values_given(self) -> set[tuple[Decimal, Unit | None]]:
        steps = {(abs(exact_number(value)), step.unit) for step, value in zip(self.steps, self.document.totals.rows[0]) if step.holds_numbers and value is not None} if self.steps else set()
        texts = [*self.notes, *(entry["value"] for entry in self.document.entry.get("facts") or [] if isinstance(entry.get("value"), str))]
        return steps.union(*map(figures_in, texts))

    def gives_already(self, name: str) -> bool:
        unit = self.assumptions.unit(name).without_rate
        return name in names_in_facts(self.document, self.names) or (abs(self.assumptions.value(name)), unit if unit.currency or unit.type == "percent" else None) in self.values_given

    @property
    def last_written_row(self) -> int:
        return max([self.last_row, *self.rows_off_the_page])

    @cached_property
    def rate_spans(self) -> list[tuple[int, int]]:
        needed = [text_characters(f"{name} {self.assumptions.shown(name)}") + padding(0) for name in (*self.printed_rates, *self.rates_off_the_page)]

        def spans(across: int) -> list[tuple[int, int]]:
            widest = [max(needed[column::across]) for column in range(across)]
            found = leading_spans(widest, self.widths)
            return found if all(sum(self.widths[first:last + 1]) >= wanted for wanted, (first, last) in zip(widest, found)) else []

        return next((found for across in range(min(len(needed), len(self.widths)), 1, -1) if (found := spans(across))), [(0, len(self.widths) - 1)])

    def rate_place(self, name: str) -> tuple[int, tuple[int, int]]:
        names, rows = (self.printed_rates, self.rate_rows) if name in self.printed_rates else (self.rates_off_the_page, self.rows_off_the_page)
        line, column = divmod(names.index(name), len(self.rate_spans))
        return rows[line], self.rate_spans[column]

    def lines_of_rates(self, names: list[str]) -> int:
        return -(-len(names) // len(self.rate_spans)) if names else 0

    def lay_out(self) -> None:
        self.header_row = self.facts_end + 1
        self.heading_rows, self.line_rows, self.subtotal_rows, row = {}, {}, {}, self.header_row
        for member, positions in self.groups:
            if member is not None:
                row += 1
                self.heading_rows[member] = row
            for position in positions:
                row += 1
                self.line_rows[position] = row
            if member is not None and len(positions) > 1 and self.subtotalled:
                row += 1
                self.subtotal_rows[member] = row
        self.step_rows = {step.name: row + 1 + offset for offset, step in enumerate(self.steps, start=1)}
        row = max([row, *self.step_rows.values()])
        self.table_rows = {}
        for table in self.document.tables:
            self.table_rows[table.name] = row + 1 + ROWS_BETWEEN_PARTS
            row = self.table_rows[table.name] + 1 + table.row_count
        rate_lines = self.lines_of_rates(self.printed_rates)
        terms = [row + 1 + ROWS_BETWEEN_PARTS + index for index in range(rate_lines + len(self.notes))]
        self.rate_rows, self.note_rows = terms[:rate_lines], terms[rate_lines:]
        self.last_row = max([row, *terms])
        self.rows_off_the_page = [self.last_row + 1 + ROWS_OFF_THE_PAGE + index for index in range(self.lines_of_rates(self.rates_off_the_page))]

    @cached_property
    def groups(self) -> list[tuple[object, list[int]]]:
        if self.items.heading_column is None:
            return [(None, list(range(self.items.row_count)))]
        index = self.items.index(self.items.heading_column)
        return [(member, list(positions)) for member, positions in groupby(range(len(self.items.rows)), key=lambda position: self.items.rows[position][index])]

    @cached_property
    def subtotalled(self) -> list[Column]:
        return [column for column in self.columns if column.holds_numbers and column.adds_up and (column.type == "amount" or column.unit.name)]

    @property
    def notes(self) -> list[str]:
        return self.document.entry.get("notes") or []

    @cached_property
    def fact_spans(self) -> list[tuple[int, int]]:
        facts = self.facts_reading(dict(self.typed_facts.values()))
        across = min(len(facts), FACTS_ACROSS if len(self.widths) > NARROW_TABLE_COLUMNS else FACTS_ACROSS_A_NARROW_TABLE, len(self.widths))
        needed = [max(max(text_characters(fact.name), text_characters(fact.shown)) for fact in facts[column::across]) + padding(0) for column in range(across)]
        return spans_fitting(needed, self.widths)

    @property
    def facts_end(self) -> int:
        count = len(self.document.entry.get("facts") or [])
        if not count:
            return FIRST_FACT_ROW - 1
        lines = -(-count // len(self.fact_spans))
        return FIRST_FACT_ROW + 2 * lines

    def table_spans(self, table: SourceTable) -> list[tuple[int, int]]:
        needed = [max([text_characters(table.header(column)), *(text_characters(self.shown_cell(table, position, column)) for position in range(len(table.rows)))]) + padding(0) for column in table.columns]
        return [(first + 1, last + 1) for first, last in spans_fitting(needed, self.widths)]

    def settle_places(self) -> None:
        letters = {column.name: get_column_letter(self.index_of(column)) for column in self.columns}
        if self.items.heading_column is None:
            self.items.place = ListPlace(self.sheet, letters, self.header_row + 1)
        else:
            headings = tuple(self.heading_rows.get(member, self.line_rows[position]) for member, positions in self.groups for position in positions)
            self.items.place = GroupedPlace(self.sheet, letters, tuple(self.line_rows[position] for position in range(len(self.items.rows))), headings)
        if self.document.totals:
            self.document.totals.place = FiguresPlace(self.sheet, get_column_letter(self.amount_index), self.step_rows)
        for table in self.document.tables:
            table.place = ListPlace(self.sheet, {column.name: get_column_letter(first) for column, (first, _) in zip(table.columns, self.table_spans(table))}, self.table_rows[table.name] + 2)
        for step, name in self.rates.items():
            self.assumptions.stand_on_a_page(name, self.sheet, get_column_letter(self.amount_index - 1), self.step_rows[step])
        for step, name in self.given_steps.items():
            self.assumptions.stand_on_a_page(name, self.sheet, get_column_letter(self.amount_index), self.step_rows[step])
        self.assumptions.leave_out(self.rates_left_out)
        for name in (*self.printed_rates, *self.rates_off_the_page):
            row, (first, _) = self.rate_place(name)
            self.assumptions.stand_on_a_page(name, self.sheet, get_column_letter(first + 1), row)

    def content_of(self, name: str) -> object:
        entry = self.assumptions.entries[name]
        return self.assumptions.content(name) if entry.sheet == self.sheet else f"={entry.address}"

    @property
    def typed_cells(self) -> list[dict]:
        tables = [(table, {column.name: self.index_of(column) for column in self.columns} if table is self.items else {column.name: first for column, (first, _) in zip(table.columns, self.table_spans(table))}) for table in (self.items, *self.document.tables)]
        columns = [{"name": column.name, "cells": self.typed_ranges(table, get_column_letter(letters[column.name]))} for table, letters in tables for column in table.typed_columns if column.name in letters and column.name in self.reads.columns.get(table.name, ())]
        own = [self.assumptions.entries[name] for name in (*self.rates.values(), *self.given_steps.values(), *self.printed_rates, *self.rates_off_the_page) if name not in self.reads.read_nowhere]
        return columns + [{"name": entry.name, "cells": [f"{entry.letter}{entry.row}"]} for entry in own if entry.sheet == self.sheet]

    def typed_ranges(self, table: SourceTable, letter: str) -> list[str]:
        rows = sorted(self.line_rows.values()) if table is self.items else [self.table_rows[table.name] + 2 + position for position in range(table.row_count)]
        runs = [[row for _, row in run] for _, run in groupby(enumerate(rows), key=lambda place: place[1] - place[0])]
        return [f"{letter}{run[0]}" if len(run) == 1 else f"{letter}{run[0]}:{letter}{run[-1]}" for run in runs]

    def fact(self, entry: dict, location: str, typed: dict[str, Operand]) -> Fact:
        value = typed_value(entry)
        self.refuse_typed_total(value, entry, location)
        if not isinstance(value, str):
            shown_as = moment_format(value)
            return Fact(entry["name"], value, "" if value is None else displayed(value, shown_as.code if shown_as else "General").text, shown_as.code if shown_as else None, False)
        reader = SentenceReader(self.names, self.language, location, document=self.document.title, facts=typed)
        only_slot = SLOT.fullmatch(value)
        if only_slot and (operand := reader.read(reader.parsed(only_slot.group(1)))).number_format is not None:
            number_format = operand.number_format.code
            return Fact(entry["name"], f"={operand.text}", "" if operand.value is None else displayed(float(operand.value), number_format).text, number_format, operand.unit.type not in MOMENT_TYPES)
        if SLOT.search(value):
            sentence = reader.sentence(value)
            return Fact(entry["name"], sentence.formula, sentence.shown, None, True)
        return Fact(entry["name"], value, value, None, False)

    def refuse_typed_total(self, value: object, entry: dict, location: str) -> None:
        typed = typed_figure(value)
        same = next((step.name for step, figure in zip(self.steps, self.document.totals.rows[0]) if figure == typed), None) if typed and self.steps else None
        if same is not None:
            raise invalid(f"{location}: {entry['value']!r} types the figure {same!r}, where it goes stale when a line changes", location, f"write it as {{{same}}}")

    def number_format(self, table: SourceTable, position: int, column: Column) -> NumberFormat:
        shown_as = table.cell_format(position, column)
        shown_as = replace(shown_as if table.has_mixed_units(column) else shown_as.bare, nothing=NOTHING_IN_WORDS)
        return marked_partial(shown_as) if (position, column.name) in table.partial else shown_as

    def total_format(self, step: Column) -> NumberFormat:
        totals = self.document.totals
        decimals = max(totals.decimals(step, step.unit), self.items.decimals(self.amount_column, step.unit) if self.amount_column.unit == step.unit else 0)
        if step is self.steps[-1]:
            return labelled_format(step.unit, decimals, self.language)
        return replace(labelled_format(step.unit, decimals, self.language).bare, suffix="" if step.unit == self.amount_column.unit else labelled_format(step.unit, decimals, self.language).suffix, nothing=NOTHING_IN_WORDS)

    def shown_cell(self, table: SourceTable, position: int, column: Column) -> str:
        value = table.value(position, column.name)
        if value is None:
            return ""
        shown_as = self.number_format(table, position, column) if column.holds_numbers else moment_format(value)
        return displayed(value, shown_as.code if shown_as else "General").text

    def shown_total(self, step: Column) -> str:
        value = self.document.totals.rows[0][self.document.totals.index(step.name)]
        return "" if value is None else displayed(value, self.total_format(step).code).text if step.holds_numbers else str(value)

    def blocks(self) -> list[Block]:
        return [*self.title_blocks(), *self.fact_blocks(), *self.header_blocks(), *self.line_blocks(), *self.group_blocks(), *self.total_blocks(), *self.further_blocks(), *self.rate_blocks(), *self.note_blocks()]

    def title_blocks(self) -> Iterator[Block]:
        title, sender = self.document.title, self.document.entry.get("from")
        title_end = self.title_end(title, sender) if sender else self.last_column
        yield Block(1, 1, title_end, title, styles.DOCUMENT_TITLE, shown=title, wraps=True)
        if title_end < self.last_column:
            yield Block(1, title_end + 1, self.last_column, sender, styles.DOCUMENT_SENDER, "right", shown=sender, wraps=True)

    def title_end(self, title: str, sender: str) -> int:
        needed_by_title = text_characters(title) * TITLE_SHARE_OF_BODY + padding(0)
        needed_by_sender = max(map(text_characters, sender.splitlines())) * SENDER_SHARE_OF_BODY + padding(0)
        ends = range(1, self.last_column)
        beside_sender = max((end for end in ends if sum(self.widths[end:]) >= needed_by_sender), default=1)
        if sum(self.widths[:beside_sender]) >= needed_by_title:
            return beside_sender
        return next((end for end in ends if sum(self.widths[:end]) >= needed_by_title), max(ends, default=1))

    def fact_blocks(self) -> Iterator[Block]:
        for index, fact in enumerate(self.facts):
            line, column = divmod(index, len(self.fact_spans))
            first, last = self.fact_spans[column]
            style = styles.LEADING_FACT if fact.is_computed else styles.FACT
            yield Block(FIRST_FACT_ROW + 2 * line, first + 1, last + 1, fact.name, styles.FACT_NAME, shown=fact.name)
            yield Block(FIRST_FACT_ROW + 2 * line + 1, first + 1, last + 1, fact.content, style, number_format=fact.number_format, shown=fact.shown, wraps=True)

    def header_blocks(self) -> Iterator[Block]:
        if self.is_numbered:
            yield Block(self.header_row, 1, 1, NUMBER_WORDS[self.language], styles.DOCUMENT_HEADER, "center")
        for column in self.columns:
            yield self.head_block(self.header_row, self.index_of(column), self.index_of(column), self.items, column, styles.DOCUMENT_HEADER)

    def head_block(self, row: int, first: int, last: int, table: SourceTable, column: Column, style: str) -> Block:
        return Block(row, first, last, table.header(column), style, "right" if column.holds_numbers else "left", shown=table.header(column), wraps=True, indent=self.indent_of(table, column))

    def indent_of(self, table: SourceTable, column: Column) -> int:
        shown = self.columns if table is self.items else table.columns
        index = shown.index(column)
        return int(not column.holds_numbers and index > 0 and shown[index - 1].holds_numbers)

    def line_blocks(self) -> Iterator[Block]:
        for number, (position, row) in enumerate(sorted(self.line_rows.items(), key=lambda entry: entry[1]), start=1):
            if self.is_numbered:
                yield Block(row, 1, 1, number, styles.DETAIL, "center")
            for column in self.columns:
                yield self.cell_block(self.items, position, column, row, self.index_of(column), self.index_of(column))

    def cell_block(self, table: SourceTable, position: int, column: Column, row: int, first: int, last: int) -> Block:
        content, shown = table.content(position, column), self.shown_cell(table, position, column)
        if not column.holds_numbers:
            shown_as = table.moment_format(column)
            return Block(row, first, last, content, styles.LINE, number_format=shown_as.code if shown_as else None, shown=shown, wraps=True, indent=self.indent_of(table, column))
        return Block(row, first, last, content, styles.LINE, "right", self.number_format(table, position, column).code, shown)

    def group_blocks(self) -> Iterator[Block]:
        for member, positions in self.groups:
            if member is None:
                continue
            yield Block(self.heading_rows[member], 1, self.last_column, member, styles.GROUP, shown=str(member))
            if member in self.subtotal_rows:
                yield from self.subtotal_blocks(member, positions)

    def subtotal_blocks(self, member: object, positions: list[int]) -> Iterator[Block]:
        row, first_number = self.subtotal_rows[member], min(self.index_of(column) for column in self.subtotalled)
        label = SUBTOTAL_WORDS[self.language].format(group=member)
        if first_number > 1:
            yield Block(row, 1, first_number - 1, label, styles.DETAIL, "right", shown=label)
        for index in range(first_number, self.last_column + 1):
            column = self.columns[index - self.first_item_column]
            if column not in self.subtotalled:
                yield Block(row, index, index, None, styles.LINE)
                continue
            letter = get_column_letter(index)
            added = f"=SUBTOTAL({SUBTOTAL_CODES['SUM']},{letter}{self.line_rows[positions[0]]}:{letter}{self.line_rows[positions[-1]]})"
            yield Block(row, index, index, added, styles.SUBTOTAL, "right", replace(self.items.format(column, column.unit, self.items.decimals(column, column.unit)).bare, nothing=NOTHING_IN_WORDS).code)

    def total_blocks(self) -> Iterator[Block]:
        for step in self.steps:
            row, is_last = self.step_rows[step.name], step is self.steps[-1]
            style = styles.GRAND_TOTAL if is_last else styles.LINE
            rate = self.rates.get(step.name)
            label_end = self.amount_index - 1 - int(rate is not None)
            if label_end:
                yield Block(row, 1, label_end, step.name, style, "right", shown=step.name)
            if rate is not None:
                yield Block(row, self.amount_index - 1, self.amount_index - 1, self.content_of(rate), style, "right", self.assumptions.number_format(rate), self.assumptions.shown(rate))
            given = self.given_steps.get(step.name)
            content = self.content_of(given) if given else self.document.totals.content(0, step)
            yield Block(row, self.amount_index, self.amount_index, content, style, "right", self.total_format(step).code if step.holds_numbers else None, self.shown_total(step))
            yield from (Block(row, column, column, None, style) for column in range(self.amount_index + 1, self.last_column + 1))

    def further_blocks(self) -> Iterator[Block]:
        for table in self.document.tables:
            row, spans = self.table_rows[table.name], self.table_spans(table)
            yield Block(row, 1, self.last_column, table.name, styles.HEADING, shown=table.name)
            for column, (first, last) in zip(table.columns, spans):
                yield self.head_block(row + 1, first, last, table, column, styles.HEADER)
                yield from (self.cell_block(table, position, column, row + 2 + position, first, last) for position in range(table.row_count))

    def rate_blocks(self) -> Iterator[Block]:
        for name in (*self.printed_rates, *self.rates_off_the_page):
            row, (first, last) = self.rate_place(name)
            yield Block(row, first + 1, last + 1, self.content_of(name), styles.NOTE, number_format=labelled_code(name, self.assumptions.number_format(name)), shown=f"{name} {self.assumptions.shown(name)}")

    def note_blocks(self) -> Iterator[Block]:
        return (Block(row, 1, self.last_column, note, styles.NOTE, shown=note, wraps=True) for row, note in zip(self.note_rows, self.notes))

    @property
    def blanks(self) -> list[dict]:
        return [{"field": f"{self.sheet}!{get_column_letter(block.first)}{block.row}", "label": fact.name} for block, fact in zip(self.fact_values, self.facts) if fact.content is None]

    @property
    def fact_values(self) -> list[Block]:
        return [block for block in self.fact_blocks() if block.style != styles.FACT_NAME]

    @property
    def fits_one_page(self) -> bool:
        return sum(self.heights().values()) * PIXELS_PER_POINT <= self.height_pixels

    @property
    def plan(self) -> PagePlan:
        heights = {row: points * PIXELS_PER_POINT for row, points in self.heights().items()}
        return page_plan(sum(map(column_pixels, self.widths)), self.unbroken_rows, heights, heights[self.header_row], (self.shape,))

    def breaks_its_lines(self, plan: PagePlan) -> bool:
        last_line = max(row for rows in (self.line_rows, self.subtotal_rows, self.step_rows) for row in rows.values())
        starts = [*plan.pages.starts, *(row for first, last in plan.pages.broken for row in range(first + 1, last + 1))]
        return any(self.header_row < row <= last_line for row in starts)

    @property
    def unbroken_rows(self) -> list[tuple[int, int]]:
        last_of_groups = [self.subtotal_rows.get(member, self.line_rows[positions[-1]]) for member, positions in self.groups if positions]
        ends = [*last_of_groups, *list(self.step_rows.values())[-1:], *(row + 1 + table.row_count for row, table in zip(self.table_rows.values(), self.document.tables)), *self.note_rows[-1:]]
        return [(first + 1, last) for first, last in zip([0, *ends], ends)]

    def heights(self) -> dict[int, float]:
        heights = dict.fromkeys(range(1, self.last_row + 1), SPACE_POINTS)
        printed = sorted((block for block in self.blocks() if block.row <= self.last_row), key=lambda block: block.row)
        for row, blocks in groupby(printed, key=lambda block: block.row):
            heights[row] = max(block.height(self.widths) for block in blocks)
        return heights
