from __future__ import annotations

from schemas.expression import Call, Path, referenced_paths
from sheet.declared.column_behavior import nodes_in
from sheet.declared.declared_names import DeclaredNames
from sheet.declared.row_formulas import AGGREGATES, RANGE_ARGUMENTS, per_row_parts, rewritten
from sheet.declared.source_tables import SourceTable, invalid
from sheet.declared.vocabulary import CELLS, LATEST


FEWEST_REPEATS = 4
READS_ANOTHER_ROW = frozenset((CELLS, LATEST, "previous"))
WHOLE = Call("whole", ())


def refuse_figures_every_row_repeats(columns: list, tables: dict[str, SourceTable], names: DeclaredNames) -> None:
    repeated: dict[str, list] = {}
    for column in columns:
        table = tables[column.table]
        if len(table.rows) >= FEWEST_REPEATS and table.under is None and is_figure_of_the_whole(column.expression, table, {other.name for other in repeated.get(table.name, [])}, names):
            repeated.setdefault(table.name, []).append(column)
    for table, found in repeated.items():
        listed = ", ".join(column.name for column in found)
        raise invalid(
            f"{found[0].location}: {listed}: one figure for the whole of {table}, which each of its {len(tables[table].rows)} rows would repeat", found[0].location,
            f"give such figures a table of one row, each a column that reads {table}.Column, as in average({table}.Column); formulas, marks, sentences and the series of a chart read them by name, and a chart draws them as limit lines",
        )


def is_figure_of_the_whole(expression, table: SourceTable, repeated: set[str], names: DeclaredNames) -> bool:
    if any(isinstance(node, Call) and node.function in READS_ANOTHER_ROW for node in nodes_in(expression)):
        return False
    read_by_row = [name for name in referenced_paths(per_row_parts(rewritten(expression, lambda part: WHOLE if adds_up_its_own(part, table) else None)))]
    adds_up = any(adds_up_its_own(node, table) or isinstance(node, Call) and node.function in RANGE_ARGUMENTS for node in nodes_in(expression))
    return (adds_up or bool(repeated & set(read_by_row))) and all(name in repeated or stands_for_one_figure(name, table, names) for name in read_by_row)


def adds_up_its_own(part, table: SourceTable) -> bool:
    return isinstance(part, Call) and part.function in AGGREGATES and len(part.arguments) == 1 and isinstance(part.arguments[0], Path) and table.named(part.arguments[0].name) is not None


def stands_for_one_figure(name: str, table: SourceTable, names: DeclaredNames) -> bool:
    if table.named(name) is not None:
        return False
    return names.is_single(name) or name in names.single_figures or name in names.of_other_tables and names.of_other_tables[name][0].has_one_row
