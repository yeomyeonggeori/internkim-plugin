from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property

from openpyxl.utils import get_column_letter

from schemas.expression import PERIOD_FUNCTIONS, Binary, Call, Negate, Path, Scope, evaluate, parse_expression, referenced_paths
from sheet.declared.formula_language import parse_mark
from sheet.declared.hierarchy import DETAIL, LINE, RESULT, TOTAL, LineLevel, carried_lines, line_levels, lines_added_up
from sheet.declared.periods import period_labels
from sheet.declared.placed import TOTAL_WORDS, Placed, Spot, cell_name
from sheet.declared.plots import Mark, Plot, Series
from sheet.declared.sentences import Figures, SpokenView
from sheet.declared.source_tables import distinct, invalid, quoted
from sheet.declared.units import NumberFormat, Unit, caption_unit, computed_decimals, declared_unit, given_decimals, header_with_unit, number_format, projected_amount_format, projected_decimals, shared_unit
from sheet.declared.view_formulas import SHEET_FUNCTIONS, denominators, excel_text, guarded, result_unit
from sheet.declared.view_marks import extreme_text, reported, with_extremes_found
from sheet.declared.vocabulary import NOTICE, SUMMED


MOST_PERIODS_ACROSS = 13
SCHEDULE_FUNCTIONS = (*SHEET_FUNCTIONS, "previous", "first", *PERIOD_FUNCTIONS)
SCHEDULE_WORDS = {"ko": {"line": "항목", "period": "기간"}, "en": {"line": "Item", "period": "Period"}}


@dataclass(frozen=True)
class Line:
    name: str
    expression: object
    entry: dict
    location: str

    def expression_at(self, period: int):
        return in_period(self.expression, period == 0)


def in_period(expression, is_first: bool):
    if isinstance(expression, Call) and expression.function == "first":
        return in_period(expression.arguments[0 if is_first else 1], is_first)
    if isinstance(expression, Call):
        return Call(expression.function, tuple(in_period(argument, is_first) for argument in expression.arguments))
    if isinstance(expression, Binary):
        return Binary(expression.operator, in_period(expression.left, is_first), in_period(expression.right, is_first))
    return Negate(in_period(expression.operand, is_first)) if isinstance(expression, Negate) else expression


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
    def __init__(self, compiler, entry: dict, location: str, spot: Spot):
        self.entry = entry
        self.assumptions = compiler.assumptions
        self.language = compiler.language
        self.issues = compiler.issues
        self.words = SCHEDULE_WORDS[self.language]
        self.location = location
        self.periods = period_labels(entry["firstPeriod"], entry["periods"], f"{location}.firstPeriod")
        self.names = tuple(line["name"] for line in entry["rows"])
        self.lines = {line["name"]: self.line(line, f"{location}.rows[{line.get('at', index)}]") for index, line in enumerate(entry["rows"])}
        self.require_distinct_names()
        self.values = self.computed_values()
        self.spot = spot
        self.runs_across = len(self.periods) <= MOST_PERIODS_ACROSS
        self.shared_unit = shared_unit(self.units.values(), runs_down=True)
        self.levels = line_levels({name: line.expression_at(1) for name, line in self.lines.items()}, self.units, {name: {other for other in same_period_names(line.expression_at(1)) if other in self.lines} for name, line in self.lines.items()})
        self.marked = [(mark, *self.row_comparison(mark["when"], f"{location}.marks[{index}].when")) for index, mark in enumerate(entry.get("marks") or [])]
        self.placed = self.placement()
        self.write()

    def line(self, entry: dict, location: str) -> Line:
        expression = parse_expression(entry["formula"], f"{location}.formula", self.names + self.assumptions.names + self.assumptions.period_names)
        misplaced = next((call.function for call in calls_in(expression) if call.function not in SCHEDULE_FUNCTIONS), None)
        if misplaced is not None:
            raise invalid(f"{location}.formula: {misplaced}() does not belong in a schedule, which takes {', '.join(SCHEDULE_FUNCTIONS)}", f"{location}.formula")
        for call in calls_in(expression):
            if call.function in PERIOD_FUNCTIONS:
                self.require_period(call, f"{location}.formula")
        unnamed = next((call for call in calls_in(expression) if call.function == "previous" and not (isinstance(call.arguments[0], Path) and call.arguments[0].name in self.names)), None)
        unknown = next((name for name in referenced_paths(expression) if name not in self.names and name not in self.assumptions.names), None)
        if unknown is not None or unnamed is not None:
            raise invalid(f"{location}.formula: {f'{unknown!r} is neither a row of this schedule nor an assumption' if unknown else 'previous() takes a row of this schedule'}; the rows are {', '.join(self.names)} and the assumptions {', '.join(self.assumptions.names) or 'none'}", f"{location}.formula")
        return Line(entry["name"], expression, entry, location)

    def require_period(self, call: Call, location: str) -> None:
        name = call.arguments[0].name if isinstance(call.arguments[0], Path) else None
        if name not in self.assumptions.period_names:
            raise invalid(f"{location}: {call.function}() reads its period from an assumption of type period first; those are {', '.join(self.assumptions.period_names) or 'none'}", location, 'declare the period as an assumption, such as {"name": "Tax month", "type": "period", "value": "2027-04"}, and write in(Tax month, Tax payment)')
        value = self.assumptions.value(name)
        if value is not None and value not in self.periods:
            raise invalid(f"{location}: {name} is {value}, and the periods of this schedule run from {self.periods[0]} to {self.periods[-1]}", location, "write the period the way firstPeriod is written, and leave out what falls outside the schedule")

    def require_distinct_names(self) -> None:
        shared = next((name for name in self.names if self.names.count(name) > 1 or name in self.assumptions.entries), None)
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

        scope = Scope(value_of=value_of, previous_of=(lambda other: values[(other, period - 1)]) if period else None, is_reached=lambda function, other: self.is_reached(function, other, period))
        values[(name, period)] = evaluate(self.lines[name].expression_at(period), scope)
        return values[(name, period)]

    def is_reached(self, function: str, name: str, period: int) -> bool | None:
        if self.assumptions.value(name) is None:
            return None
        start = self.periods.index(self.assumptions.value(name))
        return period == start if function == "in" else period >= start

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

    def number_format(self, name: str) -> NumberFormat:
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
        unit = caption_unit(self.shared_unit, self.units.items(), self.language)
        header_row = self.spot.header_row(bool(unit))
        across, down = (self.periods, self.names) if self.runs_across else (self.names, self.periods)
        body_rows = [header_row + 1 + index for index in range(len(down))]
        has_total = bool(self.totalled)
        total_row = body_rows[-1] + 1 if has_total and not self.runs_across else None
        levels = [self.levels[name] for name in self.names]
        return Placed(
            self.spot, self.entry["title"], unit, header_row, body_rows, total_row,
            label_count=1, base_columns=list(across),
            total_column=self.spot.column + len(across) + 1 if has_total and self.runs_across else None,
            has_even_columns=self.runs_across,
            row_levels=dict(zip(body_rows, levels)) if self.runs_across else {total_row: TOTAL} if total_row else {},
            column_levels={} if self.runs_across else {self.spot.column + 1 + line: down_the_sheet(level) for line, level in enumerate(levels)},
            language=self.language,
        )

    def place(self, name: str, period: int) -> tuple[int, int]:
        line = self.names.index(name)
        down, across = (line, period) if self.runs_across else (period, line)
        return self.placed.header_row + 1 + down, self.spot.column + 1 + across

    def cell(self, name: str, period: int) -> str:
        return cell_name(*self.place(name, period))

    def line_range(self, name: str, start: int = 0) -> str:
        return f"{self.cell(name, start)}:{self.cell(name, len(self.periods) - 1)}"

    def write(self) -> None:
        placed = self.placed
        placed.put(placed.header_row, self.spot.column, self.words["line" if self.runs_across else "period"])
        for period, label in enumerate(self.periods):
            placed.put(*self.period_place(period), label)
        for name in self.names:
            placed.put(*self.name_place(name), self.line_label(name))
            for period in range(len(self.periods)):
                placed.put(*self.place(name, period), self.formula(name, period), self.number_format(name), self.values[(name, period)])
        self.write_totals()
        placed.marks = [self.mark(*marked) for marked in self.marked]
        placed.plot = self.plot

    def line_label(self, name: str) -> str:
        return name if self.units[name] == self.shared_unit else header_with_unit(name, self.units[name], self.language)

    def period_place(self, period: int) -> tuple[int, int]:
        return (self.placed.header_row, self.spot.column + 1 + period) if self.runs_across else (self.placed.header_row + 1 + period, self.spot.column)

    def period_cell(self, period: int, is_fixed: bool = False) -> str:
        row, column = self.period_place(period)
        letter = get_column_letter(column)
        return f"${letter}${row}" if is_fixed else f"{letter}${row}" if self.runs_across else f"${letter}{row}"

    def reached_text(self, function: str, name: str, period: int) -> str:
        address = self.assumptions.address(name)
        self.placed.period_choices[name] = f"{quoted(self.spot.sheet)}!{self.period_cell(0, True)}:{self.period_cell(len(self.periods) - 1, True)}"
        if function == "in":
            return f"{self.period_cell(period)}={address}"
        return f"ISNUMBER(MATCH({address},{self.period_cell(0, True)}:{self.period_cell(period)},0))"

    def name_place(self, name: str) -> tuple[int, int]:
        line = self.names.index(name)
        return (self.placed.header_row + 1 + line, self.spot.column) if self.runs_across else (self.placed.header_row, self.spot.column + 1 + line)

    def formula(self, name: str, period: int) -> str | None:
        expression = self.lines[name].expression_at(period)
        if period == 0 and any(call.function == "previous" and len(call.arguments) == 1 for call in calls_in(expression)):
            return None
        read_cells: dict[str, Decimal | None] = {}

        def cell_of(other: str) -> str:
            cell = self.cell(other, period) if other in self.lines else self.assumptions.address(other)
            read_cells[cell] = self.values[(other, period)] if other in self.lines else self.assumptions.value(other)
            return cell

        def call_text(call: Call) -> str | None:
            if call.function in PERIOD_FUNCTIONS:
                return f"IF({self.reached_text(call.function, call.arguments[0].name, period)},{excel_text(call.arguments[1], call_text, cell_of)},0)"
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
        unnamed_periods = distinct(call.arguments[0].name for call in calls_in(expression) if call.function in PERIOD_FUNCTIONS and self.assumptions.value(call.arguments[0].name) is None)
        blank_conditions = [f'{self.assumptions.address(other)}=""' for other in unnamed_periods] + ([f"COUNT({','.join(blank_cells)})<{len(blank_cells)}"] if blank_cells else [])
        return guarded(body, zero_cells, blank_conditions)

    @cached_property
    def totalled(self) -> set[str]:
        expressions = {name: line.expression_at(1) for name, line in self.lines.items()}
        totalled, reached = set(), {name for name, line in self.lines.items() if line.entry.get("total")}
        while reached - totalled:
            totalled |= reached
            reached = {other for name in totalled for _, other in lines_added_up(name, expressions, self.units)}
        return totalled

    def write_totals(self) -> None:
        placed = self.placed
        if not placed.total_row and not placed.total_column:
            return
        word = TOTAL_WORDS[self.language][SUMMED]
        placed.put(*((placed.header_row, placed.total_column) if self.runs_across else (placed.total_row, self.spot.column)), word)
        for name in self.names:
            row, column = self.name_place(name)
            place = (row, placed.total_column) if self.runs_across else (placed.total_row, column)
            values = [value for (other, _), value in self.values.items() if other == name and value is not None]
            if name in self.totalled:
                placed.put(*place, f"=SUM({self.line_range(name)})", self.number_format(name), sum(values, Decimal(0)))
            else:
                placed.put(*place, None)

    def row_comparison(self, text: str, location: str) -> tuple[Binary, str]:
        comparison = parse_mark(text, location, self.names + self.assumptions.names)
        compared = next(iter(referenced_paths(comparison.left)), None)
        unknown = next((name for name in referenced_paths(comparison) if name not in self.lines and name not in self.assumptions.names), None)
        if unknown is not None or compared not in self.lines:
            raise invalid(f"{location}: {(unknown or compared)!r} is not a row of this schedule", location, "start with a row, such as Closing cash < 0")
        return comparison, compared

    def value_in(self, period: int):
        return lambda name: self.values[(name, period)] if name in self.lines else self.assumptions.value(name)

    def mark(self, declared: dict, comparison: Binary, marked_name: str) -> Mark:
        settled = with_extremes_found(comparison, lambda name: [self.values[(name, period)] for period in range(len(self.periods))])
        marked = [f"{marked_name} {self.periods[period]}" for period in range(len(self.periods)) if evaluate(settled, Scope(value_of=self.value_in(period)))]
        found = Mark(declared["when"], self.line_range(marked_name), f"={self.condition(comparison, lambda name: self.cell(name, 0))}", marked, declared.get("means", NOTICE), len(self.periods))
        return reported(found, self.issues, self.entry["title"])

    def condition(self, comparison: Binary, cell_of: Callable[[str], str]) -> str:
        cells = {name: cell_of(name) if name in self.lines else self.assumptions.address(name) for name in distinct(referenced_paths(comparison))}
        return f"AND({','.join(f'ISNUMBER({cell})' for cell in cells.values())},{excel_text(comparison, extreme_text(lambda name: [self.cell(name, period) for period in range(len(self.periods))]), cells.get)})"

    def result_names(self) -> list[str]:
        read = {name for line in self.lines.values() for name in same_period_names(line.expression)}
        return [name for name in self.names if name not in read]

    def default_series(self) -> tuple[str, ...]:
        results = self.result_names() or list(self.names)
        return tuple(name for name in results if self.units[name] == self.units[results[0]])

    def spoken_beneath(self) -> None:
        return None

    def spoken(self) -> SpokenView:
        labels = [cell_name(*self.period_place(period)) for period in range(len(self.periods))]
        return SpokenView([labels], [str(period) for period in self.periods], {name: self.figures(name) for name in self.names})

    def figures(self, name: str) -> Figures:
        places = [self.place(name, period) for period in range(len(self.periods))]
        row, column = self.name_place(name)
        total = (row, self.placed.total_column) if self.runs_across else (self.placed.total_row, column)
        return Figures([cell_name(*place) for place in places], [self.values[(name, period)] for period in range(len(self.periods))], self.units[name], self.number_format(name), (cell_name(*total), self.placed.values[total]) if total in self.placed.values else None)

    def plot(self, kind: str) -> Plot:
        categories = [cell_name(*self.period_place(period)) for period in range(len(self.periods))]
        expressions = {name: line.expression_at(1) for name, line in self.lines.items()}
        series = [Series(name, cell_name(*self.name_place(name)), [self.placed.point(*self.place(name, period)) for period in range(len(self.periods))], self.units[name], carries=frozenset(carried_lines(Path(name), expressions))) for name in self.names]
        return Plot(categories, series, True, False, False, self.default_series())


def down_the_sheet(level: LineLevel) -> LineLevel:
    return {DETAIL: DETAIL, RESULT: RESULT, TOTAL: RESULT}.get(level, LINE)
