from __future__ import annotations

from itertools import groupby

from schemas.expression import Call, Text
from sheet.declared.column_behavior import nodes_in
from sheet.declared.source_tables import invalid, quoted
from sheet.declared.vocabulary import CELLS, FOLLOWS, LONGEST, MOST_PER_WEEK


MANY_CODES = "SUM({counts})"
BLANK = '""'
COUNTED_AS = ("count", "COUNT", "COUNTA")
OWN_FUNCTIONS = (*COUNTED_AS, LONGEST, FOLLOWS, MOST_PER_WEEK)
PLAIN = {"sum": "SUM", "average": "AVERAGE", "min": "MIN", "max": "MAX"}


def is_cells(expression) -> bool:
    return isinstance(expression, Call) and expression.function == CELLS


def reads_cells(call: Call) -> bool:
    return bool(call.arguments) and is_cells(call.arguments[0])


def calls_over_cells(expression) -> list[Call]:
    return [node for node in nodes_in(expression) if isinstance(node, Call) and reads_cells(node)]


def codes_counted(expression) -> list[str]:
    return [argument.value for call in calls_over_cells(expression) for argument in call.arguments[1:] if isinstance(argument, Text) and argument.value]


def counts_what_is_written(expression) -> bool:
    return any(call.function in COUNTED_AS and len(call.arguments) == 1 for call in calls_over_cells(expression))


def cells_text(writer, call: Call) -> str:
    return cells_range(writer, [path.name for path in call.arguments])


def cells_range(writer, names: list[str]) -> str:
    owner, first = writer.column(names[0])
    _, last = writer.column(names[-1])
    if owner.name == writer.table.name:
        return f"{owner.cell(first.name, writer.position)}:{owner.cell(last.name, writer.position)}"
    if owner.name == writer.table.under:
        return owner.range(writer.column(names[writer.position])[1].name)
    (left, top), (right, bottom) = owner.place.address(first.name, 0), owner.place.address(last.name, max(owner.row_count - 1, 0))
    return f"{quoted(owner.sheet)}!${left}${top}:${right}${bottom}"


def cells_function(writer, call: Call) -> str | None:
    if call.function in PLAIN and len(call.arguments) == 1:
        return f"{PLAIN[call.function]}({cells_text(writer, call.arguments[0])})"
    if call.function not in OWN_FUNCTIONS:
        return None
    names, codes = [path.name for path in call.arguments[0].arguments], codes_of(writer, call)
    if call.function in COUNTED_AS and BLANK in codes:
        written = [code for code in codes if code != BLANK]
        return "+".join([*([counted(cells_range(writer, names), written)] if written else []), left_blank(writer, names)])
    if call.function in COUNTED_AS:
        return counted(cells_range(writer, names), codes)
    if call.function == MOST_PER_WEEK:
        return f"MAX({','.join(counted(cells_range(writer, week), codes) if codes else f'SUM({cells_range(writer, week)})' for week in weeks(writer, names))})"
    if not codes:
        raise invalid(f"{writer.location}: {call.function}() looks for codes in the row and names none", writer.location, f'write the codes after the column, such as {call.function}(Shift, "N", "E")')
    return longest(cells_range(writer, names), codes) if call.function == LONGEST else follows(writer, names, codes)


def codes_of(writer, call: Call) -> list[str]:
    if not all(isinstance(argument, Text) for argument in call.arguments[1:]):
        raise invalid(f"{writer.location}: {call.function}() takes the column that runs across and then codes in quotes", writer.location)
    return [f'"{argument.value.replace(chr(34), chr(34) * 2)}"' for argument in call.arguments[1:]]


def counted(cells: str, codes: list[str]) -> str:
    counts = [f"COUNTIF({cells},{code})" for code in codes] or [f"COUNTA({cells})"]
    return counts[0] if len(counts) == 1 else MANY_CODES.format(counts=",".join(counts))


def left_blank(writer, names: list[str]) -> str:
    owner, _ = writer.column(names[0])
    under_heads = [owner.range(writer.column(name)[1].name) for name in names]
    if owner.name == writer.table.name:
        cells = [owner.cell(writer.column(name)[1].name, writer.position) for name in names]
        return "+".join(f'({cell}="")*(COUNTA({column})>0)' for cell, column in zip(cells, under_heads))
    columns = [under_heads[writer.position]] if owner.name == writer.table.under else under_heads
    return "+".join(f"COUNTBLANK({column})*(COUNTA({column})>0)" for column in columns)


def longest(cells: str, codes: list[str]) -> str:
    found = f"MATCH({cells},{{{','.join(codes)}}},0)"
    return f"MAX(FREQUENCY(IF(ISNUMBER({found}),COLUMN({cells})),IF(ISNUMBER({found}),FALSE,COLUMN({cells}))))"


def follows(writer, names: list[str], codes: list[str]) -> str:
    before, after = cells_range(writer, names[:-1]), cells_range(writer, names[1:])
    first, *second = codes
    pairs = [f"SUMPRODUCT(({before}={first})*({after}={code}))" for code in second or [first]]
    return pairs[0] if len(pairs) == 1 else MANY_CODES.format(counts=",".join(pairs))


def weeks(writer, names: list[str]) -> list[list[str]]:
    owner, _ = writer.column(names[0])
    if not owner.spread.is_calendar:
        raise invalid(f"{writer.location}: {MOST_PER_WEEK}() needs days across the top, and {owner.spread.head} holds none", writer.location)
    return [[name for name, _ in days] for _, days in groupby(zip(names, owner.spread.heads), key=lambda day: day[1].isocalendar()[:2])]
