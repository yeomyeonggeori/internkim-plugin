from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import cached_property, partial
import json
import os
from pathlib import Path as FilePath

from core.excel_limits import fitting_sheet_name
from core.office_result import Issue
from core.office_schema import require_valid
from core.text_script import has_hangul
from sheet.declared.assumptions import Assumptions, compiled_assumptions
from sheet.declared.calculated_tables import Calculation
from sheet.declared.layout import Part, ViewSheet, view_sheets
from sheet.declared.placed import ROWS_BETWEEN_PARTS, Placed, Spot
from sheet.declared.plots import ChartSpot, PlacedChart, charts_beside, placed_chart
from sheet.declared.schedules import compiled_schedule
from sheet.declared.source_tables import SourceTable, distinct, invalid, source_table
from sheet.declared.views import ViewContext
from sheet.workbook_declaration import WORKBOOK_DECLARATION


TABLE_EXTENSIONS = (".csv", ".tsv")
MOST_ROWS_ABOVE_A_CHART = 32


class Compiler:
    def __init__(self, declaration: dict):
        self.declaration = declaration
        self.language = declaration.get("language") or ("ko" if has_hangul(json.dumps(declaration, ensure_ascii=False)) else "en")
        self.assumptions: Assumptions = compiled_assumptions(declaration.get("assumptions") or [], self.language, "declaration.assumptions")
        declared_tables = [source_table(entry, f"declaration.tables[{index}]", self.language) for index, entry in enumerate(declaration.get("tables") or [])]
        calculated = Calculation(declared_tables, self.assumptions).calculated()
        self.tables, self.computed_from = calculated.tables, calculated.read_columns
        self.sheets: list[ViewSheet] = []
        self.views: list[Placed] = []
        self.charts: list[PlacedChart] = []
        self.chart_blocks: list[tuple[str, str]] = []
        self.blanks: list[dict] = [*self.assumptions.blanks, *calculated.blanks]
        self.issues: list[Issue] = []

    def compile(self) -> None:
        if not self.tables and not self.declaration.get("schedules"):
            raise invalid("declaration: it declares neither a source table nor a schedule, so the workbook would be empty", "declaration.tables")
        entries = [*(self.declaration.get("views") or []), *(self.declaration.get("schedules") or [])]
        self.require_known_charts([entry["title"] for entry in entries])
        self.require_free_sheets([entry["sheet"] for entry in entries if entry.get("sheet")])
        self.sheets = view_sheets(self.parts(), self.declaration.get("title"), self.source_sheets, self.language)
        self.issues.clear()
        for sheet in self.sheets:
            for part, spot, lane in zip(sheet.parts, sheet.spots, sheet.lane_of_part):
                placed = part.compile(spot)
                self.views.append(placed)
                self.charts += charts_of_view(placed, part.charts, sheet.lanes[lane].last_column if sheet.is_side_by_side else placed.last_column)

    def parts(self) -> list[Part]:
        drawn, parts = set(), []
        for entry, compile_at in self.compilers():
            charts = () if entry["title"] in drawn else self.charts_of(entry["title"])
            drawn.add(entry["title"])
            parts.append(measured_part(entry, compile_at, charts))
        return parts

    def compilers(self) -> list[tuple[dict, Callable[[Spot], Placed]]]:
        views = [(entry, partial(self.compile_view, entry, f"declaration.views[{index}]")) for index, entry in enumerate(self.declaration.get("views") or [])]
        schedules = [(entry, partial(compiled_schedule, entry, self.assumptions, self.language, f"declaration.schedules[{index}]")) for index, entry in enumerate(self.declaration.get("schedules") or [])]
        return views + schedules

    def charts_of(self, title: str) -> tuple[tuple[str, dict], ...]:
        return tuple((f"declaration.charts[{index}]", chart) for index, chart in enumerate(self.declaration.get("charts") or []) if chart["view"] == title)

    @property
    def source_sheets(self) -> list[str]:
        return [table.sheet for table in self.tables] + ([self.assumptions.sheet] if self.assumptions.entries else [])

    @cached_property
    def written_formulas(self) -> str:
        return "\n".join(content for placed in self.views for content in placed.cells.values() if isinstance(content, str) and content.startswith("="))

    def columns_read(self, table: SourceTable) -> set[str]:
        return {column.name for column in table.columns if (table.name, column.name) in self.computed_from or table.range(column.name) in self.written_formulas}

    def require_known_charts(self, titles: list[str]) -> None:
        for index, chart in enumerate(self.declaration.get("charts") or []):
            if chart["view"] not in titles:
                location = f"declaration.charts[{index}].view"
                raise invalid(f"{location}: no view titled {chart['view']!r}; the views are {', '.join(titles)}", location)

    def require_free_sheets(self, view_sheets: list[str]) -> None:
        every_sheet = [name.casefold() for name in [*self.source_sheets, *distinct(view_sheets)]]
        shared = next((name for name in [*view_sheets, *self.source_sheets] if every_sheet.count(name.casefold()) > 1), None)
        if shared is not None:
            raise invalid(f"declaration: two of its parts share the sheet {shared!r}, and a source table and the assumptions each take a sheet of their own", "declaration", "give the table or the view another sheet name")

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
        having_rows = [table for table in self.tables if all(table.named(name) for name in dimensions)]
        return next((table for holds in (all, any) for table in having_rows if holds(table.named(name) for name in measures)), self.tables[0])

    def compile_view(self, entry: dict, location: str, spot: Spot) -> Placed:
        placed = self.place_view(entry, location, spot, has_group_row=False)
        return placed if not placed.groups else self.place_view(entry, location, spot, has_group_row=True)

    def place_view(self, entry: dict, location: str, spot: Spot, has_group_row: bool) -> Placed:
        context = ViewContext(self, entry, location, spot, has_group_row)
        context.write()
        for index, added in enumerate(entry.get("add") or []):
            context.add_column(added, f"{location}.add[{index}]")
        if has_group_row or not context.placed.groups:
            context.finish()
        return context.placed


def measured_part(entry: dict, compile_at: Callable[[Spot], Placed], charts: tuple[tuple[str, dict], ...]) -> Part:
    measured = compile_at(Spot())
    drawn = charts_of_view(measured, charts, measured.last_column)
    last_row = max((chart.last_row for chart in drawn), default=measured.last_row)
    if not drawn or len(measured.body_rows) <= MOST_ROWS_ABOVE_A_CHART:
        return Part(entry["title"], entry.get("sheet"), compile_at, measured, charts, last_row)

    def compile_under_charts(spot: Spot) -> Placed:
        return compile_at(replace(spot, rows_for_charts=last_row - measured.last_row))

    return Part(entry["title"], entry.get("sheet"), compile_under_charts, compile_under_charts(Spot()), charts, last_row)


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


def with_fitting_sheet_names(declaration: dict) -> dict:
    fitted = {name: [{**entry, "sheet": fitting_sheet_name(entry["sheet"])} if entry.get("sheet") else entry for entry in declaration.get(name) or []] for name in ("views", "schedules")}
    return declaration | fitted


def compile_declaration(declaration: object, attachments: tuple = ()) -> Compiler:
    require_valid(WORKBOOK_DECLARATION, declaration, "declaration")
    require_attached_tables_read(declaration, attachments)
    compiler = Compiler(with_fitting_sheet_names(declaration))
    compiler.compile()
    return compiler
