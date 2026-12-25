from __future__ import annotations

import os
from pathlib import Path as FilePath

from core.excel_limits import fitting_sheet_name
from core.office_result import Issue
from core.office_schema import require_valid
from sheet.declared.assumptions import Assumptions, compiled_assumptions
from sheet.declared.placed import Placed
from sheet.declared.plots import NARROWEST_CHART_CENTIMETRES, PlacedChart, placed_chart
from sheet.declared.schedules import compiled_schedule
from sheet.declared.source_tables import SourceTable, distinct, invalid, source_table
from sheet.declared.views import ViewContext
from sheet.workbook_declaration import WORKBOOK_DECLARATION


TABLE_EXTENSIONS = (".csv", ".tsv")
ROWS_WITH_SHEET_TITLE = 2


class Compiler:
    def __init__(self, declaration: dict):
        self.declaration = declaration
        self.language = declaration.get("language") or "ko"
        self.tables = [source_table(entry, f"tables[{index}]", self.language) for index, entry in enumerate(declaration.get("tables") or [])]
        self.assumptions: Assumptions = compiled_assumptions(declaration.get("assumptions") or [], self.language, "declaration.assumptions")
        self.next_row: dict[str, int] = {}
        self.sheet_titles: dict[str, str] = {}
        self.views: list[Placed] = []
        self.charts: list[PlacedChart] = []
        self.chart_blocks: list[tuple[str, str]] = []
        self.blanks: list[dict] = list(self.assumptions.blanks)
        self.issues: list[Issue] = []

    def compile(self) -> None:
        if not self.tables and not self.declaration.get("schedules"):
            raise invalid("declaration: it declares neither a source table nor a schedule, so the workbook would be empty", "declaration.tables")
        views = self.declaration.get("views") or []
        schedules = self.declaration.get("schedules") or []
        titles = [entry["title"] for entry in [*views, *schedules]]
        self.require_known_charts(titles)
        self.require_free_sheets([entry["sheet"] for entry in [*views, *schedules]])
        self.title_first_sheet([*views, *schedules])
        for index, entry in enumerate(views):
            self.settle(self.compile_view(entry, f"declaration.views[{index}]"))
        for index, entry in enumerate(schedules):
            self.settle(compiled_schedule(entry, self.assumptions, self.next_row.get(entry["sheet"], 1), self.language, f"declaration.schedules[{index}]"))

    def require_known_charts(self, titles: list[str]) -> None:
        for index, chart in enumerate(self.declaration.get("charts") or []):
            if chart["view"] not in titles:
                location = f"declaration.charts[{index}].view"
                raise invalid(f"{location}: no view titled {chart['view']!r}; the views are {', '.join(titles)}", location)

    def require_free_sheets(self, view_sheets: list[str]) -> None:
        source_sheets = [table.sheet for table in self.tables] + ([self.assumptions.sheet] if self.assumptions.entries else [])
        every_sheet = [name.casefold() for name in [*source_sheets, *distinct(view_sheets)]]
        shared = next((name for name in [*view_sheets, *source_sheets] if every_sheet.count(name.casefold()) > 1), None)
        if shared is not None:
            raise invalid(f"declaration: two of its parts share the sheet {shared!r}, and a source table and the assumptions each take a sheet of their own", "declaration", "give the table or the view another sheet name")

    def title_first_sheet(self, entries: list[dict]) -> None:
        title = self.declaration.get("title")
        if title and entries and title != entries[0]["title"]:
            self.sheet_titles[entries[0]["sheet"]] = title
            self.next_row[entries[0]["sheet"]] = ROWS_WITH_SHEET_TITLE + 1

    def settle(self, placed: Placed) -> None:
        is_named_already = any(other.title == placed.title for other in self.views)
        self.views.append(placed)
        entries = [] if is_named_already else [(index, chart) for index, chart in enumerate(self.declaration.get("charts") or []) if chart["view"] == placed.title]
        slots = max(1, min(len(entries), int(placed.centimetres // NARROWEST_CHART_CENTIMETRES)))
        next_row = placed.last_row + 2
        for first in range(0, len(entries), slots):
            charts = [placed_chart(chart, placed.plot(chart["type"]), placed.sheet, next_row, slot, slots, placed.width, f"declaration.charts[{index}]") for slot, (index, chart) in enumerate(entries[first:first + slots])]
            self.charts += charts
            next_row = max(chart.last_row for chart in charts) + 2
        self.next_row[placed.sheet] = next_row

    def table_for(self, entry: dict, location: str) -> SourceTable:
        if not self.tables:
            raise invalid(f"{location}: a view sums a source table and the declaration has none", location)
        if entry.get("table"):
            found = next((table for table in self.tables if table.name == entry["table"]), None)
            if found is None:
                raise invalid(f"{location}.table: no table {entry['table']!r}; the tables are {', '.join(table.name for table in self.tables)}", f"{location}.table")
            return found
        dimensions = [*entry["rows"], *([entry["columns"]] if entry.get("columns") else [])]
        measures = [entry["measure"]] if entry.get("columns") and entry.get("measure") else entry.get("measures") or []
        return next((table for table in self.tables if all(table.named(name) for name in dimensions) and any(table.named(name) for name in measures)), self.tables[0])

    def compile_view(self, entry: dict, location: str) -> Placed:
        placed = self.place_view(entry, location, has_group_row=False)
        return placed if not placed.groups else self.place_view(entry, location, has_group_row=True)

    def place_view(self, entry: dict, location: str, has_group_row: bool) -> Placed:
        context = ViewContext(self, entry, location, has_group_row)
        context.write()
        for index, added in enumerate(entry.get("add") or []):
            context.add_column(added, f"{location}.add[{index}]")
        if has_group_row or not context.placed.groups:
            context.finish()
        return context.placed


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


def with_fitting_sheet_names(declaration: dict) -> dict:
    fitted = {name: [{**entry, "sheet": fitting_sheet_name(entry["sheet"])} for entry in declaration.get(name) or []] for name in ("views", "schedules")}
    return declaration | fitted


def compile_declaration(declaration: object, attachments: tuple = ()) -> Compiler:
    require_valid(WORKBOOK_DECLARATION, declaration, "declaration")
    require_attached_tables_read(declaration, attachments)
    compiler = Compiler(with_fitting_sheet_names(declaration))
    compiler.compile()
    return compiler
