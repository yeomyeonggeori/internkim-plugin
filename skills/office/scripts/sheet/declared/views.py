from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import zip_longest

from openpyxl.utils import get_column_letter

from schemas.expression import Call, Path, parse_expression, referenced_paths
from sheet.declared.comparisons import CHANGE_FUNCTIONS, SHARE_FUNCTION, add_comparisons
from sheet.declared.hierarchy import LINE, TOTAL, LineLevel, list_levels
from sheet.declared.measures import Attribute, Measure
from sheet.declared.member_order import in_reading_order, is_sequence, is_year
from sheet.declared.moments import moment_format
from sheet.declared.places import Place
from sheet.declared.placed import TOTAL_WORDS, Placed, Spot, cell_name, marked_partial, shortened_list
from sheet.declared.sentences import Figures, SpokenView
from sheet.declared.source_tables import Column, SourceTable, distinct, invalid
from sheet.declared.units import NumberFormat, Unit, caption_unit, header_with_unit, shared_unit
from sheet.declared.view_formulas import combined_formula, combined_text, criterion, excel_text, given_criterion
from sheet.declared.view_marks import marks_of
from sheet.declared.view_plots import plot_of
from sheet.declared.vocabulary import SUMMED


BLANK_MEMBER = {"ko": "(미기재)", "en": "(blank)"}
STEP_WORDS = {"ko": "항목", "en": "Item"}
PARTIAL_NOTES = {"ko": ("* 주어진 값만 계산했습니다.", "주어지지 않은 값: {labels}"), "en": ("* Only the values given are counted in.", "Not given: {labels}")}

ROUNDED_NOTES = {"ko": "금액은 반올림해 보여 주므로, 줄을 더한 값이 합계와 조금 다를 수 있습니다.", "en": "Amounts are shown rounded, so the lines may not add up to the total exactly."}


@dataclass(frozen=True)
class Shown:
    measure: Measure
    fixed: tuple[tuple[str, object, str], ...]
    is_total: bool

    @property
    def members(self) -> dict[str, object]:
        return {dimension: member for dimension, member, _ in self.fixed}

    @property
    def criteria(self) -> list[tuple[str, str]]:
        return [(self.measure.table.range(dimension), criterion(member, cell)) for dimension, member, cell in self.fixed]

    @property
    def is_given(self) -> bool:
        return bool(self.measure.given(self.members))

    @property
    def value(self) -> Decimal | None:
        return self.measure.value(self.members)


class ViewContext:
    def __init__(self, compiler, entry: dict, location: str, spot: Spot, has_group_row: bool):
        self.names = compiler.names
        self.language = compiler.language
        self.issues = compiler.issues
        self.spot = spot
        self.entry = entry
        self.location = location
        self.table: SourceTable = compiler.table_for(entry, location)
        self.inputs = compiler.input_columns(self.table)
        self.computed_from = compiler.computed_from
        self.rate_marks = compiler.rate_marks
        self.members_to_come = compiler.members_to_come(self.table)
        self.rows = [self.dimension(name, f"{location}.rows") for name in entry.get("rows") or []]
        self.across = self.dimension(entry["columns"], f"{location}.columns") if entry.get("columns") else None if self.rows else self.dimension_across()
        self.comparisons = [parse_expression(added["expression"], f"{location}.add[{index}].expression", self.column_names) for index, added in enumerate(entry.get("add") or [])]
        self.measures = self.declared_measures()
        self.members_across = self.ordered_members(self.across, self.source_order, members=self.expected_members(self.across)) if self.across else []
        self.combinations = self.ordered_below((), [(member,) for member in self.expected_members(self.rows[0])] if len(self.rows) == 1 else self.table.combinations(tuple(column.name for column in self.rows)))
        self.shared_unit = shared_unit([measure.unit for measure in self.measures if not measure.has_mixed_units], runs_down=self.is_stepped)
        self.placed = self.placement(has_group_row)
        self.shown = self.shown_cells()

    def expected_members(self, dimension: Column) -> list:
        return distinct([*self.table.members(dimension.name), *self.members_to_come.get(dimension.name, [])])

    @property
    def is_stepped(self) -> bool:
        return not self.rows

    @property
    def is_crossed(self) -> bool:
        return bool(self.rows) and self.across is not None

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.table.columns)

    def dimension_across(self) -> Column | None:
        if self.table.holds_single_figures:
            return None
        found = next(iter(self.table.dimensions), None)
        if found is None:
            raise invalid(f"{self.location}: {self.table.name} has no column that names its rows, so nothing can stand across the top", f"{self.location}.columns")
        return found

    def dimension(self, name: str, location: str) -> Column:
        column = self.table.named(name)
        if column is None:
            raise invalid(f"{location}: table {self.table.name!r} has no column {name!r}; it has {', '.join(self.column_names)}", location)
        if column.role != "dimension":
            raise invalid(f"{location}: {name!r} is a measure, and this place takes a dimension", location)
        return column

    def measure(self, name: str, location: str) -> Measure:
        column = self.table.named(name)
        if column is None:
            raise invalid(f"{location}: table {self.table.name!r} has no column {name!r}; it has {', '.join(self.column_names)}", location, f"name a column of {self.table.name}, or give {self.table.name} a computed column, such as one that adds up another table with sum()")
        return Measure(self.table, column, self.names.assumptions) if column.role == "measure" else self.attribute(column, location)

    def attribute(self, column: Column, location: str) -> Attribute:
        attribute = Attribute(self.table, column, self.names.assumptions)
        if self.is_crossed:
            raise invalid(f"{location}: {column.name!r} is a dimension, and the cells of a view with rows and columns show a measure", location)
        dimensions = self.rows or [self.across]
        if attribute.key_among(dimensions) is None:
            raise invalid(f"{location}: {column.name!r} has several values for one {dimensions[-1].name}, so no single one can stand beside it", location, f"put {column.name!r} in rows after {dimensions[-1].name!r}, or leave it out")
        return attribute

    def declared_measures(self) -> list[Measure]:
        named = distinct([*([self.entry["measure"]] if self.entry.get("measure") else []), *(self.entry.get("measures") or [])])
        if not named:
            raise invalid(f"{self.location}.measures: a view names the measures it shows", f"{self.location}.measures")
        if self.is_crossed and len(named) > 1:
            raise invalid(f"{self.location}.measures: a view with rows and columns shows one measure in its cells, and this one names {', '.join(named)}", f"{self.location}.measures", "leave out rows or columns to show several measures")
        return [self.measure(name, f"{self.location}.measures") for name in named]

    @property
    def leading_measure(self) -> Measure | None:
        return next((measure for measure in self.measures if not isinstance(measure, Attribute)), None)

    def source_order(self, members: list, size_of) -> list:
        return in_reading_order(members, size_of) if is_sequence(members) else members

    def ordered_members(self, dimension: Column, ordering, fixed: dict | None = None, members: list | None = None) -> list:
        every_member = [member for member in self.table.members(dimension.name) if member is not None]
        present = self.table.members(dimension.name) if members is None else members
        named = [member for member in present if member is not None]
        blank = [None] if None in present else []
        if dimension.keeps_order or self.leading_measure is None:
            return named + blank
        if is_sequence(every_member):
            return in_reading_order(named, None) + blank
        return ordering(named, lambda member: self.leading_measure.value({**(fixed or {}), dimension.name: member})) + blank

    def row_ordering(self, dimension: Column):
        is_compared = any(isinstance(expression, Call) and expression.function in CHANGE_FUNCTIONS and expression.arguments[1] == Path(dimension.name) for expression in self.comparisons)
        return self.source_order if is_compared or self.leading_measure.has_mixed_units else in_reading_order

    def ordered_below(self, outer: tuple, combinations: list[tuple]) -> list[tuple]:
        level = len(outer)
        if level == len(self.rows):
            return [outer]
        within = [combination for combination in combinations if combination[:level] == outer]
        fixed = {column.name: member for column, member in zip(self.rows, outer)}
        ordering = self.row_ordering(self.rows[level]) if self.leading_measure is not None else None
        members = self.ordered_members(self.rows[level], ordering, fixed, distinct(combination[level] for combination in within))
        return [combination for member in members for combination in self.ordered_below((*outer, member), within)]

    def placement(self, has_group_row: bool) -> Placed:
        shares = {expression.arguments[1].name for expression in self.comparisons if isinstance(expression, Call) and expression.function == SHARE_FUNCTION and isinstance(expression.arguments[1], Path)}
        unit = caption_unit(self.shared_unit, [(measure.name, measure.unit) for measure in self.measures], self.language)
        has_header = not self.is_stepped or self.across is not None
        header_row = self.spot.header_row(bool(unit)) + int(has_group_row) - int(not has_header)
        body_count = len(self.measures) if self.is_stepped else len(self.combinations)
        body_rows = [header_row + 1 + index for index in range(body_count)]
        base_columns = self.members_across if self.across is not None else self.measures if has_header else [self.table.name]
        across_name = self.across.name if self.across is not None else None
        needs_total_row = not self.is_stepped and (self.has_totals or any(share != across_name for share in shares))
        total_row = body_rows[-1] + 1 if needs_total_row and body_rows else None
        label_count = max(len(self.rows), 1) + self.spot.label_columns_more
        return Placed(
            self.spot, self.entry["title"], unit, header_row, body_rows, total_row,
            label_count=label_count, base_columns=list(base_columns),
            total_column=self.spot.column + label_count + len(base_columns) if self.across is not None and (self.has_total_column or across_name in shares) else None,
            group_row=header_row - int(has_group_row) if has_group_row else None,
            has_even_columns=self.across is not None,
            has_header=has_header,
            language=self.language,
            row_levels=self.step_levels(body_rows) if self.is_stepped else dict.fromkeys(body_rows, LINE) | ({total_row: TOTAL} if total_row else {}),
        )

    @property
    def has_totals(self) -> bool:
        return bool(self.entry.get("totals")) and any(measure.has_a_total and measure.unit_of({}) is not None for measure in self.measures)

    @property
    def has_total_column(self) -> bool:
        are_years = all(is_year(member) for member in self.members_across)
        return self.has_totals and not self.comparisons and not are_years and len(self.members_across) > 1

    def step_levels(self, body_rows: list[int]) -> dict[int, LineLevel]:
        expressions = {measure.name: measure.column.expression for measure in self.measures if measure.column.expression is not None}
        units = {measure.name: measure.unit for measure in self.measures}
        read_in = {name: {other for other in referenced_paths(expression) if other in units} for name, expression in expressions.items()}
        levels = list_levels(expressions, units, read_in)
        return {row: levels.get(measure.name, LINE) for row, measure in zip(body_rows, self.measures)}

    def shown_cells(self) -> dict[tuple[int, int], Shown]:
        columns = [*self.placed.base_indexes, *([self.placed.total_column] if self.placed.total_column else [])]
        return {(row, column): Shown(self.measure_at(row, column), self.fixed_at(row, column), row == self.placed.total_row or column == self.placed.total_column) for row in self.placed.rows_with_total for column in columns}

    def measure_at(self, row: int, column: int) -> Measure:
        if self.is_stepped:
            return self.measures[self.placed.body_rows.index(row)]
        return self.measures[0] if self.is_crossed else self.measures[column - self.placed.base_indexes.start]

    def fixed_at(self, row: int, column: int) -> tuple[tuple[str, object, str], ...]:
        down = () if self.is_stepped or row == self.placed.total_row else tuple((dimension.name, member, f"${get_column_letter(label)}{row}") for dimension, member, label in zip(self.rows, self.combinations[self.placed.body_rows.index(row)], self.placed.label_columns))
        if self.across is None or column == self.placed.total_column:
            return down
        return *down, (self.across.name, self.members_across[column - self.placed.base_indexes.start], f"{get_column_letter(column)}${self.placed.header_row}")

    def write(self) -> Placed:
        self.write_labels()
        for measure in self.measures:
            places = [place for place, shown in self.shown.items() if shown.measure is measure]
            self.write_attribute(measure, places) if isinstance(measure, Attribute) else self.write_measure(measure, places)
        add_comparisons(self)
        self.placed.plot = lambda kind: plot_of(self, kind)
        return self.placed

    def write_labels(self) -> None:
        placed = self.placed
        for label, text in zip(placed.label_columns, [dimension.name for dimension in self.rows] or [STEP_WORDS[self.language]]):
            placed.put(placed.header_row, label, text)
        for column, base in zip(placed.base_indexes, placed.base_columns):
            placed.put(placed.header_row, column, self.member_text(base) if self.across is not None else self.measure_label(base))
            if self.across is None and isinstance(base, Measure) and base.column.case:
                self.put_case_head(column, base)
        if placed.total_column:
            placed.put(placed.header_row, placed.total_column, self.total_word())
        for row, texts in zip(placed.body_rows, [[self.measure_label(measure)] for measure in self.measures] if self.is_stepped else [[self.member_text(member) for member in combination] for combination in self.combinations]):
            for label, text in zip_longest(placed.label_columns, texts):
                placed.put(row, label, text)
        if placed.total_row:
            for label in placed.label_columns:
                placed.put(placed.total_row, label, self.total_word() if label == placed.first_column else None)

    def put_case_head(self, column: int, measure: Measure) -> None:
        placed = self.placed
        placed.put(placed.header_row, column, measure.column.case)
        if not placed.groups or placed.groups[-1]["name"] != measure.column.base:
            placed.groups.append({"name": measure.column.base, "first": column})
            if placed.group_row is not None:
                placed.put(placed.group_row, column, measure.column.base if measure.unit == self.shared_unit else header_with_unit(measure.column.base, measure.unit, self.language))
        placed.groups[-1]["last"] = column

    def member_text(self, member: object) -> object:
        return BLANK_MEMBER[self.language] if member is None else member

    def measure_label(self, measure: Measure) -> str:
        return measure.name if measure.unit == self.shared_unit else measure.table.header(measure.column)

    def total_word(self) -> str:
        words = {TOTAL_WORDS[self.language][measure.combine] for measure in self.measures if measure.has_a_total and measure.ratio is None}
        return next(iter(words)) if len(words) == 1 else TOTAL_WORDS[self.language]["several"]

    def write_measure(self, measure: Measure, places: list[tuple[int, int]]) -> None:
        shown = {place: self.shown[place] for place in places}
        units = {place: cell.measure.unit_of(cell.members) for place, cell in shown.items() if measure.has_a_total or not cell.is_total}
        decimals = {unit: measure.decimals(unit, [shown[place].value for place, other in units.items() if other == unit]) for unit in set(units.values()) if unit is not None}
        empty_unit = next(iter(decimals), measure.unit)
        has_empty_cells = any(not cell.is_given for cell in shown.values())
        for place, cell in shown.items():
            unit = units.get(place) or (empty_unit if place in units and not cell.is_given else None)
            if unit is None:
                self.placed.put(*place, None)
                continue
            self.put_marked(*place, self.measure_formula(place, has_empty_cells), measure.format(unit, decimals.get(unit, 0)), cell.value, measure.is_partial(cell.members))

    def measure_formula(self, place: tuple[int, int], has_empty_cells: bool) -> str:
        cell = self.shown[place]
        if cell.measure.ratio is not None:
            return f'=IFERROR({self.ratio_text(cell, cell.measure, place)},"")'
        parts = cell.measure.table, cell.measure.column, cell.criteria, cell.measure.combine
        return combined_formula(*parts) if has_empty_cells and not cell.measure.is_nothing_without_records else f"={combined_text(*parts)}"

    def ratio_text(self, cell: Shown, measure: Measure, place: tuple[int, int]) -> str:
        parts = measure.parts
        given_criteria = [(part.range, given_criterion(part.column)) for part in cell.measure.unevenly_given_parts(cell.members)]

        def cell_of(name: str) -> str:
            if name not in parts:
                return self.names.address(name)
            if self.place_of(name, place) is not None and not given_criteria:
                return cell_name(*self.place_of(name, place))
            if parts[name].ratio is not None:
                return f"({self.ratio_text(cell, parts[name], place)})"
            return combined_text(parts[name].table, parts[name].column, distinct([*cell.criteria, *given_criteria]), parts[name].combine)

        return excel_text(measure.ratio, lambda call: None, cell_of)

    def place_of(self, name: str, place: tuple[int, int]) -> tuple[int, int] | None:
        position = next((index for index, measure in enumerate(self.measures) if measure.name == name), None)
        if self.is_crossed:
            return place if position is not None else None
        if position is None:
            return (place[0], self.placed.added_columns[name]) if name in self.placed.added_columns else None
        return (self.placed.body_rows[position], place[1]) if self.is_stepped else (place[0], self.placed.base_indexes[position])

    def write_attribute(self, attribute: Attribute, places: list[tuple[int, int]]) -> None:
        key = attribute.key_among(self.rows or [self.across])
        keeps_blank = '&""' if attribute.column.type == "text" and attribute.records_missing() else ""
        for place in places:
            cell = self.shown[place]
            stated = None if cell.is_total else attribute.stated(cell.members)
            self.placed.text_cells.add(place)
            self.placed.text_columns |= set() if self.is_stepped else {place[1]}
            if stated is None:
                self.placed.put(*place, None)
                continue
            label = next(label for dimension, _, label in cell.fixed if dimension == key.name)
            self.placed.put(*place, f"=INDEX({attribute.range},MATCH({label},{attribute.table.range(key.name)},0)){keeps_blank}", moment_format(stated))
            self.placed.texts[place] = stated

    def put_marked(self, row: int, column: int, formula: str, shown_as: NumberFormat, value: Decimal | None, is_partial: bool) -> None:
        self.placed.put(row, column, formula, marked_partial(shown_as) if is_partial else shown_as, value)
        if is_partial:
            self.placed.partial.add((row, column))

    def place_label(self, row: int, column: int) -> str:
        cell = self.shown.get((row, column))
        if cell is None:
            return " ".join(str(self.placed.cells[(row, label)]) for label in self.placed.label_columns if self.placed.cells[(row, label)] is not None)
        members = [str(self.member_text(member)) for member in cell.members.values()] or [self.total_word()]
        if cell.is_total and row == self.placed.total_row:
            members = [self.total_word(), *(members if cell.members else [])]
        return " ".join([*([cell.measure.name] if self.is_stepped else []), *members])

    def table_place(self) -> Place | None:
        return None

    def places_beneath(self, name: str) -> list[tuple[int, int]]:
        return []

    def spoken_beneath(self) -> SpokenView | None:
        return None

    def finish(self) -> None:
        self.placed.table_place = self.table_place()
        self.placed.marks = marks_of(self, self.rate_marks)
        for note in [*([self.partial_note()] if self.placed.partial else []), *([ROUNDED_NOTES[self.language]] if self.shows_money_off_its_total else [])]:
            row = self.placed.last_row + 1
            self.placed.note_rows.append(row)
            self.placed.put(row, self.placed.first_column, note)

    @property
    def shows_money_off_its_total(self) -> bool:
        if self.placed.total_row is None:
            return False
        measured = {column: self.measure_at(self.placed.total_row, column) for column in self.placed.base_indexes}
        return any(self.is_off_its_total(column) for column, measure in measured.items() if measure.unit.money and measure.combine == SUMMED and measure.ratio is None)

    def is_off_its_total(self, column: int) -> bool:
        def shown(row: int) -> Decimal:
            value, shown_as = self.placed.values.get((row, column)), self.placed.formats.get((row, column))
            return Decimal(0) if value is None or shown_as is None else value.quantize(Decimal(1).scaleb(-shown_as.decimals), ROUND_HALF_UP)

        return self.placed.values.get((self.placed.total_row, column)) is not None and sum(map(shown, self.placed.body_rows)) != shown(self.placed.total_row)

    def partial_note(self) -> str:
        counted, not_given = PARTIAL_NOTES[self.language]
        labels = ", ".join(self.values_not_given())
        return f"{counted} {not_given.format(labels=labels)}" if labels else counted

    def values_not_given(self) -> list[str]:
        measures_missing = {}
        for measure in (measure for measure in self.measures if not isinstance(measure, Attribute)):
            measures_missing.setdefault(measure.records_missing(), []).append(measure.name)
        return [f"{', '.join(distinct(names))} ({shortened_list(list(records), self.language)})" for records, names in measures_missing.items() if records]

    def spoken(self) -> SpokenView:
        placed = self.placed
        if self.is_stepped:
            labels = [[cell_name(placed.header_row, column) for column in placed.base_indexes]]
            figures = {measure.name: self.figures([(row, column) for column in placed.base_indexes], (row, placed.total_column), measure) for measure, row in zip(self.measures, placed.body_rows)}
            return SpokenView(labels, [str(self.member_text(member)) for member in self.members_across], figures)
        labels = [[cell_name(row, column) for row in placed.body_rows] for column in placed.label_columns]
        moments = {index: shown_as for index, column in enumerate(self.rows) if (shown_as := self.table.moment_format(column)) is not None}
        return SpokenView(labels, [" ".join(str(self.member_text(member)) for member in combination) for combination in self.combinations], self.figures_down(), moments)

    def figures_down(self) -> dict[str, Figures]:
        placed = self.placed
        columns = {str(placed.cells[(placed.header_row, column)]): (column, self.measures[0]) for column in placed.base_indexes} if self.is_crossed else {measure.name: (column, measure) for measure, column in zip(self.measures, placed.base_indexes)}
        if self.is_crossed and placed.total_column:
            columns[self.measures[0].name] = (placed.total_column, self.measures[0])
        columns |= {name: (column, None) for name, column in placed.added_columns.items()}
        return {name: self.figures([(row, column) for row in placed.body_rows], (placed.total_row, column), measure) for name, (column, measure) in columns.items()}

    def figures(self, places: list[tuple[int, int]], total_place: tuple, measure: Measure | None) -> Figures:
        placed = self.placed
        number_format = next((placed.formats[place] for place in places if place in placed.formats), None)
        unit = measure.unit if measure is not None else placed.units.get(places[0][1], Unit("percent"))
        return Figures([cell_name(*place) for place in places], [placed.shown_values.get(place) for place in places], unit, number_format.unmarked if number_format else None, self.total_of(total_place, measure))

    def total_of(self, place: tuple, measure: Measure | None) -> tuple[str, Decimal | None] | None:
        if place in self.placed.values:
            return cell_name(*place), self.placed.values[place]
        if measure is None or not measure.has_a_total or measure.ratio is not None or self.is_crossed:
            return None
        return combined_text(measure.table, measure.column, [], measure.combine), measure.value({})
