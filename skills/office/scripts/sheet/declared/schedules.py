from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property

from schemas.expression import Binary, Call, Negate, Path, Scope, evaluate, parse_comparison, parse_expression, referenced_paths
from sheet.declared.assumptions import Assumptions
from sheet.declared.periods import period_labels
from sheet.declared.placed import TOTAL_WORDS, Mark, Placed, cell_name
from sheet.declared.plots import Plot, Series
from sheet.declared.source_tables import distinct, invalid
from sheet.declared.units import Unit, computed_decimals, declared_unit, given_decimals, header_with_unit, number_format, projected_amount_format, projected_decimals
from sheet.declared.view_formulas import SHEET_FUNCTIONS, denominators, excel_text, guarded, result_unit
from sheet.declared.vocabulary import EXTREMES, SUMMED


MOST_PERIODS_ACROSS = 13
FEWEST_EMPHASIZED_LINES = 3
SCHEDULE_FUNCTIONS = (*SHEET_FUNCTIONS, "previous")
SCHEDULE_WORDS = {
    "ko": {"line": "항목", "period": "기간", "lowest": "{line} 최저", "highest": "{line} 최고"},
    "en": {"line": "Item", "period": "Period", "lowest": "Lowest {line}", "highest": "Highest {line}"},
}
LOWEST = "lowest"


@dataclass(frozen=True)
class Line:
    name: str
    expression: object
    entry: dict
    location: str


def compiled_schedule(entry: dict, assumptions: Assumptions, first_row: int, language: str, location: str) -> Placed:
    return ScheduleContext(entry, assumptions, first_row, language, location).placed


def calls_in(expression) -> list[Call]:
    if isinstance(expression, Call):
        return [expression, *(call for argument in expression.arguments for call in calls_in(argument))]
    if isinstance(expression, Binary):
        return calls_in(expression.left) + calls_in(expression.right)
    return calls_in(expression.operand) if isinstance(expression, Negate) else []


def same_period_names(expression) -> list[str]:
    if isinstance(expression, Call) and expression.function == "previous":
        return [name for argument in expression.arguments[1:] for name in referenced_paths(argument)]
    if isinstance(expression, Call):
        return [name for argument in expression.arguments for name in same_period_names(argument)]
    if isinstance(expression, Binary):
        return same_period_names(expression.left) + same_period_names(expression.right)
    return same_period_names(expression.operand) if isinstance(expression, Negate) else referenced_paths(expression)


class ScheduleContext:
    def __init__(self, entry: dict, assumptions: Assumptions, first_row: int, language: str, location: str):
        self.entry = entry
        self.assumptions = assumptions
        self.language = language
        self.words = SCHEDULE_WORDS[language]
        self.location = location
        self.periods = period_labels(entry["firstPeriod"], entry["periods"], f"{location}.firstPeriod")
        self.names = tuple(line["name"] for line in entry["rows"])
        self.lines = {line["name"]: self.line(line, f"{location}.rows[{index}]") for index, line in enumerate(entry["rows"])}
        self.require_distinct_names()
        self.values = self.computed_values()
        self.title_row = first_row
        self.runs_across = len(self.periods) <= MOST_PERIODS_ACROSS
        self.placed = self.placement()
        self.write()

    def line(self, entry: dict, location: str) -> Line:
        expression = parse_expression(entry["formula"], f"{location}.formula", self.names + self.assumptions.names)
        misplaced = next((call.function for call in calls_in(expression) if call.function not in SCHEDULE_FUNCTIONS), None)
        if misplaced is not None:
            raise invalid(f"{location}.formula: {misplaced}() does not belong in a schedule, which takes {', '.join(SCHEDULE_FUNCTIONS)}", f"{location}.formula")
        unnamed = next((call for call in calls_in(expression) if call.function == "previous" and not (isinstance(call.arguments[0], Path) and call.arguments[0].name in self.names)), None)
        unknown = next((name for name in referenced_paths(expression) if name not in self.names and name not in self.assumptions.names), None)
        if unknown is not None or unnamed is not None:
            raise invalid(f"{location}.formula: {f'{unknown!r} is neither a row of this schedule nor an assumption' if unknown else 'previous() takes a row of this schedule'}; the rows are {', '.join(self.names)} and the assumptions {', '.join(self.assumptions.names) or 'none'}", f"{location}.formula")
        return Line(entry["name"], expression, entry, location)

    def require_distinct_names(self) -> None:
        shared = next((name for name in self.names if self.names.count(name) > 1 or name in self.assumptions.names), None)
        if shared is not None:
            raise invalid(f"{self.location}.rows: {shared!r} names two rows, or a row and an assumption", f"{self.location}.rows", "give each row and each assumption a name of its own")

    def computed_values(self) -> dict[tuple[str, int], Decimal | None]:
        values = {}
        for period in range(len(self.periods)):
            for name in self.names:
                self.compute(name, period, values, ())
        return values

    def compute(self, name: str, period: int, values: dict, waiting: tuple[str, ...]) -> Decimal | None:
        if (name, period) in values:
            return values[(name, period)]
        if name in waiting:
            circle = " → ".join([*waiting[waiting.index(name):], name])
            raise invalid(f"{self.lines[name].location}.formula: {circle} need each other in the same period", f"{self.lines[name].location}.formula", "read the earlier period with previous(row, first value) in one of them")

        def value_of(other: str) -> Decimal | None:
            return self.compute(other, period, values, (*waiting, name)) if other in self.lines else self.assumptions.value(other)

        scope = Scope(value_of=value_of, previous_of=(lambda other: values[(other, period - 1)]) if period else None)
        values[(name, period)] = evaluate(self.lines[name].expression, scope)
        return values[(name, period)]

    @cached_property
    def units(self) -> dict[str, Unit]:
        return {name: self.unit_of(name, ()) or Unit("quantity") for name in self.names}

    def unit_of(self, name: str, waiting: tuple[str, ...]) -> Unit | None:
        if name in self.assumptions.names:
            return self.assumptions.unit(name)
        if name in waiting:
            return None
        entry = self.lines[name].entry
        inferred = result_unit(self.lines[name].expression, lambda other: self.unit_of(other, (*waiting, name)))
        if not entry.get("type"):
            return inferred
        return declared_unit(entry["type"], entry.get("unit") or self.unit_name(entry["type"], inferred))

    def unit_name(self, value_type: str, inferred: Unit | None) -> str:
        if inferred is not None and inferred.type == value_type:
            return inferred.name
        return next((entry.unit.name for entry in self.assumptions.entries.values() if entry.unit.type == value_type == "amount"), "")

    def number_format(self, name: str) -> str:
        unit = self.units[name]
        given = max((given_decimals(entry.unit, [entry.value]) for entry in self.assumptions.entries.values() if entry.unit == unit and entry.value is not None), default=0)
        if unit.type == "quantity" and not denominators(self.lines[name].expression):
            return number_format(unit, given)
        if unit.type == "amount":
            values = [value for (other, _), value in self.values.items() if self.units[other] == unit and value is not None]
            return projected_amount_format(unit, projected_decimals(unit, values, given))
        values = [value for (other, _), value in self.values.items() if other == name and value is not None]
        return number_format(unit, computed_decimals(unit, values, 0 if unit.type == "percent" else given))

    def placement(self) -> Placed:
        findings = self.entry.get("find") or []
        header_row = self.title_row + 1 + (len(findings) + 1 if findings else 0)
        across, down = (self.periods, self.names) if self.runs_across else (self.names, self.periods)
        body_rows = [header_row + 1 + index for index in range(len(down))]
        has_total = any(line.entry.get("total") for line in self.lines.values())
        return Placed(
            self.entry["sheet"], self.entry["title"], self.title_row, header_row, body_rows,
            total_row=body_rows[-1] + 1 if has_total and not self.runs_across else None,
            label_count=1, base_columns=list(across),
            total_column=len(across) + 2 if has_total and self.runs_across else None,
            has_even_columns=self.runs_across,
            finding_rows=[self.title_row + 1 + index for index in range(len(findings))],
        )

    def place(self, name: str, period: int) -> tuple[int, int]:
        line = self.names.index(name)
        down, across = (line, period) if self.runs_across else (period, line)
        return self.placed.header_row + 1 + down, 2 + across

    def cell(self, name: str, period: int) -> str:
        return cell_name(*self.place(name, period))

    def line_range(self, name: str) -> str:
        return f"{self.cell(name, 0)}:{self.cell(name, len(self.periods) - 1)}"

    def write(self) -> None:
        placed = self.placed
        placed.put(placed.title_row, 1, self.entry["title"])
        placed.put(placed.header_row, 1, self.words["line" if self.runs_across else "period"])
        for period, label in enumerate(self.periods):
            placed.put(*self.period_place(period), label)
        for name in self.names:
            placed.put(*self.name_place(name), header_with_unit(name, self.units[name], self.language))
            for period in range(len(self.periods)):
                placed.put(*self.place(name, period), self.formula(name, period), self.number_format(name), self.values[(name, period)])
        self.write_totals()
        self.write_findings()
        self.write_marks()
        placed.result_lines = self.result_lines()
        placed.plot = self.plot

    def period_place(self, period: int) -> tuple[int, int]:
        return (self.placed.header_row, 2 + period) if self.runs_across else (self.placed.header_row + 1 + period, 1)

    def name_place(self, name: str) -> tuple[int, int]:
        line = self.names.index(name)
        return (self.placed.header_row + 1 + line, 1) if self.runs_across else (self.placed.header_row, 2 + line)

    def formula(self, name: str, period: int) -> str | None:
        expression = self.lines[name].expression
        if period == 0 and any(call.function == "previous" and len(call.arguments) == 1 for call in calls_in(expression)):
            return None
        read_cells: dict[str, Decimal | None] = {}

        def cell_of(other: str) -> str:
            cell = self.cell(other, period) if other in self.lines else self.assumptions.address(other)
            read_cells[cell] = self.values[(other, period)] if other in self.lines else self.assumptions.value(other)
            return cell

        def call_text(call: Call) -> str | None:
            if call.function != "previous":
                return None
            if period == 0:
                return f"({excel_text(call.arguments[1], call_text, cell_of)})" if isinstance(call.arguments[1], Binary) else excel_text(call.arguments[1], call_text, cell_of)
            earlier = call.arguments[0].name
            read_cells[self.cell(earlier, period - 1)] = self.values[(earlier, period - 1)]
            return self.cell(earlier, period - 1)

        body = excel_text(expression, call_text, cell_of)
        zero_cells = [excel_text(denominator, call_text, cell_of) for denominator in denominators(expression) if any(other in self.lines for other in referenced_paths(denominator))]
        blank_cells = [cell for cell, value in read_cells.items() if value is None]
        return guarded(body, zero_cells, [f"COUNT({','.join(blank_cells)})<{len(blank_cells)}"] if blank_cells else [])

    def write_totals(self) -> None:
        placed = self.placed
        if not placed.total_row and not placed.total_column:
            return
        word = TOTAL_WORDS[self.language][SUMMED]
        placed.put(*((placed.header_row, placed.total_column) if self.runs_across else (placed.total_row, 1)), word)
        for name in self.names:
            row, column = self.name_place(name)
            place = (row, placed.total_column) if self.runs_across else (placed.total_row, column)
            values = [value for (other, _), value in self.values.items() if other == name and value is not None]
            if self.lines[name].entry.get("total"):
                placed.put(*place, f"=SUM({self.line_range(name)})", self.number_format(name), sum(values, Decimal(0)))
            else:
                placed.put(*place, None)

    def write_findings(self) -> None:
        for row, finding in zip(self.placed.finding_rows, self.entry.get("find") or []):
            name = finding["row"]
            if name not in self.lines:
                raise invalid(f"{self.location}.find: {name!r} is not a row of this schedule; the rows are {', '.join(self.names)}", f"{self.location}.find")
            function = EXTREMES[finding["find"]]
            values = [self.values[(name, period)] for period in range(len(self.periods))]
            present = [value for value in values if value is not None]
            line, periods = self.line_range(name), f"{cell_name(*self.period_place(0))}:{cell_name(*self.period_place(len(self.periods) - 1))}"
            found = (min if finding["find"] == LOWEST else max)(present) if present else None
            self.placed.put(row, 1, self.words[finding["find"]].format(line=name))
            self.placed.put(row, 2, f'=IF(COUNT({line})=0,"",INDEX({periods},MATCH({function}({line}),{line},0)))')
            self.placed.put(row, 3, f'=IF(COUNT({line})=0,"",{function}({line}))', self.number_format(name), found)
            if found is not None:
                self.placed.found[row] = self.periods[values.index(found)]

    def write_marks(self) -> None:
        row = self.placed.last_row
        for text in self.entry.get("marks") or []:
            row += 1
            self.placed.marks.append(self.mark(text, f"{self.location}.marks"))
            self.placed.mark_rows.append(row)
            self.placed.cells[(row, 1)] = text

    def mark(self, text: str, location: str) -> Mark:
        comparison = parse_comparison(text, location, self.names + self.assumptions.names)
        names = distinct(referenced_paths(comparison))
        marked_name = next(iter(referenced_paths(comparison.left)), None)
        unknown = next((name for name in names if name not in self.lines and name not in self.assumptions.names), None)
        if unknown is not None or marked_name not in self.lines:
            raise invalid(f"{location}: {(unknown or marked_name)!r} is not a row of this schedule", location, "start with the row to mark, such as Closing cash < 0")

        def value_of(period: int):
            return lambda name: self.values[(name, period)] if name in self.lines else self.assumptions.value(name)

        cells = {name: self.cell(name, 0) if name in self.lines else self.assumptions.address(name) for name in names}
        condition = excel_text(comparison, lambda call: None, cells.get)
        marked = [f"{marked_name} {self.periods[period]}" for period in range(len(self.periods)) if evaluate(comparison, Scope(value_of=value_of(period)))]
        return Mark(text, self.line_range(marked_name), f"=AND({','.join(f'ISNUMBER({cell})' for cell in cells.values())},{condition})", marked)

    def result_names(self) -> list[str]:
        read = {name for line in self.lines.values() for name in same_period_names(line.expression)}
        return [name for name in self.names if name not in read]

    def result_lines(self) -> set[int]:
        if len(self.names) < FEWEST_EMPHASIZED_LINES or not self.runs_across:
            return set()
        return {self.name_place(name)[0] for name in self.result_names() if self.units[name].type != "percent"}

    def default_series(self) -> tuple[str, ...]:
        results = self.result_names() or list(self.names)
        return tuple(name for name in results if self.units[name] == self.units[results[0]])

    def plot(self, kind: str) -> Plot:
        categories = [cell_name(*self.period_place(period)) for period in range(len(self.periods))]
        series = [Series(name, cell_name(*self.name_place(name)), [self.placed.point(*self.place(name, period)) for period in range(len(self.periods))], self.units[name]) for name in self.names]
        return Plot(categories, series, True, False, False, self.default_series())
