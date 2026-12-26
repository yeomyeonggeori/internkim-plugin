from __future__ import annotations

from collections.abc import Iterator
from functools import cached_property

from sheet.declared.formula_language import SheetParser
from sheet.declared.sentences import SLOT
from sheet.declared.source_tables import invalid, table_shown_by
from sheet.declared.vocabulary import PERIOD


ASSUMPTION, COLUMN, ROW = "assumption", "column", "row"
FEWEST_CASES = 2
Figure = tuple[str, str, str]


def with_cases(declaration: dict) -> dict:
    return CaseWriter(declaration).written() if declaration.get("scenarios") else declaration


def case_label(name: str, case: str) -> str:
    return f"{name} ({case})"


class CaseWriter:
    def __init__(self, declaration: dict):
        self.declaration = declaration
        self.cases = declaration["scenarios"]
        self.names = [case["name"] for case in self.cases]
        self.tables = {table["name"]: table for table in declaration.get("tables") or []}
        self.require_cases()

    def require_cases(self) -> None:
        location = "declaration.scenarios"
        if len(set(self.names)) < max(FEWEST_CASES, len(self.names)):
            raise invalid(f"{location}: scenarios set two or more cases side by side, each under a name of its own", location, "name every case, the one that keeps the declared values too")
        if self.declaration.get("documents"):
            raise invalid(f"{location}: a document shows one case", location, "leave scenarios out, or show the cases in a view")
        for index, case in enumerate(self.cases):
            unknown = next((name for name in case.get("set") or {} if self.input_named(name) is None), None)
            if unknown is not None:
                raise invalid(f"{location}[{index}].set: {unknown!r} is no input of this workbook", f"{location}[{index}].set", "set an assumption by its name, or Table.Column for a column of values typed in rows")

    def input_named(self, name: str) -> Figure | None:
        figure = self.figure_named(name, COLUMN, "")
        if figure is None or figure[0] == ASSUMPTION:
            return figure
        table = self.tables[figure[1]]
        is_typed = not table.get("csvPath") and any(column["name"] == figure[2] and not column.get("formula") for column in table["columns"])
        return figure if is_typed else None

    @cached_property
    def figures(self) -> set[Figure]:
        assumptions = {(ASSUMPTION, "", entry["name"]) for entry in self.declaration.get("assumptions") or []}
        columns = {(COLUMN, name, column["name"]) for name, table in self.tables.items() for column in table["columns"]}
        return assumptions | columns | {(ROW, schedule["title"], row["name"]) for schedule in self.declaration.get("schedules") or [] for row in schedule["rows"]}

    @cached_property
    def qualified(self) -> dict[str, Figure]:
        return {f"{owner}.{name}": (kind, owner, name) for kind, owner, name in self.figures if kind == COLUMN}

    @cached_property
    def single(self) -> dict[str, Figure]:
        return {name: (kind, owner, name) for kind, owner, name in sorted(self.figures) if kind == COLUMN and len(self.tables[owner].get("rows") or []) == 1}

    @cached_property
    def written_names(self) -> tuple[str, ...]:
        plain = (*(name for _, _, name in self.figures), *self.qualified)
        return (*plain, *(case_label(name, case) for name in plain for case in self.names))

    def figure_named(self, name: str, kind: str, owner: str) -> Figure | None:
        candidates = ((kind, owner, name), self.qualified.get(name), (ASSUMPTION, "", name), self.single.get(name))
        return next((figure for figure in candidates if figure in self.figures), None)

    @cached_property
    def formulas(self) -> list[tuple[Figure, str, str]]:
        columns = [((COLUMN, table["name"], column["name"]), column["formula"], f"declaration.tables[{index}].columns[{place}].formula") for index, table in enumerate(self.tables.values()) for place, column in enumerate(table["columns"]) if column.get("formula")]
        return columns + [((ROW, schedule["title"], row["name"]), row["formula"], f"declaration.schedules[{index}].rows[{place}].formula") for index, schedule in enumerate(self.declaration.get("schedules") or []) for place, row in enumerate(schedule["rows"])]

    @cached_property
    def split(self) -> set[Figure]:
        split = {self.input_named(name) for case in self.cases for name in case.get("set") or {}}
        while True:
            reached = {figure for figure, text, location in self.formulas if figure not in split and split.intersection(self.figures_in(text, figure, location))}
            if not reached:
                return split
            split |= reached

    def figures_in(self, text: str, reader: Figure, location: str) -> Iterator[Figure]:
        return (figure for kind, name in self.tokens(text, location) if kind == "name" and (figure := self.figure_named(name, *reader[:2])) is not None)

    def tokens(self, text: str, location: str) -> list[tuple[str, str]]:
        return SheetParser(text, location, self.written_names, {}).tokens

    def in_case(self, text: str, case: str, kind: str, owner: str, location: str) -> str:
        return " ".join(self.name_in_case(name, case, kind, owner) if token == "name" else name for token, name in self.tokens(text, location))

    def name_in_case(self, name: str, case: str, kind: str, owner: str) -> str:
        stated = next((name.removesuffix(case_label("", other)) for other in self.names if name.endswith(case_label("", other))), None)
        if stated is not None and self.figure_named(stated, kind, owner) not in self.split:
            return stated
        return case_label(name, case) if stated is None and self.figure_named(name, kind, owner) in self.split else name

    def written(self) -> dict:
        parts = {"assumptions": self.assumptions(), "tables": [self.table(table) for table in self.tables.values()], "views": self.views(), "schedules": self.schedules(), "charts": self.charts()}
        return self.declaration | {name: part for name, part in parts.items() if part}

    def assumptions(self) -> list[dict]:
        entries = []
        for index, entry in enumerate(self.declaration.get("assumptions") or []):
            is_split = (ASSUMPTION, "", entry["name"]) in self.split
            entries += [entry | self.assumption_in_case(entry, case) | {"at": index} for case in self.cases] if is_split else [entry | {"at": index}]
        return entries

    def assumption_in_case(self, entry: dict, case: dict) -> dict:
        label, given = {"name": case_label(entry["name"], case["name"])}, (case.get("set") or {}).get(entry["name"])
        if entry["name"] not in (case.get("set") or {}):
            return label
        if self.names_an_assumption(given) and entry.get("type") != PERIOD:
            location = f"declaration.scenarios[{self.cases.index(case)}].set.{entry['name']}"
            return label | {"formula": self.formula_set(entry["name"], given, case["name"], location), "formulaAt": location, "note": None}
        return label | {"value": given, "note": None}

    def names_an_assumption(self, value: object) -> bool:
        return isinstance(value, str) and any(name in value for kind, _, name in self.figures if kind == ASSUMPTION)

    def formula_set(self, own: str, text: str, case: str, location: str) -> str:
        kept = next((other["name"] for other in self.cases if own not in (other.get("set") or {})), None)
        tokens = self.tokens(text, location)
        if kept is None and ("name", own) in tokens:
            raise invalid(f"{location}: every case sets {own!r}, so there is no declared value to start from", location, "leave it out of the case that keeps the declared value")
        return " ".join(case_label(own, kept) if (kind, name) == ("name", own) else self.name_in_case(name, case, ASSUMPTION, "") if kind == "name" else name for kind, name in tokens)

    def table(self, table: dict) -> dict:
        columns, taken = [], []
        for index, column in enumerate(table["columns"]):
            is_split = (COLUMN, table["name"], column["name"]) in self.split
            for case in self.cases if is_split else [None]:
                columns.append(column | {"at": index} | (self.column_in_case(table, column, case, index) if case else {}))
                if not column.get("formula"):
                    taken.append((column["name"], case))
        return table | {"columns": columns} | ({"rows": [self.record(table, row, taken) for row in table["rows"]]} if table.get("rows") else {})

    def column_in_case(self, table: dict, column: dict, case: dict, index: int) -> dict:
        label = {"name": case_label(column["name"], case["name"]), "case": case["name"], "base": column["name"]}
        if not column.get("formula"):
            return label
        return label | {"formula": self.in_case(column["formula"], case["name"], COLUMN, table["name"], f"declaration.tables[{list(self.tables).index(table['name'])}].columns[{index}].formula")}

    def record(self, table: dict, row: list, taken: list[tuple[str, dict | None]]) -> list:
        typed = [column["name"] for column in table["columns"] if not column.get("formula")]
        if len(row) != len(typed):
            return row
        cells = dict(zip(typed, row))
        return [((case or {}).get("set") or {}).get(f"{table['name']}.{name}", cells[name]) for name, case in taken]

    def names_by_case(self, names: list[str], kind: str, owner: str) -> list[str]:
        return [name for written in names for name in ([case_label(written, case) for case in self.names] if self.figure_named(written, kind, owner) in self.split else [written])]

    def views(self) -> list[dict]:
        return [self.view(view, f"declaration.views[{index}]") for index, view in enumerate(self.declaration.get("views") or [])]

    def table_of(self, view: dict) -> str:
        return table_shown_by(view, {name: {column["name"] for column in table["columns"]} for name, table in self.tables.items()}) or ""

    def view(self, view: dict, location: str) -> dict:
        owner = self.table_of(view)
        if view.get("measure") and (COLUMN, owner, view["measure"]) in self.split:
            raise invalid(f"{location}.measure: {view['measure']!r} differs by scenario, and each cell of a view with rows and columns holds one figure", f"{location}.measure", "leave out columns and name the figure in measures; its cases then stand side by side")
        changed = {"table": owner} if self.tables else {}
        if view.get("measures"):
            changed["measures"] = self.names_by_case(view["measures"], COLUMN, owner)
        return view | changed | self.remarks(view, COLUMN, owner, location)

    def remarks(self, part: dict, kind: str, owner: str, location: str) -> dict:
        marks = [mark | {"when": when} for index, mark in enumerate(part.get("marks") or []) for when in dict.fromkeys(self.in_case(mark["when"], case, kind, owner, f"{location}.marks[{index}].when") for case in self.names)]
        says = [SLOT.sub(lambda slot: "{" + self.in_case(slot.group(1), self.names[-1], kind, owner, f"{location}.says[{index}]") + "}", sentence) for index, sentence in enumerate(part.get("says") or [])]
        return ({"marks": marks} if marks else {}) | ({"says": says} if says else {})

    def schedules(self) -> list[dict]:
        return [schedule | {"rows": self.rows(schedule, f"declaration.schedules[{index}]")} | self.remarks(schedule, ROW, schedule["title"], f"declaration.schedules[{index}]") for index, schedule in enumerate(self.declaration.get("schedules") or [])]

    def rows(self, schedule: dict, location: str) -> list[dict]:
        owner, rows = schedule["title"], []
        for case in self.names:
            for index, row in enumerate(schedule["rows"]):
                is_split = (ROW, owner, row["name"]) in self.split
                if is_split:
                    rows.append(row | {"name": case_label(row["name"], case), "formula": self.in_case(row["formula"], case, ROW, owner, f"{location}.rows[{index}].formula"), "at": index})
                elif case == self.names[0]:
                    rows.append(row | {"at": index})
        return rows

    def charts(self) -> list[dict]:
        places = {schedule["title"]: (ROW, schedule["title"]) for schedule in self.declaration.get("schedules") or []} | {view["title"]: (COLUMN, self.table_of(view)) for view in self.declaration.get("views") or []}
        return [chart | {"series": self.names_by_case(chart["series"], *places[chart["view"]])} if chart.get("series") and chart["view"] in places else chart for chart in self.declaration.get("charts") or []]
