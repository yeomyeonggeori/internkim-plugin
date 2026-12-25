from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import cached_property, partial
import json
import os
from pathlib import Path as FilePath

from core.office_result import Issue
from core.office_schema import require_valid
from core.text_script import has_hangul
from sheet.declared.assumptions import Assumptions, compiled_assumptions
from sheet.declared.calculated_tables import Calculation
from sheet.declared.declared_names import DeclaredNames
from sheet.declared.layout import Part, ViewSheet, view_sheets
from sheet.declared.opening import inputs_place, legend, opening_of
from sheet.declared.placed import ROWS_BETWEEN_PARTS, Placed, Spot
from sheet.declared.plots import ChartSpot, PlacedChart, charts_beside, placed_chart
from sheet.declared.schedules import ScheduleContext
from sheet.declared.sentences import SentenceReader, sentences_of
from sheet.declared.source_tables import SourceTable, invalid, source_table
from sheet.declared.views import ViewContext
from sheet.workbook_declaration import WORKBOOK_DECLARATION


TABLE_EXTENSIONS = (".csv", ".tsv")
MOST_ROWS_ABOVE_A_CHART = 32
MOST_TINTED_ROWS = 40


class Compiler:
    def __init__(self, declaration: dict):
        self.declaration = declaration
        self.language = declaration.get("language") or ("ko" if has_hangul(json.dumps(declaration, ensure_ascii=False)) else "en")
        declared_tables = [source_table(entry, f"declaration.tables[{index}]", self.language) for index, entry in enumerate(declaration.get("tables") or [])]
        self.require_an_answer()
        self.opening = opening_of(declaration, self.language, [table.sheet for table in declared_tables])
        self.assumptions: Assumptions = compiled_assumptions(declaration.get("assumptions") or [], self.language, "declaration.assumptions", *inputs_place(self.opening, self.language))
        self.require_free_sheets(declared_tables)
        calculated = Calculation(declared_tables, self.assumptions).calculated()
        self.tables, self.computed_from, self.singles_behind = calculated.tables, calculated.read_columns, calculated.singles_behind
        self.names = DeclaredNames(tuple(self.tables), self.assumptions)
        self.sheets: list[ViewSheet] = []
        self.views: list[Placed] = []
        self.charts: list[PlacedChart] = []
        self.chart_blocks: list[tuple[str, str]] = []
        self.blanks: list[dict] = [*self.assumptions.blanks, *calculated.blanks]
        self.issues: list[Issue] = []

    def compile(self) -> None:
        self.require_known_charts([entry["title"] for entry in self.entries])
        self.sheets = view_sheets(self.parts(), self.opening, {*(table.sheet for table in self.tables), self.assumptions.sheet}, self.assumptions.fitted_cells)
        self.issues.clear()
        for sheet in self.sheets:
            sheet.settle_columns([part.compile(spot) for part, spot in zip(sheet.parts, sheet.spots)])
            self.views += sheet.placed
            for part, placed in zip(sheet.parts, sheet.placed):
                self.charts += charts_of_view(placed, part.charts, sheet.last_column)

    @property
    def entries(self) -> list[dict]:
        return [*(self.declaration.get("views") or []), *(self.declaration.get("schedules") or [])]

    def parts(self) -> list[Part]:
        drawn, parts = set(), []
        for entry, compile_at in self.compilers():
            charts = () if entry["title"] in drawn else self.charts_of(entry["title"])
            drawn.add(entry["title"])
            parts.append(measured_part(entry, compile_at, charts))
        return parts

    def compilers(self) -> list[tuple[dict, Callable[[Spot], Placed]]]:
        views = [(entry, partial(self.compile_view, entry, f"declaration.views[{index}]")) for index, entry in enumerate(self.declaration.get("views") or [])]
        schedules = [(entry, partial(self.compile_schedule, entry, f"declaration.schedules[{index}]")) for index, entry in enumerate(self.declaration.get("schedules") or [])]
        self.require_distinct_views()
        return views + schedules

    def charts_of(self, title: str) -> tuple[tuple[str, dict], ...]:
        return tuple((f"declaration.charts[{index}]", chart) for index, chart in enumerate(self.declaration.get("charts") or []) if chart["view"] == title)

    def compile_view(self, entry: dict, location: str, spot: Spot) -> Placed:
        context = ViewContext(self, entry, location, spot, has_group_row=False)
        if context.write().groups:
            context = ViewContext(self, entry, location, spot, has_group_row=True)
            context.write()
        context.finish()
        return self.explained(context, entry, location)

    def compile_schedule(self, entry: dict, location: str, spot: Spot) -> Placed:
        return self.explained(ScheduleContext(self, entry, location, spot), entry, location)

    def explained(self, context, entry: dict, location: str) -> Placed:
        placed = context.placed
        placed.sentences = sentences_of(entry.get("says") or [], SentenceReader(self.names, self.language, f"{location}.says", context.spoken()))
        for position, note in enumerate(self.first_notes if entry is self.entries[0] else []):
            row = placed.last_row + (1 if position else 1 + ROWS_BETWEEN_PARTS)
            placed.note_rows.append(row)
            placed.put(row, placed.first_column, note)
        return placed

    @property
    def is_one_table(self) -> bool:
        return not self.entries and len(self.tables) == 1

    @property
    def notes_under_the_table(self) -> list[str]:
        return self.declaration.get("notes") or []

    @cached_property
    def first_notes(self) -> list[str]:
        told = legend(self.language, self.tinted_sheets, is_beside_inputs=False)
        return [*(self.declaration.get("notes") or []), *([told] if told and not self.opening.has_inputs else [])]

    @property
    def input_sheets(self) -> list[str]:
        return [self.assumptions.sheet] if self.assumptions.entries and not self.opening.has_inputs else []

    @property
    def tinted_sheets(self) -> list[str]:
        return self.input_sheets + [table.sheet for table in self.tables if self.input_columns(table)]

    def input_columns(self, table: SourceTable) -> set[str]:
        if table.is_attached or len(table.rows) > MOST_TINTED_ROWS:
            return set()
        return {column.name for column in table.typed_columns if column.holds_numbers and (table.name, column.name) in self.computed_from}

    def addresses_behind(self, name: str) -> list[str]:
        columns = [key for key, singles in self.singles_behind.items() if name in singles]
        return [self.assumptions.address(name), *(next(table for table in self.tables if table.name == owner).range(column) for owner, column in columns)]

    @cached_property
    def written_formulas(self) -> str:
        return "\n".join(content for placed in self.views for content in placed.cells.values() if isinstance(content, str) and content.startswith("="))

    def columns_read(self, table: SourceTable) -> set[str]:
        return {column.name for column in table.columns if (table.name, column.name) in self.computed_from or table.range(column.name) in self.written_formulas}

    def require_an_answer(self) -> None:
        count = len(self.declaration.get("tables") or [])
        if not self.entries and count != 1:
            raise invalid(f"declaration: {count} tables and no view or schedule, so nothing answers the request", "declaration.views", "add a view with the columns the request asks for, or a schedule")

    def require_known_charts(self, titles: list[str]) -> None:
        for index, chart in enumerate(self.declaration.get("charts") or []):
            if chart["view"] not in titles:
                location = f"declaration.charts[{index}].view"
                raise invalid(f"{location}: no view titled {chart['view']!r}; the views are {', '.join(titles)}", location)

    def require_free_sheets(self, tables: list[SourceTable]) -> None:
        names = [name.casefold() for name in [*(table.sheet for table in tables), *self.input_sheets]]
        shared = next((table.name for table in tables if names.count(table.sheet.casefold()) > 1), None)
        if shared is not None:
            raise invalid(f"declaration.tables: two sheets would be named {shared!r}, and each table and the inputs take a sheet of their own", "declaration.tables", "give the table another name")

    def require_distinct_views(self) -> None:
        seen: dict[tuple, str] = {}
        for index, entry in enumerate(self.declaration.get("views") or []):
            shown = [entry["measure"]] if entry.get("measure") else entry.get("measures") or []
            key = (self.table_for(entry, f"declaration.views[{index}]").name, tuple(entry.get("rows") or []), entry.get("columns"), frozenset(shown))
            if key in seen:
                raise invalid(f"declaration.views[{index}]: it shows the same rows and measures as {seen[key]!r}", f"declaration.views[{index}]", "leave one of the two out; one view says it once")
            seen[key] = entry["title"]

    def table_for(self, entry: dict, location: str) -> SourceTable:
        if not self.tables:
            raise invalid(f"{location}: a view reads a table and the declaration has none", location)
        if entry.get("table"):
            found = next((table for table in self.tables if table.name == entry["table"]), None)
            if found is None:
                raise invalid(f"{location}.table: no table {entry['table']!r}; the tables are {', '.join(table.name for table in self.tables)}", f"{location}.table")
            return found
        dimensions = [*(entry.get("rows") or []), *([entry["columns"]] if entry.get("columns") else [])]
        measures = [*([entry["measure"]] if entry.get("measure") else []), *(entry.get("measures") or [])]
        having_rows = [table for table in self.tables if all(table.named(name) for name in dimensions)]
        return next((table for holds in (all, any) for table in having_rows if holds(table.named(name) for name in measures)), self.tables[0])


def measured_part(entry: dict, compile_at: Callable[[Spot], Placed], charts: tuple[tuple[str, dict], ...]) -> Part:
    sentence_count = len(entry.get("says") or [])
    measured = compile_at(Spot(sentence_count=sentence_count))
    drawn = charts_of_view(measured, charts, measured.last_column)
    last_row = max((chart.last_row for chart in drawn), default=measured.last_row)
    if not drawn or len(measured.body_rows) <= MOST_ROWS_ABOVE_A_CHART:
        return Part(entry["title"], compile_at, measured, charts, last_row, sentence_count)

    def compile_under_charts(spot: Spot) -> Placed:
        return compile_at(replace(spot, rows_for_charts=last_row - measured.last_row))

    return Part(entry["title"], compile_under_charts, compile_under_charts(Spot(sentence_count=sentence_count)), charts, last_row, sentence_count)


def charts_of_view(placed: Placed, charts: tuple[tuple[str, dict], ...], last_column: int) -> list[PlacedChart]:
    drawn, row, beside = [], placed.first_chart_row, charts_beside(placed.centimetres, len(charts))
    for first in range(0, len(charts), beside):
        shelf = charts[first:first + beside]
        drawn += [placed_chart(chart, placed.title, placed.plot(chart["type"]), ChartSpot(placed.sheet, row, placed.first_column, last_column, slot, len(shelf)), location) for slot, (location, chart) in enumerate(shelf)]
        row = max(chart.last_row for chart in drawn) + 1 + ROWS_BETWEEN_PARTS
    return drawn


def require_attached_tables_read(declaration: dict, attachments: tuple) -> None:
    attached = [attachment for attachment in attachments if FilePath(str(attachment.get("path", ""))).suffix.lower() in TABLE_EXTENSIONS]
    tables = declaration.get("tables") or []
    read_paths = [entry["csvPath"] for entry in tables if entry.get("csvPath")]
    unread = [attachment for attachment in attached if not any(is_same_file(attachment["path"], read_path) for read_path in read_paths)]
    typed = next((index for index, entry in enumerate(tables) if not entry.get("csvPath")), None)
    if not unread or typed is None:
        return
    location = f"declaration.tables[{typed}].rows"
    raise invalid(f"{location}: the request attached {', '.join(attachment['path'] for attachment in unread)}; an attached table is read as it is, never typed", location, f'set "csvPath": "{unread[0]["path"]}" on that table in place of its rows')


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
