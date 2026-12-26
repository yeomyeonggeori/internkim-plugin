from __future__ import annotations

from openpyxl.utils import get_column_letter

from schemas.expression import Call, Path
from sheet.declared.formula_language import MARK_FUNCTIONS, SheetParser
from sheet.declared.measures import Attribute, Measure
from sheet.declared.moments import moment_format
from sheet.declared.source_tables import invalid, table_shown_by
from sheet.declared.views import ViewContext
from sheet.declared.vocabulary import PLACE_FROM


ORDER_NAMES = {"ko": "{column} 순서", "en": "Order by {column}"}
ORDER_IN = "=INDEX({read},MATCH(ROWS({first}:{here}),{order},0)){kept_blank}"


def with_order_columns(declaration: dict, language: str) -> dict:
    tables = {table["name"]: table for table in declaration.get("tables") or []}
    names = {name: {column["name"] for column in table["columns"]} for name, table in tables.items()}
    views = [with_ranking(view, f"declaration.views[{index}]", tables, table_shown_by(view, names), language) if view.get("ranked") else view for index, view in enumerate(declaration.get("views") or [])]
    return declaration | {"tables": list(tables.values()), "views": views} if any(view.get("ranked") for view in views) else declaration


def with_ranking(view: dict, location: str, tables: dict[str, dict], table_name: str | None, language: str) -> dict:
    table = tables.get(table_name, {"columns": []})
    columns = tuple(column["name"] for column in table["columns"])
    ranking = SheetParser(view["ranked"], f"{location}.ranked", columns, MARK_FUNCTIONS).parse()
    if not isinstance(ranking, Call) or not isinstance(ranking.arguments[0], Path) or ranking.arguments[0].name not in columns:
        raise invalid(f"{location}.ranked: {view['ranked']!r} names no column of {table_name} and the end it starts from", f"{location}.ranked", 'write "highest(Points)" or "lowest(Place)"')
    column = ranking.arguments[0].name
    order = {"name": ORDER_NAMES[language].format(column=column), "formula": f"{PLACE_FROM[ranking.function]}({column})", "at": columns.index(column)}
    if order["name"] not in columns:
        tables[table_name] = table | {"columns": [*({"at": index} | known for index, known in enumerate(table["columns"])), order]}
    return view | {"table": table_name, "ranked": order["name"]}


class RankedView(ViewContext):
    def ordered_below(self, outer: tuple, combinations: list[tuple]) -> list[tuple]:
        table = self.table
        if self.across is not None or not self.rows or table.blank_rows or len(combinations) < len(table.rows):
            raise invalid(f"{self.location}.ranked: only rows that each stand for one row of a table can be put in order, and these do not", f"{self.location}.ranked", "give what is ranked a table of its own, one row each, with the figure as a column such as sum(Lines.Amount)")
        return [table.members_at(position, tuple(column.name for column in self.rows)) for position in self.positions]

    @property
    def positions(self) -> list[int]:
        order = self.table.index(self.entry["ranked"])
        return sorted(range(len(self.table.rows)), key=lambda position: self.table.rows[position][order])

    def write_labels(self) -> None:
        super().write_labels()
        for row, members in zip(self.placed.body_rows, self.combinations):
            for label, dimension, member in zip(self.placed.label_columns, self.rows, members):
                self.placed.put(row, label, self.in_order(dimension.name, row, member is None or self.may_be_blank(dimension.name)), moment_format(member))
                self.placed.texts[(row, label)] = self.member_text(member)

    def write_measure(self, measure: Measure, places: list[tuple[int, int]]) -> None:
        super().write_measure(measure, [place for place in places if self.shown[place].is_total])
        self.write_in_order(measure, places)

    def write_attribute(self, attribute: Attribute, places: list[tuple[int, int]]) -> None:
        super().write_attribute(attribute, [place for place in places if self.shown[place].is_total])
        self.write_in_order(attribute, places)

    def write_in_order(self, measure: Measure, places: list[tuple[int, int]]) -> None:
        table, placed = self.table, self.placed
        for (row, column), position in zip([place for place in places if not self.shown[place].is_total], self.positions):
            value = table.value(position, measure.name)
            written = self.in_order(measure.name, row, self.may_be_blank(measure.name))
            if not isinstance(measure, Attribute):
                self.put_marked(row, column, written, table.cell_format(position, measure.column), measure.combined_over([position]), (position, measure.name) in table.partial)
                continue
            placed.text_cells.add((row, column))
            placed.text_columns.add(column)
            placed.put(row, column, written, moment_format(value))
            if value is not None:
                placed.texts[(row, column)] = value

    def may_be_blank(self, name: str) -> bool:
        column = self.table.named(name)
        return not column.is_computed and not column.holds_numbers and self.table.moment_format(column) is None and None in self.table.members(name)

    def in_order(self, name: str, row: int, is_kept_blank: bool) -> str:
        letter = f"${get_column_letter(self.placed.first_column)}"
        first, here = f"{letter}${self.placed.body_rows[0]}", f"{letter}{row}"
        return ORDER_IN.format(read=self.table.range(name), order=self.table.range(self.entry["ranked"]), first=first, here=here, kept_blank='&""' if is_kept_blank else "")
