from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from openpyxl.utils import get_column_letter

from schemas.expression import Binary, Call, Path, Scope, evaluate, parse_expression, referenced_paths
from sheet.declared.formula_language import parse_mark
from sheet.declared.measures import Attribute, Measure
from sheet.declared.member_order import cut_short, in_reading_order, is_sequence, is_year
from sheet.declared.hierarchy import LINE, TOTAL
from sheet.declared.placed import TOTAL_WORDS, Mark, Placed, Spot, caption_text, cell_name, comparison_label, marked_partial, shortened_list
from sheet.declared.plots import BAR_KINDS, Plot, Point, Series
from sheet.declared.source_tables import Column, SourceTable, distinct, invalid
from sheet.declared.units import DAY_FORMAT, NumberFormat, Unit, computed_decimals, declared_unit, number_format, shared_unit, unit_label
from sheet.declared.view_formulas import SHEET_FUNCTIONS, change_formula, combined_formula, combined_text, criterion, denominators, excel_text, given_criterion, guarded, is_complete, result_unit, share_formula, values_count
from sheet.declared.vocabulary import COUNTED, NOTICE, SUMMED
from sheet.sheet_definitions import COMPARISON_LEFT_BLANK


BLANK_MEMBER = {"ko": "(미기재)", "en": "(blank)"}
PARTIAL_NOTES = {"ko": "* 주어진 값만 계산했습니다. 주어지지 않은 값: {labels}", "en": "* Only the values given are counted in. Not given: {labels}"}
CHANGE_FUNCTIONS = ("change", "percentChange")
SHARE = Unit("percent")


@dataclass(frozen=True)
class BaseColumn:
    member: object
    measure: Measure
    is_member: bool


class ViewContext:
    def __init__(self, compiler, entry: dict, location: str, spot: Spot, has_group_row: bool):
        self.compiler = compiler
        self.spot = spot
        self.language = compiler.language
        self.entry = entry
        self.location = location
        self.table = compiler.table_for(entry, location)
        self.rows = [self.dimension(name, f"{location}.rows") for name in entry["rows"]]
        self.across = self.dimension(entry["columns"], f"{location}.columns") if entry.get("columns") else None
        self.expressions = [parse_expression(added["expression"], f"{location}.add[{index}].expression", self.known_names()) for index, added in enumerate(entry.get("add") or [])]
        self.measures = self.declared_measures()
        self.members_across = self.ordered_members(self.across, self.source_order) if self.across else []
        self.combinations = self.ordered_combinations()
        self.shared_unit = shared_unit(measure.unit for measure in self.measures if not measure.has_mixed_units)
        self.placed = self.placement(has_group_row)
        self.added_columns: dict[str, int] = {}
        self.added_units: dict[str, Unit] = {}

    def known_names(self) -> tuple[str, ...]:
        return tuple(column.name for table in self.compiler.tables for column in table.columns) + self.compiler.assumptions.names

    def dimension(self, name: str, location: str) -> Column:
        column = self.table.named(name)
        if column is None:
            raise invalid(f"{location}: table {self.table.name!r} has no column {name!r}; it has {', '.join(column.name for column in self.table.columns)}", location)
        if column.role != "dimension":
            raise invalid(f"{location}: {name!r} is a measure, and this place takes a dimension", location)
        return column

    def measure(self, name: str, location: str) -> Measure:
        dimensions = [column.name for column in [*self.rows, *([self.across] if self.across else [])]]
        sharing = [self.table] + [table for table in self.compiler.tables if table is not self.table and all(table.named(dimension) for dimension in dimensions)]
        found = next(((table, table.named(name)) for table in sharing if table.named(name)), None)
        if found is None:
            raise invalid(f"{location}: table {self.table.name!r} has no column {name!r}; it has {', '.join(column.name for column in self.table.columns)}", location, "name a measure of the view's table, or of a table that has the view's rows as a column of its own")
        if found[1].role != "measure":
            return self.attribute(*found, location)
        return Measure(*found, self.compiler.assumptions)

    def attribute(self, table: SourceTable, column: Column, location: str) -> Attribute:
        attribute = Attribute(table, column, self.compiler.assumptions)
        if self.across is not None:
            raise invalid(f"{location}: {column.name!r} is a dimension, and the cells of a view with columns show a measure", location)
        if attribute.key_among(self.rows) is None:
            raise invalid(f"{location}: {column.name!r} has several values for one {self.rows[-1].name}, so no single one can stand beside it", location, f"put {column.name!r} in rows after {self.rows[-1].name!r}, or leave it out")
        return attribute

    def declared_measures(self) -> list[Measure]:
        if self.across is None:
            if not self.entry.get("measures"):
                raise invalid(f"{self.location}.measures: a view without columns names its measures", f"{self.location}.measures")
            return [self.measure(name, f"{self.location}.measures") for name in self.entry["measures"]]
        named = self.entry.get("measure") or next(iter(self.entry.get("measures") or []), None)
        if not named or len(self.entry.get("measures") or []) > 1:
            raise invalid(f"{self.location}.measure: a view with columns names the one measure its cells show", f"{self.location}.measure")
        return [self.measure(named, f"{self.location}.measure")]

    def source_order(self, members: list, size_of) -> list:
        return in_reading_order(members, size_of) if is_sequence(members) else members

    def ordered_members(self, dimension: Column, ordering, fixed: dict | None = None, members: list | None = None) -> list:
        every_member = [member for member in self.table.members(dimension.name) if member is not None]
        present = every_member if members is None else members
        named = [member for member in present if member is not None]
        blank = [None] if None in (self.table.members(dimension.name) if members is None else members) else []
        if dimension.keeps_order:
            return named + blank
        if is_sequence(every_member):
            return in_reading_order(named, None) + blank
        if self.leading_measure is None:
            return named + blank
        return ordering(named, lambda member: self.leading_measure.value({**(fixed or {}), dimension.name: member})) + blank

    @property
    def leading_measure(self) -> Measure | None:
        return next((measure for measure in self.measures if not isinstance(measure, Attribute)), None)

    def row_ordering(self, dimension: Column):
        is_compared = any(isinstance(expression, Call) and expression.function in CHANGE_FUNCTIONS and expression.arguments[1] == Path(dimension.name) for expression in self.expressions)
        return self.source_order if is_compared or self.leading_measure is not None and self.leading_measure.has_mixed_units else in_reading_order

    def ordered_combinations(self) -> list[tuple]:
        names = tuple(column.name for column in self.rows)
        every_combination = distinct(combination for table in distinct_tables(self.measures, self.table) for combination in table.combinations(names))
        return self.ordered_below((), every_combination)

    def ordered_below(self, outer: tuple, combinations: list[tuple]) -> list[tuple]:
        level = len(outer)
        if level == len(self.rows):
            return [outer]
        within = [combination for combination in combinations if combination[:level] == outer]
        fixed = {column.name: member for column, member in zip(self.rows, outer)}
        members = self.ordered_members(self.rows[level], self.row_ordering(self.rows[level]), fixed, distinct(combination[level] for combination in within))
        return [combination for member in members for combination in self.ordered_below((*outer, member), within)]

    def placement(self, has_group_row: bool) -> Placed:
        shares = [expression.arguments[1].name for expression in self.expressions if isinstance(expression, Call) and expression.function == "share" and isinstance(expression.arguments[1], Path)]
        base = [BaseColumn(member, self.measures[0], True) for member in self.members_across] if self.across else [BaseColumn(measure.name, measure, False) for measure in self.measures]
        across_name = self.across.name if self.across else None
        header_row = self.spot.caption_row + 1 + self.spot.rows_for_charts + int(has_group_row)
        body_rows = [header_row + 1 + index for index in range(len(self.combinations))]
        has_a_total = any(measure.has_a_total and measure.unit_of({}) is not None for measure in self.measures)
        needs_total_row = bool(self.entry.get("totals")) and has_a_total or any(share != across_name for share in shares)
        needs_total_column = self.across is not None and (self.has_total_column() or across_name in shares)
        total_row = body_rows[-1] + 1 if needs_total_row and body_rows else None
        unit = unit_label(self.shared_unit, self.language) if self.shared_unit else ""
        return Placed(
            self.spot, self.entry["title"], caption_text(self.language, unit, self.mark_labels()), unit, header_row, body_rows,
            total_row=total_row,
            label_count=len(self.rows), base_columns=base,
            total_column=self.spot.column + len(self.rows) + len(base) if needs_total_column else None,
            group_row=header_row - 1 if has_group_row else None,
            has_even_columns=self.across is not None,
            row_levels=dict.fromkeys(body_rows, LINE) | ({total_row: TOTAL} if total_row else {}),
        )

    def mark_labels(self) -> list[str]:
        names = self.known_names() + tuple(added["name"] for added in self.entry.get("add") or [])
        return [comparison_label(mark["when"], parse_mark(mark["when"], location, names)) for mark, location in self.declared_marks()]

    def declared_marks(self) -> list[tuple[dict, str]]:
        return [(mark, f"{self.location}.marks[{index}].when") for index, mark in enumerate(self.entry.get("marks") or [])]

    def has_total_column(self) -> bool:
        if self.entry.get("totalColumn") is not None:
            return bool(self.entry["totalColumn"])
        are_years = all(is_year(member) for member in self.members_across)
        return bool(self.entry.get("totals")) and not self.expressions and not are_years and len(self.members_across) > 1

    def write(self) -> None:
        placed = self.placed
        for column, dimension in zip(placed.label_columns, self.rows):
            placed.put(placed.header_row, column, dimension.name)
        for position, base in enumerate(placed.base_columns):
            placed.put(placed.header_row, self.base_index(position), self.member_text(base.member) if base.is_member else self.measure_label(base.measure))
        if placed.total_column:
            placed.put(placed.header_row, placed.total_column, self.total_word())
        for row, combination in zip(placed.body_rows, self.combinations):
            for column, member in zip(placed.label_columns, combination):
                placed.put(row, column, self.member_text(member))
        if placed.total_row:
            for column in placed.label_columns:
                placed.put(placed.total_row, column, self.total_word() if column == placed.first_column else None)
        self.write_measures()
        placed.plot = self.plot

    def measure_label(self, measure: Measure) -> str:
        return measure.name if measure.unit == self.shared_unit else measure.table.header(measure.column)

    def write_measures(self) -> None:
        places = [(row, self.base_index(position), base.measure) for row in self.placed.rows_with_total for position, base in enumerate(self.placed.base_columns)]
        places += [(row, self.placed.total_column, self.measures[0]) for row in self.placed.rows_with_total if self.placed.total_column]
        for measure in self.measures:
            own = [(row, column) for row, column, other in places if other is measure]
            if isinstance(measure, Attribute):
                self.write_attribute(measure, own)
                continue
            shown = {place: measure.unit_of(self.members_at(*place)) for place in own if measure.has_a_total or not self.is_total(*place)}
            decimals = {unit: measure.decimals(unit, [value for place, other in shown.items() if other == unit and (value := measure.value(self.members_at(*place))) is not None]) for unit in set(shown.values()) if unit is not None}
            fallback = next(iter(decimals), measure.unit)
            has_empty_cells = any(not measure.given(self.members_at(*place)) for place in own)
            for place in own:
                self.write_measure(place, measure, shown.get(place) or (fallback if place in shown and not measure.given(self.members_at(*place)) else None), decimals, has_empty_cells)

    def write_measure(self, place: tuple[int, int], measure: Measure, unit: Unit | None, decimals: dict, has_empty_cells: bool) -> None:
        if unit is None:
            self.placed.put(*place, None)
            return
        members = self.members_at(*place)
        is_partial = measure.is_partial(members)
        self.put_marked(*place, self.measure_formula(measure, *place, has_empty_cells), measure.format(unit, decimals.get(unit, 0)), measure.value(members), is_partial)

    def measure_formula(self, measure: Measure, row: int, column: int, has_empty_cells: bool) -> str:
        if measure.ratio is not None:
            return f'=IFERROR({self.ratio_text(measure, row, column)},"")'
        combined = combined_formula if has_empty_cells else lambda *parts: f"={combined_text(*parts)}"
        return combined(measure.range, self.criteria_at(measure, row, column), measure.combine, given_criterion(measure.column))

    def ratio_text(self, measure: Measure, row: int, column: int) -> str:
        parts = measure.parts

        def cell_of(name: str) -> str:
            if name not in parts:
                return self.compiler.assumptions.address(name)
            if self.across is None and self.measure_named(name) is not None:
                return cell_name(row, self.column_of(self.measure_named(name)))
            if parts[name].ratio is not None:
                return f"({self.ratio_text(parts[name], row, column)})"
            return combined_text(parts[name].range, self.criteria_at(measure, row, column), parts[name].combine)

        return excel_text(measure.ratio, lambda call: None, cell_of)

    def write_attribute(self, attribute: Attribute, places: list[tuple[int, int]]) -> None:
        key = attribute.key_among(self.rows)
        label = get_column_letter(self.placed.label_columns[self.rows.index(key)])
        keeps_blank = '&""' if attribute.column.type == "text" and attribute.records_missing() else ""
        for row, column in places:
            self.placed.text_columns.add(column)
            stated = None if self.is_total(row, column) else attribute.stated(self.members_at(row, column))
            if stated is None:
                self.placed.put(row, column, None)
                continue
            self.placed.put(row, column, f"=INDEX({attribute.range},MATCH(${label}{row},{attribute.table.range(key.name)},0)){keeps_blank}", DAY_FORMAT if attribute.column.type == "date" else None)
            self.placed.texts[(row, column)] = stated

    def is_total(self, row: int, column: int) -> bool:
        return row == self.placed.total_row or column == self.placed.total_column

    def member_text(self, member: object) -> object:
        return BLANK_MEMBER[self.language] if member is None else member

    def total_word(self) -> str:
        words = {TOTAL_WORDS[self.language][measure.combine] for measure in self.measures if measure.has_a_total and measure.ratio is None}
        return next(iter(words)) if len(words) == 1 else TOTAL_WORDS[self.language]["several"]

    def base_index(self, position: int) -> int:
        return self.placed.base_indexes[position]

    def base_at(self, column: int | None) -> BaseColumn | None:
        return self.placed.base_columns[column - self.placed.base_indexes.start] if column in self.placed.base_indexes else None

    def row_members(self, row: int) -> dict:
        if row == self.placed.total_row:
            return {}
        return {column.name: member for column, member in zip(self.rows, self.combinations[self.placed.body_rows.index(row)])}

    def members_at(self, row: int, column: int | None) -> dict:
        base = self.base_at(column)
        return self.row_members(row) | ({self.across.name: base.member} if base is not None and base.is_member else {})

    def criteria_at(self, measure: Measure, row: int, column: int | None) -> list[tuple[str, str]]:
        base = self.base_at(column)
        down = [(measure.table.range(name), criterion(member, f"${get_column_letter(column_of_label)}{row}")) for column_of_label, (name, member) in zip(self.placed.label_columns, self.row_members(row).items())]
        across = [(measure.table.range(self.across.name), criterion(base.member, f"{get_column_letter(column)}${self.placed.header_row}"))] if base is not None and base.is_member else []
        return down + across

    def put_marked(self, row: int, column: int, formula: str, shown_as: NumberFormat, value: Decimal | None, is_partial: bool) -> None:
        self.placed.put(row, column, formula, marked_partial(shown_as) if is_partial else shown_as, value)
        if is_partial:
            self.placed.partial.add((row, column))

    def add_column(self, entry: dict, location: str) -> None:
        expression = self.expressions[(self.entry.get("add") or []).index(entry)]
        if isinstance(expression, Call) and expression.function in (*CHANGE_FUNCTIONS, "share"):
            self.add_function_columns(entry, expression, f"{location}.expression")
            return
        if self.across is not None:
            raise invalid(f"{location}.expression: a view with columns adds only percentChange, change or share; arithmetic over measures belongs in a view with measures", f"{location}.expression")
        self.add_arithmetic_column(entry, expression, f"{location}.expression")

    def add_function_columns(self, entry: dict, expression: Call, location: str) -> None:
        if not all(isinstance(argument, Path) for argument in expression.arguments):
            raise invalid(f"{location}: {expression.function} takes a measure and a dimension", location)
        measure = self.measure(expression.arguments[0].name, location)
        dimension = self.dimension(expression.arguments[1].name, location).name
        targets = [self.base_index(position) for position, base in enumerate(self.placed.base_columns) if base.is_member or base.measure.name == measure.name]
        is_across = self.across is not None and dimension == self.across.name
        if not is_across and dimension not in [column.name for column in self.rows]:
            raise invalid(f"{location}: {dimension!r} is neither this view's columns nor one of its rows", location)
        if expression.function == "share":
            self.add_shares(entry, targets, is_across)
        elif is_across:
            self.add_changes(entry, expression.function, dimension, [(current, {row: (row, previous) for row in self.placed.rows_with_total}) for previous, current in zip(targets, targets[1:])])
        else:
            self.add_changes(entry, expression.function, dimension, [(target, {row: (previous, target) for row, previous in self.previous_rows(dimension).items()}) for target in targets])

    def next_free_column(self) -> int:
        return self.placed.last_column + 1

    def put_added_header(self, entry: dict, target: int, is_several: bool) -> int:
        placed, column = self.placed, self.next_free_column()
        if not is_several:
            placed.put(placed.header_row, column, entry["name"])
            self.added_columns[entry["name"]] = column
            return column
        placed.put(placed.header_row, column, placed.cells[(placed.header_row, target)])
        group = next((group for group in placed.groups if group["name"] == entry["name"] and group["last"] + 1 == column), None)
        if group is None:
            group = {"name": entry["name"], "first": column, "last": column}
            placed.groups.append(group)
        group["last"] = column
        if placed.group_row is not None:
            placed.put(placed.group_row, group["first"], entry["name"])
        return column

    def add_shares(self, entry: dict, targets: list[int], is_across: bool) -> None:
        for target in targets:
            column = self.put_added_header(entry, target, len(targets) > 1)
            for row in self.placed.rows_with_total:
                whole = (row, self.placed.total_column) if is_across else (self.placed.total_row, target)
                part_value, whole_value = self.placed.values.get((row, target)), self.placed.values.get(whole)
                share = part_value / whole_value if part_value is not None and whole_value else None
                self.put_marked(row, column, share_formula(cell_name(row, target), cell_name(*whole)), number_format(SHARE, computed_decimals(SHARE, [])), share, bool({(row, target), whole} & self.placed.partial))

    def previous_rows(self, dimension: str) -> dict[int, int]:
        level = [column.name for column in self.rows].index(dimension)
        order = distinct(combination[level] for combination in self.combinations)
        ordered = self.ordered_members(self.rows[level], self.source_order, None, order)
        row_of = dict(zip(self.combinations, self.placed.body_rows))
        previous = {}
        for combination, row in row_of.items():
            position = ordered.index(combination[level])
            earlier = (*combination[:level], ordered[position - 1], *combination[level + 1:]) if position else None
            if earlier in row_of:
                previous[row] = row_of[earlier]
        return previous

    def add_changes(self, entry: dict, function: str, dimension: str, comparisons: list[tuple[int, dict]]) -> None:
        for target, previous_places in comparisons:
            measure = self.base_at(target).measure
            values = {row: self.change(measure, function, dimension, (row, target), place) for row, place in previous_places.items()}
            unit = SHARE if function == "percentChange" else measure.unit
            text = number_format(unit, computed_decimals(unit, [value for value in values.values() if value is not None], 0 if function == "percentChange" else measure.decimals(unit, [])))
            column = self.put_added_header(entry, target, len(comparisons) > 1)
            for row in self.placed.rows_with_total:
                place = previous_places.get(row)
                conditions = self.comparable_conditions(measure, dimension, (row, target), place) if place else None
                self.placed.put(row, column, None if conditions is None else change_formula(function, cell_name(row, target), cell_name(*place), conditions), text, values.get(row))
            self.report_uneven(entry, measure, dimension, target, previous_places)

    def change(self, measure: Measure, function: str, dimension: str, current: tuple[int, int], previous: tuple[int, int]) -> Decimal | None:
        now, before = self.placed.values.get(current), self.placed.values.get(previous)
        if now is None or before is None or {current, previous} & self.placed.partial or self.covers_unevenly(measure, dimension, current, previous):
            return None
        if function == "change":
            return now - before
        return now / before - 1 if before else None

    def comparable_conditions(self, measure: Measure, dimension: str, current: tuple[int, int], previous: tuple[int, int]) -> list[str] | None:
        if self.covers_unevenly(measure, dimension, current, previous):
            return None
        return [is_complete(measure.table, measure.column, self.criteria_at(measure, *place)) for place in (current, previous)]

    def covers_unevenly(self, measure: Measure, dimension: str, current: tuple[int, int], previous: tuple[int, int]) -> bool:
        now, before = self.members_at(*current), self.members_at(*previous)
        return bool({now[dimension], before[dimension]} & self.members_cut_short(measure.table, dimension, set(now)))

    def members_cut_short(self, table: SourceTable, dimension: str, fixed: set) -> set:
        members = [member for member in table.members(dimension) if member is not None]
        summed_away = [column.name for column in table.dimensions if column.name not in fixed]
        return {short for other in summed_away for short in cut_short({member: [part for part in distinct(table.rows[position][table.index(other)] for position in table.rows_where({dimension: member})) if part is not None] for member in members})}

    def report_uneven(self, entry: dict, measure: Measure, dimension: str, target: int, previous_places: dict) -> None:
        uneven = [self.place_label(row, target) for row, place in previous_places.items() if {(row, target), place} <= set(self.placed.values) and self.covers_unevenly(measure, dimension, (row, target), place)]
        if uneven and (self.placed.group_row or not self.placed.groups):
            self.compiler.issues.append(COMPARISON_LEFT_BLANK.issue(f"{self.entry['title']}: {entry['name']} is blank for {shortened_list(uneven, 'en')}, because the records on one side of that comparison cover fewer periods than on the other", self.entry["title"]))

    def place_label(self, row: int, column: int) -> str:
        base = self.base_at(column)
        members = [str(self.member_text(member)) for member in self.row_members(row).values()] or [self.total_word()]
        return " ".join([*members, *([str(self.member_text(base.member))] if base is not None and base.is_member else [])])

    def add_arithmetic_column(self, entry: dict, expression, location: str) -> None:
        names = distinct(referenced_paths(expression))
        self.require_arithmetic(expression, names, location)
        inferred = result_unit(expression, self.unit_of_name) or Unit("quantity")
        unit = declared_unit(entry["type"], inferred.name) if entry.get("type") else inferred
        own = [self.measure_named(name) for name in names if self.measure_named(name)]
        values = {row: self.arithmetic_value(expression, own, row) for row in self.placed.rows_with_total}
        given = max((measure.decimals(measure.unit, []) for measure in own if measure.unit.type == unit.type and unit.type != "percent"), default=0)
        text = number_format(unit, computed_decimals(unit, [value for value in values.values() if value is not None], given))
        column = self.next_free_column()
        self.placed.put(self.placed.header_row, column, entry["name"])
        self.added_columns[entry["name"]] = column
        self.added_units[entry["name"]] = unit
        for row in self.placed.rows_with_total:
            is_partial = any((row, self.column_of(measure)) in self.placed.partial for measure in own) and values[row] is not None
            self.put_marked(row, column, self.arithmetic_formula(expression, own, names, row), text, values[row], is_partial)

    def require_arithmetic(self, expression, names: list[str], location: str) -> None:
        for name in names:
            if self.measure_named(name) is None and name not in self.compiler.assumptions.names:
                self.measure(name, location)
                raise invalid(f"{location}: {name!r} is not one of this view's measures", location)
        misplaced = next((function for function in called_functions(expression) if function not in SHEET_FUNCTIONS), None)
        if misplaced is not None:
            raise invalid(f"{location}: {misplaced}() does not belong in arithmetic over measures", location)

    def measure_named(self, name: str) -> Measure | None:
        return next((measure for measure in self.measures if measure.name == name), None)

    def unit_of_name(self, name: str) -> Unit:
        if name in self.added_units:
            return self.added_units[name]
        measure = self.measure_named(name)
        return measure.unit if measure is not None else self.compiler.assumptions.unit(name)

    def column_of(self, measure: Measure) -> int:
        return self.base_index(self.measures.index(measure))

    def counts_absent_as_zero(self, measure: Measure, own: list[Measure]) -> bool:
        return measure.table is self.table and measure.combine in (SUMMED, COUNTED) and any(other.table is not self.table for other in own)

    def arithmetic_value(self, expression, own: list[Measure], row: int) -> Decimal | None:
        by_name = {measure.name: self.placed.values.get((row, self.column_of(measure)), Decimal(0) if self.counts_absent_as_zero(measure, own) else None) for measure in own}
        if any(value is None for value in by_name.values()) or not self.covers_same_records(own, row):
            return None
        return evaluate(expression, Scope(value_of=lambda name: by_name[name] if name in by_name else self.compiler.assumptions.value(name)))

    def covers_same_records(self, own: list[Measure], row: int) -> bool:
        return all(len({len(measure.given(self.row_members(row))) for measure in own if measure.table is table}) == 1 for table in distinct_tables(own))

    def arithmetic_formula(self, expression, own: list[Measure], names: list[str], row: int) -> str:
        cells = {measure.name: cell_name(row, self.column_of(measure)) for measure in own}
        absent_as_zero = {measure.name for measure in own if self.counts_absent_as_zero(measure, own)}

        def cell_of(name: str) -> str:
            if name in absent_as_zero:
                return f"N({cells[name]})"
            return cells[name] if name in cells else self.compiler.assumptions.address(name)

        needed = [cell for name, cell in cells.items() if name not in absent_as_zero] + [self.compiler.assumptions.address(name) for name in names if name not in cells and self.compiler.assumptions.value(name) is None]
        conditions = [f"COUNT({','.join(needed)})<{len(needed)}"] if needed else []
        for table in distinct_tables(own):
            counts = [values_count(measure.range, self.criteria_at(measure, row, None), given_criterion(measure.column)) for measure in own if measure.table is table]
            conditions += [f"{count}<>{counts[0]}" for count in counts[1:]]
        zero_cells = [excel_text(denominator, lambda call: None, cell_of) for denominator in denominators(expression)]
        return guarded(excel_text(expression, lambda call: None, cell_of), zero_cells, conditions)

    def finish(self) -> None:
        self.placed.marks = [self.mark(mark, location) for mark, location in self.declared_marks()]
        if self.placed.partial:
            row = self.placed.last_row + 1
            self.placed.note_rows.append(row)
            self.placed.put(row, self.placed.first_column, PARTIAL_NOTES[self.language].format(labels=", ".join(self.values_not_given())))

    def values_not_given(self) -> list[str]:
        measures_missing = {}
        for measure in self.measures:
            measures_missing.setdefault(measure.records_missing(), []).append(measure.name)
        return [f"{', '.join(distinct(names))} ({shortened_list(list(records), self.language)})" for records, names in measures_missing.items() if records]

    def mark(self, declared: dict, location: str) -> Mark:
        comparison = parse_mark(declared["when"], location, self.known_names() + tuple(self.added_columns))
        names = distinct(referenced_paths(comparison))
        columns = self.marked_columns(comparison, location)
        in_view = {name: self.column_named(name) for name in names if self.column_named(name) and self.across is None}
        for name in names:
            if name not in in_view and name not in self.compiler.assumptions.names and not (self.across is not None and name == self.measures[0].name):
                raise invalid(f"{location}: {name!r} is neither a column of this view nor an assumption", location, "compare a view's column with a number, an assumption, or another column of a view that has measures and no columns")
        rows = self.placed.rows_with_total if len(in_view) > 1 else self.placed.body_rows
        first, last = (rows[0], columns[0]), (rows[-1], columns[-1])

        def cell_of(name: str, place: tuple[int, int]) -> str:
            return cell_name(place[0], in_view.get(name, place[1])) if name not in self.compiler.assumptions.names else self.compiler.assumptions.address(name)

        given = [f'{cell_of(name, first)}<>""' if isinstance(self.measure_named(name), Attribute) else f"ISNUMBER({cell_of(name, first)})" for name in names]
        condition = excel_text(comparison, lambda call: None, lambda name: cell_of(name, first))
        marked = [self.place_label(row, column) for row in rows for column in columns if evaluate(comparison, Scope(value_of=lambda name: self.compiler.assumptions.value(name) if name in self.compiler.assumptions.names else self.placed.shown_values.get((row, in_view.get(name, column)))))]
        return Mark(declared["when"], f"{cell_name(*first)}:{cell_name(*last)}", f"=AND({','.join(given)},{condition})", marked, declared.get("means", NOTICE))

    def column_named(self, name: str) -> int | None:
        measure = self.measure_named(name)
        return self.column_of(measure) if measure is not None else self.added_columns.get(name)

    def marked_columns(self, comparison: Binary, location: str) -> list[int]:
        leading = next(iter(referenced_paths(comparison.left)), None)
        if self.across is not None and leading == self.measures[0].name:
            return [self.base_index(position) for position in range(len(self.placed.base_columns))]
        column = self.column_named(leading) if leading and self.across is None else None
        if column is None:
            raise invalid(f"{location}: {leading!r} is not a column of this view, and the cells a mark colors are the ones it names first", location, "start with the measure or added column to mark, such as Actual > Budget")
        return [column]

    def plot(self, kind: str) -> Plot:
        if self.across is None and len(self.rows) == 2 and len(self.measures) == 1 and kind in BAR_KINDS and not all(self.is_periodic(column) for column in self.rows):
            return self.plot_by_inner_member()
        labels = [self.category_label(row) for row in self.placed.body_rows]
        if kind == "pie" and self.across is not None:
            series = [Series(self.entry["title"], f'"{self.measures[0].name}"', [self.row_total_point(row) for row in self.placed.body_rows])]
        else:
            series = [self.base_series(position) for position, base in enumerate(self.placed.base_columns) if not isinstance(base.measure, Attribute)]
        return Plot(labels, series, self.is_periodic(self.rows[-1]), self.across is not None and self.is_periodic(self.across), self.measures[0].combine in (SUMMED, COUNTED))

    def is_periodic(self, column: Column) -> bool:
        return is_sequence([member for member in self.table.members(column.name) if member is not None])

    def base_series(self, position: int) -> Series:
        column = self.base_index(position)
        base = self.placed.base_columns[position]
        return Series(self.member_text(base.member), cell_name(self.placed.header_row, column), [self.placed.point(row, column) for row in self.placed.body_rows], base.measure.unit)

    def row_total_point(self, row: int) -> Point:
        if self.placed.total_column:
            return self.placed.point(row, self.placed.total_column)
        first, last = self.base_index(0), self.base_index(len(self.placed.base_columns) - 1)
        value = self.measures[0].value(self.row_members(row))
        is_partial = any((row, column) in self.placed.partial for column in range(first, last + 1))
        return Point(f"SUM({cell_name(row, first)}:{cell_name(row, last)})", value, self.placed.formats.get((row, first)), is_partial)

    def category_label(self, row: int) -> str:
        return '&" "&'.join(self.label_text(cell_name(row, index), column) for index, column in zip(self.placed.label_columns, self.rows))

    def label_text(self, cell: str, column: Column) -> str:
        return f'TEXT({cell},"yyyy-mm-dd")' if any(hasattr(member, "isoformat") for member in self.table.members(column.name)) else cell

    def plot_by_inner_member(self) -> Plot:
        column = self.base_index(0)
        row_of = dict(zip(self.combinations, self.placed.body_rows))
        outer = distinct(combination[0] for combination in self.combinations)
        inner = self.ordered_members(self.rows[1], self.source_order)
        labels = [self.label_text(cell_name(next(row for combination, row in row_of.items() if combination[0] == member), self.placed.label_columns[0]), self.rows[0]) for member in outer]
        series = [Series(self.member_text(member), cell_name(next(row for combination, row in row_of.items() if combination[1] == member), self.placed.label_columns[1]), [self.placed.point(row_of[(first, member)], column) if (first, member) in row_of else Point() for first in outer], self.measures[0].unit) for member in inner]
        return Plot(labels, series, self.is_periodic(self.rows[0]), self.is_periodic(self.rows[1]), self.measures[0].combine in (SUMMED, COUNTED))


def distinct_tables(measures: list[Measure], first: SourceTable | None = None) -> list[SourceTable]:
    tables = [first] if first is not None else []
    for measure in measures:
        if not any(measure.table is table for table in tables):
            tables.append(measure.table)
    return tables


def called_functions(expression) -> list[str]:
    if isinstance(expression, Call):
        return [expression.function, *(function for argument in expression.arguments for function in called_functions(argument))]
    if isinstance(expression, Binary):
        return called_functions(expression.left) + called_functions(expression.right)
    return called_functions(expression.operand) if hasattr(expression, "operand") else []
