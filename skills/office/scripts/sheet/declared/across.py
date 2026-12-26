from __future__ import annotations

from dataclasses import dataclass, field, replace
import datetime
import re

from schemas.expression import Call, Path
from sheet.declared.moments import MINUTES_IN_AN_HOUR, ClockTime, is_moment, moment_unit
from sheet.declared.row_formulas import rewritten
from sheet.declared.source_tables import SourceTable, invalid, source_table, typed_word
from sheet.declared.vocabulary import CELLS


LEFT_OUT = ("...", "…")
MOST_HEADS = 100
NUMBERED = re.compile(r"(\D*)(\d+)(\D*)")
BY_HEAD = {"ko": "{table} {head}별", "en": "{table} by {head}"}


@dataclass(frozen=True)
class Spread:
    name: str
    head: str
    heads: tuple
    columns: tuple[str, ...]
    codes: dict[str, str] = field(default_factory=dict)

    @property
    def is_calendar(self) -> bool:
        return all(isinstance(head, datetime.date) for head in self.heads)


def declared_tables(entries: list[dict], language: str) -> list[SourceTable]:
    return [table for index, entry in enumerate(entries) for table in tables_of(entry, f"declaration.tables[{index}]", language)]


def tables_of(entry: dict, location: str, language: str) -> list[SourceTable]:
    entry, spread = spread_table(entry, location)
    table = source_table(entry, location, language, spread=spread)
    if spread is None:
        if entry.get("beneath"):
            raise invalid(f"{location}.beneath: lines beneath a table count each of the heads a column runs across, and no column here does", f"{location}.beneath", "give a column across, or put the figure in a column with sum()")
        return [table]
    empty = {(position, name) for position, row in enumerate(table.rows) for name in spread.columns if row[table.index(name)] is None}
    table = replace(table, left_empty=table.left_empty | empty)
    if not entry.get("beneath"):
        return [table]
    return [table, source_table(beneath_entry(entry, spread, language), location, language, columns_field="beneath", under=table.name)]


def spread_table(entry: dict, location: str) -> tuple[dict, Spread | None]:
    places = [index for index, column in enumerate(entry["columns"]) if column.get("across")]
    if not places:
        return entry, None
    if len(places) > 1 or len(entry["columns"][places[0]]["across"]) != 1:
        raise invalid(f"{location}.columns: one column of a table runs across, under one name for its heads", f"{location}.columns[{places[-1]}]", 'write "across": {"Day": [...]} on one column, and give a second one a table of its own')
    if entry.get("blankRows"):
        raise invalid(f"{location}.blankRows: a table that runs across lists who or what stands in each row", f"{location}.blankRows", "name each row in rows and leave its cells out; they stay empty to be filled in")
    at = places[0]
    declared = entry["columns"][at]
    (head, written), = declared["across"].items()
    heads = every_head(written, f"{location}.columns[{at}].across.{head}")
    names = tuple(f"{declared['name']} {value}" for value in heads)
    columns = [{name: value for name, value in declared.items() if name not in ("across", "codes")} | {"name": name, "at": at} for name in names]
    located = [column | {"at": index} for index, column in enumerate(entry["columns"])]
    spread = Spread(declared["name"], head, tuple(heads), names, declared.get("codes") or {})
    return entry | {"columns": [*located[:at], *columns, *located[at + 1:]], "rows": filled_rows(entry, at, len(heads), f"{location}.rows")}, spread


def filled_rows(entry: dict, at: int, head_count: int, location: str) -> list[list]:
    before = sum(not column.get("formula") for column in entry["columns"][:at])
    after = sum(not column.get("formula") for column in entry["columns"][at + 1:])
    needed, rows = before + head_count + after, []
    for position, row in enumerate(entry.get("rows") or []):
        is_left_open = before <= len(row) < needed and (len(row) == before or not after)
        if len(row) != needed and not is_left_open:
            raise invalid(f"{location}[{position}]: {len(row)} cells, and a row takes {before} and then one for each of the {head_count} heads" + (f" and {after} after them" if after else ""), f"{location}[{position}]", "write a cell for each head, null where there is nothing")
        rows.append([*row, *([None] * (needed - len(row)))])
    return rows


def every_head(written: list, location: str) -> list:
    heads: list = []
    for index, value in enumerate(written):
        if value in LEFT_OUT:
            if not heads or index + 1 == len(written):
                raise invalid(f"{location}: ... stands between two heads", location, 'write the first head before it and the last after it, such as ["2027-02-01", "...", "2027-02-28"]')
            heads += heads_between(heads, typed_head(written[index + 1]), location)
        else:
            heads.append(typed_head(value))
    if len(set(heads)) < len(heads) or len(heads) > MOST_HEADS:
        raise invalid(f"{location}: {len(heads)} heads, and each stands once with at most {MOST_HEADS} across", location)
    return heads


def typed_head(value: object) -> object:
    return typed_word(value.strip()) if isinstance(value, str) else value


def heads_between(before: list, last: object, location: str) -> list:
    places = [head_number(head) for head in (*before[-2:], last)]
    kinds = {kind for kind, _ in places}
    step = places[-2][1] - places[-3][1] if len(places) == 3 else 1
    if len(kinds) > 1 or None in kinds or step <= 0:
        raise invalid(f"{location}: what stands between {before[-1]!r} and {last!r} cannot be counted on", location, "write every head")
    (kind, first), end = places[-2], places[-1][1]
    return [head_at(kind, number) for number in range(first + step, end, step)]


def head_number(head: object) -> tuple[object, int]:
    if isinstance(head, datetime.date):
        return datetime.date, head.toordinal()
    if isinstance(head, int):
        return int, head
    if isinstance(head, ClockTime):
        return ClockTime, head.hour * MINUTES_IN_AN_HOUR + head.minute
    numbered = NUMBERED.fullmatch(str(head))
    return ((numbered[1], numbered[3]), int(numbered[2])) if numbered else (None, 0)


def head_at(kind: object, number: int) -> object:
    if kind is datetime.date:
        return datetime.date.fromordinal(number)
    if kind is int:
        return number
    if kind is ClockTime:
        return ClockTime(*divmod(number, MINUTES_IN_AN_HOUR))
    return f"{kind[0]}{number}{kind[1]}"


def beneath_entry(entry: dict, spread: Spread, language: str) -> dict:
    head = {"name": spread.head, "type": moment_unit(spread.heads[0]).type if is_moment(spread.heads[0]) else "text"}
    rows = [[str(value) if is_moment(value) else value] for value in spread.heads]
    return {"name": BY_HEAD[language].format(table=entry["name"], head=spread.head), "columns": [head, *(line | {"at": index} for index, line in enumerate(entry["beneath"]))], "rows": rows}


def along_its_heads(view: dict, table: SourceTable, location: str) -> dict:
    spread, rows = table.spread, view.get("rows") or []
    if spread is None or view.get("columns") != spread.head:
        return view
    if rows and all(table.named(name) for name in rows) and len(table.rows_by(tuple(rows))) == len(table.rows):
        measures = [name for name in view.get("measures") or [] if name != spread.name]
        return {name: value for name, value in view.items() if name not in ("columns", "measure", "measures")} | ({"measures": measures} if measures else {})
    code = next(iter(spread.codes), "...")
    grouped = f'COUNTIFS({spread.name}, "{code}", {rows[0]}, "{table.members(rows[0])[0]}")' if rows and table.named(rows[0]) else f'count({spread.name}, "{code}")'
    raise invalid(f"{location}.columns: {spread.head} runs across {table.name} itself, and no view adds up what stands under it", f"{location}.columns", f"give {table.name} a line beneath for each figure, such as {grouped}")


def with_cells_read(expression, table: SourceTable, tables: dict[str, SourceTable]):
    above = tables.get(table.under)

    def read(part):
        if not isinstance(part, Path) or table.named(part.name) is not None:
            return None
        owner = spread_owner(part.name, table, above, tables)
        if owner is not None:
            return Call(CELLS, tuple(Path(name if owner is table else f"{owner.name}.{name}") for name in owner.spread.columns))
        return Path(f"{above.name}.{part.name}") if above is not None and above.named(part.name) is not None else None

    return rewritten(expression, read)


def spread_owner(name: str, table: SourceTable, above: SourceTable | None, tables: dict[str, SourceTable]) -> SourceTable | None:
    beside = next((owner for owner in (table, above) if owner is not None and owner.spread is not None and owner.spread.name == name), None)
    return beside or next((owner for owner in tables.values() if owner.spread is not None and f"{owner.name}.{owner.spread.name}" == name), None)
