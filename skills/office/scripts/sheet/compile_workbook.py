from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cached_property, partial
from itertools import takewhile
import json
import os
from pathlib import Path as FilePath
import re

from core.excel_limits import fitting_sheet_name
from core.office_result import Issue
from core.office_schema import require_valid
from core.text_script import has_hangul
from sheet.cell_room import column_pixels
from sheet.declared.across import along_its_heads, declared_tables
from sheet.declared.assumptions import Assumption, Assumptions, compiled_assumptions
from sheet.declared.calculated_tables import Calculation
from sheet.declared.cases import with_cases
from sheet.declared.declared_names import DeclaredNames
from sheet.declared.labels import refuse_code_names
from sheet.declared.grid_views import GridView, PlanView
from sheet.declared.layout import Part, ViewSheet, view_sheets
from sheet.declared.document_page import DocumentPage, DocumentReads, names_in_facts
from sheet.declared.documents import Document, declared_document
from sheet.declared.member_order import is_calendar
from sheet.declared.opening import INPUT_SHEETS, free_name, inputs_place, legend, opening_of, views_elsewhere
from sheet.declared.page_plan import Reading, reading
from sheet.declared.placed import ROWS_BETWEEN_PARTS, Placed, Spot
from sheet.declared.places import FIRST_ROW, Place
from sheet.declared.plots import ChartSpot, Mark, PlacedChart, Point, Series, charts_beside, placed_chart
from sheet.declared.record_views import FiguresView, RecordView, shows_each_record, summary_of
from sheet.declared.schedules import ScheduleContext
from sheet.declared.ranked_views import RankedView, with_order_columns
from sheet.declared.sentences import SentenceReader, sentences_of, with_flat_slots
from sheet.declared.source_tables import SourceTable, distinct, exact_number, invalid, table_shown_by
from sheet.declared.typed_counts import refuse_columns_that_run_across, typed_counts
from sheet.declared.typed_twice import input_raised_by, refuse_retyped_records, typed_sums
from sheet.declared.units import given_decimals, number_format
from sheet.declared.view_marks import RateMark, rate_mark, table_marks
from sheet.declared.view_questions import question_of, read_from_its_sums, told_together
from sheet.declared.views import ViewContext
from sheet.workbook_declaration import HOLDS_NOTHING, WORKBOOK_DECLARATION


TABLE_EXTENSIONS = (".csv", ".tsv")
DATA_WORDS = {"ko": "자료", "en": "data"}
ANSWERS = ("documents", "views", "schedules")
DOCUMENT_SCALES = (0.92, 0.86, 0.8, 0.75)
MOST_ROWS_ABOVE_A_CHART = 32
MOST_TINTED_ROWS = 40
FEW_COMPARED = 3
TURNED_AWAY = ("add", "ranked", "bars")
MOST_INPUTS_LEFT_ON_A_PAGE = 2


@dataclass(eq=False)
class Entry:
    declared: dict
    location: str
    is_schedule: bool = False
    holds: SourceTable | None = None
    other_titles: tuple[str, ...] = ()

    @property
    def title(self) -> str:
        return self.declared["title"]

    @property
    def titles(self) -> tuple[str, ...]:
        return (self.title, *self.other_titles)


class Compiler:
    def __init__(self, declaration: dict):
        refuse_code_names(declaration)
        self.declaration = declaration = with_cases(with_flat_slots(declaration))
        self.language = declaration.get("language") or ("ko" if has_hangul(json.dumps(declaration, ensure_ascii=False)) else "en")
        self.declaration = declaration = with_order_columns(declaration, self.language)
        tables = declared_tables(declaration.get("tables") or [], self.language)
        documents = [declared_document(entry, f"declaration.documents[{index}]", self.language) for index, entry in enumerate(with_notes_of_the_whole(declaration))]
        every_table = [*tables, *(table for document in documents for table in document.every_table)]
        self.require_distinct_tables(every_table)
        refuse_retyped_records(every_table)
        refuse_columns_that_run_across(tables)
        self.require_an_answer(tables)
        self.assumptions: Assumptions = compiled_assumptions(declaration.get("assumptions") or [], self.language, "declaration.assumptions", INPUT_SHEETS[self.language], FIRST_ROW)
        self.calculation = Calculation(every_table, self.assumptions)
        calculated = self.calculation.calculated()
        self.tables, self.computed_from, self.singles_behind = calculated.tables, calculated.read_columns, calculated.singles_behind
        self.names = DeclaredNames(tuple(self.tables), self.assumptions)
        self.documents = [document.with_calculated({table.name: table for table in self.tables}) for document in documents]
        self.issues: list[Issue] = []
        views = self.declared_views()
        self.rate_marks = self.carried_marks(views)
        self.entries = self.declared_entries([self.on_the_side_it_reads(entry) for entry in views])
        for table in self.listed_tables:
            table.set_working_columns_last(self.working_columns(table))
        self.table_marks: dict[str, list[Mark]] = {}
        self.pages: list[DocumentPage] = []
        self.sheets: list[ViewSheet] = []
        self.views: list[Placed] = []
        self.charts: list[PlacedChart] = []
        self.chart_blocks: list[tuple[str, str]] = []
        self.blanks: list[dict] = []

    def compile(self) -> None:
        self.require_known_charts([title for entry in self.entries for title in entry.titles])
        taken = {INPUT_SHEETS[self.language].casefold()}
        self.set_documents(taken)
        self.opening = opening_of(self.entries, self.declaration.get("title"), len(self.assumptions.listed), bool(self.pages) or self.opening_table is not None, bool(self.entries and self.entries[0].holds and self.entries[0].holds.spread), taken)
        self.assumptions.list_from(*inputs_place(self.opening, self.language))
        self.sheets = view_sheets(self.parts(), self.opening, taken, self.assumptions.fitted_cells, len(self.first_notes) + int(len(self.entries) > 1))
        self.place_views()
        self.name_table_sheets(taken)
        self.calculation.write_placed_formulas()
        self.issues.clear()
        self.place_views()
        self.views = [placed for sheet in self.sheets for placed in sheet.placed]
        self.table_marks = {table.name: table_marks(table, self.rate_marks, self.names) for table in self.listed_tables}
        self.report_unread_inputs()
        self.issues += [*typed_sums(self.tables, self.assumptions), *typed_counts(self.tables)]
        self.charts = [chart for sheet in self.sheets for part, placed in zip(sheet.parts, sheet.placed) for chart in charts_of_view(placed, part.charts, sheet.last_column)]
        self.blanks = [*self.assumptions.blanks, *(blank for page in self.pages for blank in page.blanks), *(blank for table in self.tables for blank in table.cells_without_a_value), *self.calculation.missed_values()]

    def working_columns(self, table: SourceTable) -> frozenset[str]:
        declared = [entry.declared for entry in self.entries if not entry.is_schedule and self.table_for(entry.declared, entry.location) is table]
        restated = self.calculation.restated_for_others(table.name)
        added_up = {name for view in declared for name in [view.get("measure"), *(view.get("measures") or [])]} | {name for owner, name in self.computed_from if owner == table.name}
        orders = {view["ranked"] for view in declared if view.get("ranked")}
        return frozenset(self.calculation.tallies_in(table.name) & added_up | restated | orders) if table is not self.opening_table else frozenset()

    def carried_marks(self, views: list[Entry]) -> list[RateMark]:
        found = {}
        for entry in views:
            table = self.table_for(entry.declared, entry.location)
            added = [added["name"] for added in entry.declared.get("add") or []] + [column.name for beneath in self.tables if beneath.under == table.name for column in beneath.columns]
            for index, declared in enumerate(entry.declared.get("marks") or []):
                rate = rate_mark(declared, f"{entry.location}.marks[{index}].when", table, added, self.names)
                if rate is not None:
                    found.setdefault((rate.column.name, declared["when"]), rate)
        return list(found.values())

    def set_documents(self, taken: set[str]) -> None:
        for document in self.documents:
            sheet = free_name(document.title, taken)
            taken.add(sheet.casefold())
            page = document_page(document, sheet, self.names, self.reads_of(document), self.language)
            page.settle_places()
            self.pages.append(page)

    def reads_of(self, document: Document) -> DocumentReads:
        behind = [self.singles_behind.get((table.name, column.name), frozenset()) for table in document.every_table for column in table.columns]
        return DocumentReads({table.name: self.input_columns(table) for table in document.every_table}, set().union(*behind) | names_in_facts(document, self.names) & {*self.assumptions.names}, self.read_nowhere if document is self.documents[0] and not self.entries else frozenset())

    @cached_property
    def read_nowhere(self) -> frozenset[str]:
        unread = {entry.name for entry in self.unread_inputs}
        return frozenset(unread) if len(unread) <= MOST_INPUTS_LEFT_ON_A_PAGE else frozenset()

    def place_views(self) -> None:
        for sheet in self.sheets:
            sheet.settle_columns([part.compile(spot) for part, spot in zip(sheet.parts, sheet.spots)])
            for part, placed in zip(sheet.parts, sheet.placed):
                if part.entry.holds is not None:
                    part.entry.holds.place = placed.table_place
                    self.set_place_beneath(part.entry.holds, placed.beneath_place)

    def set_place_beneath(self, above: SourceTable, place: Place | None) -> None:
        for table in (table for table in self.tables if table.under == above.name and place is not None):
            table.place = place

    def name_table_sheets(self, taken: set[str]) -> None:
        for table in self.listed_tables:
            notes_above = len(self.notes_of_the_whole) if table is self.opening_table else 0
            table.place = replace(table.place, sheet=table_sheet_name(table.name, self.language, taken), first_row=FIRST_ROW + notes_above)
            taken.add(table.sheet.casefold())

    @property
    def held_tables(self) -> list[SourceTable]:
        held = {entry.holds.name for entry in self.entries if entry.holds is not None}
        return [table for table in self.tables if table.name in held]

    @property
    def listed_tables(self) -> list[SourceTable]:
        held = self.held_tables
        return [table for table in self.tables if table.stands_alone and table not in held]

    def declared_entries(self, views: list[Entry]) -> list[Entry]:
        schedules = [Entry(entry, f"declaration.schedules[{index}]", is_schedule=True) for index, entry in enumerate(self.declaration.get("schedules") or [])]
        held: set[str] = set()
        for entry in views:
            table = self.table_for(entry.declared, entry.location)
            self.require_known_members(table, entry)
            if table.name not in held and is_the_table_itself(table, entry.declared):
                entry.holds = table
                held.add(table.name)
        named = {self.table_for(entry.declared, entry.location).name for entry in views}
        unnamed = [table for table in self.tables if table.stands_alone and table.name not in named | held]
        grids = [Entry({"title": table.name, "table": table.name, "rows": list(table.identifying_dimensions)}, table.location, holds=table) for table in self.tables if table.spread is not None and table.name not in held]
        opens_with_a_grid = bool(grids) and grids[0].holds is self.tables[0]
        entries = [*grids, *views, *schedules] if opens_with_a_grid else [*views[:1], *grids, *views[1:], *schedules]
        unnamed = [table for table in unnamed if table.spread is None]
        summaries = [Entry(declared, table.location, holds=table) for table in unnamed if table.name in self.calculation.gathering_tables and (declared := summary_of(table)) is not None]
        summed = [entry.holds.name for entry in summaries]
        figures = [Entry({"title": table.name, "table": table.name}, table.location, holds=table) for table in unnamed if table.holds_single_figures and table.name not in summed]
        return [*entries[:1], *figures, *entries[1:], *summaries] if entries or self.documents or len(self.tables) > 1 else []

    def declared_views(self) -> list[Entry]:
        gathering, asked = [table for table in self.tables if table.name in self.calculation.gathering_tables], {}
        for index, declared in enumerate(self.declaration.get("views") or []):
            location = f"declaration.views[{index}]"
            table = self.table_for(declared, location)
            view = read_from_its_sums(as_a_list(along_its_heads(declared, table, location), table), table, gathering)
            question = question_of(view, self.table_for(view, location), gathering)
            if question in asked:
                asked[question] = replace(asked[question], declared=told_together(asked[question].declared, view), other_titles=(*asked[question].other_titles, view["title"]))
            else:
                asked[question] = Entry(view, location)
        return list(asked.values())

    def on_the_side_it_reads(self, entry: Entry) -> Entry:
        table = self.table_for(entry.declared, entry.location)
        turned = turned_view(entry.declared, table)
        if turned is None:
            return entry
        as_declared = self.reading_of(entry, table)
        if as_declared.is_at_ease:
            return entry
        other = replace(entry, declared=turned)
        return other if self.reading_of(other, table) < as_declared else entry

    def reading_of(self, entry: Entry, table: SourceTable) -> Reading:
        held = replace(entry, holds=table if is_the_table_itself(table, entry.declared) else None)
        placed = self.written_view(held, Spot(sentence_count=len(entry.declared.get("says") or []))).placed
        return reading([column_pixels(placed.widths[column]) for column in sorted(placed.widths)], placed.label_count, runs_along_time(entry.declared, table))

    def parts(self) -> list[Part]:
        drawn, parts = set(), []
        for entry in self.entries:
            charts = self.charts_of([title for title in entry.titles if title not in drawn])
            drawn |= set(entry.titles)
            parts.append(measured_part(entry, partial(self.compile_schedule if entry.is_schedule else self.compile_view, entry), charts))
        return parts

    def charts_of(self, titles: list[str]) -> tuple[tuple[str, dict], ...]:
        return tuple((f"declaration.charts[{index}]", chart) for index, chart in enumerate(self.declaration.get("charts") or []) if chart["view"] in titles)

    def compile_view(self, entry: Entry, spot: Spot) -> Placed:
        return self.explained(self.written_view(entry, spot), entry)

    def written_view(self, entry: Entry, spot: Spot) -> ViewContext:
        kind = PlanView if entry.declared.get("bars") else RankedView if entry.declared.get("ranked") else ViewContext if entry.holds is None else GridView if entry.holds.spread is not None else FiguresView if entry.holds.holds_single_figures and not self.is_matched_by_row(entry) else RecordView
        context = kind(self, entry.declared, entry.location, spot, has_group_row=False)
        if context.write().groups:
            context = kind(self, entry.declared, entry.location, spot, has_group_row=True)
            context.write()
        context.finish()
        return context

    def is_matched_by_row(self, entry: Entry) -> bool:
        return entry.holds.name in self.calculation.gathering_tables and shows_each_record(entry.holds, entry.declared)

    def compile_schedule(self, entry: Entry, spot: Spot) -> Placed:
        return self.explained(ScheduleContext(self, entry.declared, entry.location, spot), entry)

    def explained(self, context, entry: Entry) -> Placed:
        placed = context.placed
        placed.limit_named = self.limit_named
        placed.sentences = sentences_of(entry.declared.get("says") or [], SentenceReader(self.names, self.language, f"{entry.location}.says", context.spoken(), issues=self.issues, beneath=context.spoken_beneath()))
        placed.closing_rows = [placed.spot.closing_row + index for index in range(len(self.first_notes))] if placed.spot.closing_row else []
        placed.note_rows += placed.closing_rows
        for row, note in zip(placed.closing_rows, self.first_notes):
            placed.put(row, placed.first_column, note)
        return placed

    @cached_property
    def opening_table(self) -> SourceTable | None:
        if any(self.declaration.get(name) for name in ANSWERS) or any(table.spread for table in self.tables):
            return None
        return min(self.tables, key=lambda table: (not table.blank_rows, table.name in self.calculation.gathering_tables))

    def limit_named(self, name: str) -> Series | None:
        label = '"' + name.replace('"', '""') + '"'
        if self.names.is_single(name):
            value, unit = self.names.value(name), self.names.unit(name)
            return Series(name, label, [Point(self.names.address(name), value, number_format(unit, given_decimals(unit, [value] if value is not None else [])))], unit, is_limit=True)
        table, column = next(iter(self.names.single_figures.get(name, [])), (None, None))
        if column is None or not column.holds_numbers:
            return None
        value = table.value(0, name)
        return Series(name, label, [Point(table.fixed_cell(name, 0), None if value is None else exact_number(value), table.cell_format(0, column))], column.unit, is_limit=True)

    @property
    def notes_of_the_whole(self) -> list[str]:
        return self.declaration.get("notes") or []

    @property
    def first_notes(self) -> list[str]:
        told = legend(self.language, self.tinted_sheets, is_beside_inputs=any(self.input_columns(table) and table.sheet == self.opening.sheet for table in self.tables))
        elsewhere = [part.title for sheet in self.sheets[1:] for part in sheet.parts]
        return [*views_elsewhere(self.language, elsewhere), *(self.notes_of_the_whole if self.opening_table is None else []), *([told] if told and not self.opening.has_inputs else [])]

    @property
    def input_sheets(self) -> list[str]:
        return [self.assumptions.sheet] if self.assumptions.listed and not self.opening.has_inputs else []

    @property
    def tinted_sheets(self) -> list[str]:
        return distinct([*self.input_sheets, *(table.sheet for table in self.tables if self.input_columns(table) and table.stands_alone and table.sheet != self.opening.sheet)])

    def input_columns(self, table: SourceTable) -> set[str]:
        if table.is_attached or table.row_count > MOST_TINTED_ROWS:
            return set()
        spread = table.spread.columns if table.spread is not None else ()
        return {column.name for column in table.typed_columns if column.holds_numbers and column.name not in spread and (table.name, column.name) in self.computed_from}

    def require_known_members(self, table: SourceTable, entry: Entry) -> None:
        if not table.blank_rows:
            return
        rows, across = entry.declared.get("rows") or [], entry.declared.get("columns")
        listings = {name: self.listing_of(table, name) for name in [*rows, *([across] if across else [])]}
        open_name = next((name for name, listing in listings.items() if listing is None or listing.blank_rows), rows[1] if len(rows) > 1 else None)
        if open_name is not None or not listings:
            raise invalid(
                f"{entry.location}: {table.name} is still being filled in, and what nobody has written yet would have no row in this view", f"{entry.location}.rows",
                f"leave the view out and give {open_name or 'what it groups by'} a table of its own, listing every value or with blankRows, and a column such as sum({table.name}.Amount); {table.name} needs no view either",
            )

    def listing_of(self, table: SourceTable, name: str) -> SourceTable | None:
        listing = self.calculation.listings.get((table.name, name))
        return next((other for other in self.tables if other.name == listing), None)

    def members_to_come(self, table: SourceTable) -> dict[str, list]:
        listings = {column.name: self.listing_of(table, column.name) for column in table.columns} if table.blank_rows else {}
        return {name: [member for member in listing.members(name) if member is not None] for name, listing in listings.items() if listing is not None}

    @property
    def unread_inputs(self) -> list[Assumption]:
        return [entry for entry in self.assumptions.entries.values() if entry.expression is None and entry.value is not None and not self.is_read(entry.name)]

    def report_unread_inputs(self) -> None:
        for entry in self.unread_inputs:
            changed = input_raised_by(entry, self.assumptions, [case["name"] for case in self.declaration.get("scenarios") or []])
            advice = f'in scenarios write "set": {{"{changed}": "{changed} * (1 + {entry.name})"}}' if changed else f"read {entry.name} in the formula it belongs to, or leave it out of assumptions"
            place = "is left out, since the page gives its value" if entry.name in self.assumptions.left_out else "stands as a plain figure and no input"
            self.issues.append(HOLDS_NOTHING.issue(f"{entry.location}: nothing reads {entry.name!r}, so it {place}", entry.location, advice))

    def is_read(self, name: str) -> bool:
        following = self.assumptions.names_following(name)
        drawn = {series for chart in self.declaration.get("charts") or [] for series in chart.get("series") or []}
        return name in drawn or any(singles & following for singles in self.singles_behind.values()) or any(following & names_in_facts(document, self.names) for document in self.documents) or bool(self.titles_reading(name))

    def titles_reading(self, name: str) -> list[str]:
        read_as = self.assumptions.names_following(name)
        columns = {key for key, singles in self.singles_behind.items() if singles & read_as}
        tables = [table for table in self.tables if table.name in {owner for owner, _ in columns}]
        addresses = [*(self.assumptions.address(other) for other in read_as), *(table.range(column) for table in tables for column in (column for owner, column in columns if owner == table.name))]
        documents = [page.document.title for page in self.pages if any(table in tables for table in page.document.every_table)]
        held = [entry.title for entry in self.entries if entry.holds in tables]
        return documents + [placed.title for placed in self.views if placed.title in held or any(reads(placed, address) for address in addresses)]

    @cached_property
    def written_formulas(self) -> str:
        return "\n".join(content for placed in self.views for content in placed.cells.values() if isinstance(content, str) and content.startswith("="))

    def columns_read(self, table: SourceTable) -> set[str]:
        return {column.name for column in table.columns if (table.name, column.name) in self.computed_from or table.range(column.name) in self.written_formulas}

    def require_an_answer(self, tables: list[SourceTable]) -> None:
        answers = any(self.declaration.get(name) for name in ANSWERS) or any(table.blank_rows or table.spread is not None for table in tables)
        if not answers and len(tables) != 1:
            raise invalid(f"declaration: {len(tables)} tables and no view, schedule or document, so nothing answers the request", "declaration.views", "add a view with the columns the request asks for, a schedule, or a document")

    def require_distinct_tables(self, tables: list[SourceTable]) -> None:
        names = [table.name.casefold() for table in tables]
        shared = next((table for table in tables if names.count(table.name.casefold()) > 1), None)
        if shared is not None:
            raise invalid(f"{shared.location}: two tables are named {shared.name!r}", shared.location, "give each table a name of its own")

    def require_known_charts(self, titles: list[str]) -> None:
        for index, chart in enumerate(self.declaration.get("charts") or []):
            if chart["view"] not in titles:
                location = f"declaration.charts[{index}].view"
                raise invalid(f"{location}: no view titled {chart['view']!r}; the views are {', '.join(titles)}", location)

    def table_for(self, entry: dict, location: str) -> SourceTable:
        if not self.tables:
            raise invalid(f"{location}: a view reads a table and the declaration has none", location)
        if entry.get("table"):
            found = next((table for table in self.tables if table.name == entry["table"]), None)
            if found is None:
                raise invalid(f"{location}.table: no table {entry['table']!r}; the tables are {', '.join(table.name for table in self.tables)}", f"{location}.table")
            return found
        shown = table_shown_by(entry, {table.name: {column.name for column in table.columns} for table in self.tables})
        return next(table for table in self.tables if table.name == shown)


def as_a_list(view: dict, table: SourceTable) -> dict:
    if view.get("rows") or view.get("columns") or table.holds_single_figures or not table.dimensions:
        return view
    first, members = table.dimensions[0], table.members(table.dimensions[0].name)
    lists_records = bool(view.get("bars") or view.get("ranked")) or len(members) == 1 < len(table.rows)
    if not lists_records and (len(members) <= max(FEW_COMPARED, len(view.get("measures") or [])) or is_calendar(members)):
        return view
    rows = list(table.identifying_dimensions) if lists_records else [first.name]
    beside = [column.name for column in takewhile(lambda column: not column.holds_numbers, table.columns) if column.name not in rows]
    return view | {"rows": rows, "measures": distinct([*beside, *([view["measure"]] if view.get("measure") else []), *(view.get("measures") or [])])}


def is_the_table_itself(table: SourceTable, view: dict) -> bool:
    return table.stands_alone and not view.get("ranked") and (table.holds_single_figures or shows_each_record(table, view))


def turned_view(view: dict, table: SourceTable) -> dict | None:
    rows, across = view.get("rows") or [], view.get("columns") or across_by_default(view, table)
    if table.blank_rows or table.holds_single_figures or table.spread is not None or len(rows) > 1 or any(view.get(name) for name in TURNED_AWAY) or not (rows or across):
        return None
    if rows and across:
        return view | {"rows": [across], "columns": rows[0]}
    without_sides = {name: value for name, value in view.items() if name not in ("rows", "columns")}
    return without_sides | ({"columns": rows[0]} if rows else {"rows": [across]})


def across_by_default(view: dict, table: SourceTable) -> str | None:
    if view.get("rows") or table.holds_single_figures or not table.dimensions:
        return None
    return table.dimensions[0].name


def runs_along_time(view: dict, table: SourceTable) -> bool:
    across = view.get("columns") or across_by_default(view, table)
    return across is not None and table.named(across) is not None and is_calendar(table.members(across))


def with_notes_of_the_whole(declaration: dict) -> list[dict]:
    documents, notes = declaration.get("documents") or [], declaration.get("notes") or []
    if not documents or declaration.get("views") or declaration.get("schedules"):
        return documents
    return [documents[0] | {"notes": distinct([*(documents[0].get("notes") or []), *notes])}, *documents[1:]]


def reads(placed: Placed, address: str) -> bool:
    reference = re.compile(re.escape(address) + r"(?!\d)")
    written = [*placed.cells.values(), *(mark.formula for mark in placed.marks), *(sentence.formula for sentence in placed.sentences)]
    return any(isinstance(content, str) and content.startswith("=") and reference.search(content) for content in written)


def table_sheet_name(name: str, language: str, taken: set[str]) -> str:
    wanted = fitting_sheet_name(name)
    return wanted if wanted.casefold() not in taken else free_name(f"{name} {DATA_WORDS[language]}", taken)


def document_page(document: Document, sheet: str, names: DeclaredNames, reads: DocumentReads, language: str) -> DocumentPage:
    pages = (DocumentPage(document, sheet, names, reads, language, scale) for scale in DOCUMENT_SCALES)
    first = next(pages)
    return first if first.fits_one_page else next((page for page in pages if page.fits_one_page), first)


def measured_part(entry: Entry, compile_at: Callable[[Spot], Placed], charts: tuple[tuple[str, dict], ...]) -> Part:
    sentence_count = len(entry.declared.get("says") or [])
    measured = compile_at(Spot(sentence_count=sentence_count))
    drawn = charts_of_view(measured, charts, measured.last_column)
    last_row = max((chart.last_row for chart in drawn), default=measured.last_row)
    if not drawn or len(measured.body_rows) <= MOST_ROWS_ABOVE_A_CHART:
        return Part(entry, compile_at, measured, charts, last_row, sentence_count)

    def compile_under_charts(spot: Spot) -> Placed:
        return compile_at(replace(spot, rows_for_charts=last_row - measured.last_row))

    return Part(entry, compile_under_charts, compile_under_charts(Spot(sentence_count=sentence_count)), charts, last_row, sentence_count)


def charts_of_view(placed: Placed, charts: tuple[tuple[str, dict], ...], last_column: int) -> list[PlacedChart]:
    drawn, row, beside = [], placed.first_chart_row, charts_beside(placed.centimetres, len(charts))
    for first in range(0, len(charts), beside):
        shelf = charts[first:first + beside]
        drawn += [placed_chart(chart, placed.title, placed.plot(chart["type"]), placed.limit_named, placed.marks, ChartSpot(placed.sheet, row, placed.first_column, last_column, slot, len(shelf)), location) for slot, (location, chart) in enumerate(shelf)]
        row = max(chart.last_row for chart in drawn) + 1 + ROWS_BETWEEN_PARTS
    return drawn


def require_attached_tables_read(declaration: dict, attachments: tuple) -> None:
    attached = [attachment for attachment in attachments if FilePath(str(attachment.get("path", ""))).suffix.lower() in TABLE_EXTENSIONS]
    tables = tables_in(declaration)
    read_paths = [entry["csvPath"] for entry in tables.values() if entry.get("csvPath")]
    unread = [attachment for attachment in attached if not any(is_same_file(attachment["path"], read_path) for read_path in read_paths)]
    typed = next((location for location, entry in tables.items() if not entry.get("csvPath")), None)
    if not unread or typed is None:
        return
    location = f"declaration.{typed}.rows"
    raise invalid(f"{location}: the request attached {', '.join(attachment['path'] for attachment in unread)}; an attached table is read as it is, never typed", location, f'set "csvPath": "{unread[0]["path"]}" on that table in place of its rows')


def tables_in(declaration: dict) -> dict[str, dict]:
    tables = {f"tables[{index}]": entry for index, entry in enumerate(declaration.get("tables") or [])}
    for index, document in enumerate(declaration.get("documents") or []):
        tables[f"documents[{index}].items"] = document["items"]
        tables |= {f"documents[{index}].tables[{place}]": entry for place, entry in enumerate(document.get("tables") or [])}
    return tables


def is_same_file(first: str, second: str) -> bool:
    first_path, second_path = FilePath(first).expanduser(), FilePath(second).expanduser()
    if first_path.exists() and second_path.exists():
        return os.path.samefile(first_path, second_path)
    return first_path.resolve() == second_path.resolve()


def compile_declaration(declaration: object, attachments: tuple = ()) -> Compiler:
    require_valid(WORKBOOK_DECLARATION, declaration, "declaration")
    require_attached_tables_read(declaration, attachments)
    compiler = Compiler(declaration)
    compiler.compile()
    return compiler
