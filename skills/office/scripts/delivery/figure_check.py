from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import json
import math
from typing import Callable

from core.figure_phrase import MINUS_SIGNS, numbers_in
from delivery.claim_kinds import Claim, Contradiction, Sources
from delivery.data_gaps import gaps_in, without_gaps
from delivery.data_tables import AGGREGATES, COMPARISONS, COUNT, NO_DIVISOR, DataTable, NotCalculable, divided, measured
from host import script_host


VERIFIED = "verified"
CONTRADICTED = "contradicted"
UNSETTLED = "unsettled"

AS_MEASURED = "asMeasured"
SHARE_OF_BASE = "shareOfBase"
CHANGE_FROM_BASE = "changeFromBase"
DIFFERENCE_FROM_BASE = "differenceFromBase"
TIMES_BASE = "timesBase"
MULTIPLE_TOLERANCE = 0.1
MULTIPLE_DECIMALS = 1
PERCENT = 100
WRONG_SCALE = 10
HIGHEST = "highest"
LOWEST = "lowest"
STATEMENT_WORDS_MINIMUM = 3
UNITS_PER_CALL = 25
CALLS_AT_ONCE = 5


def text_field(description: str) -> dict:
    return {"type": "string", "description": description}


def closed(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


FILTERS = {"type": "array", "description": "the rows that count, all tests together; empty for every row; a range of dates or numbers is two tests", "items": closed({
    "column": text_field("a column name exactly as listed"),
    "comparison": {"type": "string", "enum": list(COMPARISONS)},
    "value": text_field("the value compared with, written as the table writes it; dates as YYYY-MM-DD; empty for a blank cell"),
})}
MEASURE = closed({
    "aggregate": {"type": "string", "enum": [COUNT, *AGGREGATES]},
    "column": text_field("the column aggregated; empty for count"),
    "dividedByAggregate": {"type": "string", "enum": [NO_DIVISOR, COUNT, *AGGREGATES], "description": "for a rate made of two totals of the same rows, such as failures over inspections; otherwise none"},
    "dividedByColumn": text_field("the column of the divisor; empty for none or count"),
})
FIGURE_SCHEMA = closed({"units": {"type": "array", "items": closed({
    "key": text_field("the unit's key"),
    "figures": {"type": "array", "description": "every number of the unit that is a count, total, average, rate or change over the rows of a table", "items": closed({
        "stated": text_field("the number as the unit writes it, digits and separators only, such as 1,204.5; for a multiple written as a word, its number: 2 for doubled or 두 배, 3 for tripled, 0.5 for halved or 절반"),
        "multiplier": {"type": "number", "description": "what one stated unit of an amount or a count is worth: 1, or 1000 for an amount in thousands, 10000 for 만, 1000000 for millions; never negative, and never what a rate is stated per"},
        "ratePer": {"type": "number", "description": "for a rate, how many units of its divisor it is stated per: 100 for a percent, 1000 for falls per 1,000 bed days or per mille, 10000 for 만 명당, 100000 for cases per 100,000 people; 1 for a plain average and for every figure that is no rate"},
        "table": text_field("the table's name exactly as listed"),
        "measure": MEASURE,
        "filters": FILTERS,
        "relation": {"type": "string", "enum": [AS_MEASURED, SHARE_OF_BASE, CHANGE_FROM_BASE, DIFFERENCE_FROM_BASE, TIMES_BASE], "description": "asMeasured: the measure itself. shareOfBase: the measure over filters divided by the same measure over baseFilters. changeFromBase: how much it changed from baseFilters, relative to them. differenceFromBase: the measure minus the same over baseFilters. timesBase: how many times the same measure over baseFilters it is, for a multiple in digits or as a word"},
        "baseFilters": FILTERS,
    })},
    "rankings": {"type": "array", "description": "every statement of the unit that one group is the highest or lowest among all groups of a column", "items": closed({
        "table": text_field("the table's name exactly as listed"),
        "groupColumn": text_field("the column whose values are ranked"),
        "member": text_field("the value said to be highest or lowest"),
        "place": {"type": "string", "enum": [HIGHEST, LOWEST]},
        "measure": MEASURE,
        "filters": FILTERS,
    })},
})}})

INSTRUCTIONS = (
    "Each unit below stands in a business document written from the attached tables. For every unit, say how each of its figures and rankings would be calculated from a table, so that a program can calculate it and compare. "
    "Do not calculate anything yourself and do not say whether a figure is right. "
    "Leave out a number that is not calculated from table rows, such as a date, a target, a limit, a name or a figure the request or a note gives, and leave out a figure these fields cannot express, such as an average weighted by another column or a cost worked out with a price that stands in no column, or a multiple said to be only nearly, more than or less than reached. "
    "missing names the values a table lacks; when the document says that such rows are left out, leave them out with a filter on that column. "
    "Read at, the place the unit stands in, to know what a bare number measures, and the units beside it, such as the line over a chart or a table, to know how it was worked out. Never invent a column or a value the table does not list."
)


@dataclass(frozen=True)
class Calculation:
    statement: str
    found: str = ""
    is_right: bool = False
    stated: str = ""
    named: tuple[str, ...] = ()
    table: str = ""

    @property
    def is_settled(self) -> bool:
        return bool(self.found)

    @property
    def difference(self) -> str:
        return f"{self.statement} but the calculation gives {self.found}"

    def given_for(self, text: str) -> str:
        return f"{self.found} for {self.stated}" if self.stated and len(numbers_in(text)) > 1 else self.found


@dataclass(frozen=True)
class FigureResult:
    status: str
    calculations: tuple[Calculation, ...] = ()

    @property
    def wrong(self) -> list[Calculation]:
        return [calculation for calculation in self.calculations if calculation.is_settled and not calculation.is_right]

    @property
    def differences(self) -> list[str]:
        return [calculation.difference for calculation in self.wrong]

    def contradiction_of(self, text: str) -> Contradiction:
        return Contradiction("; ".join(calculation.given_for(text) for calculation in self.wrong), ", ".join(dict.fromkeys(calculation.table for calculation in self.wrong)))


def check_figures(sources: Sources, claims: list[Claim], document: str = "") -> dict[str, FigureResult]:
    tables = {table.name: table for table in sources.tables}
    units = {f"unit{index}": claim for index, claim in enumerate(claims) if can_be_calculated(claim.text)}
    if not tables or not units:
        return {}
    prompt = INSTRUCTIONS + "\nRequest: " + "\n\n".join(sources.request) + "\nTables: " + json.dumps(list(map(described_table, tables.values())), ensure_ascii=False) + "\nDocument: " + document
    first = calculated_units(prompt, tables, units, "")
    doubted = {key: units[key] for key, result in first.items() if result.status == CONTRADICTED}
    second = calculated_units(prompt, tables, doubted, second_look(first, doubted)) if doubted else {}
    results = {key: agreed_result(result, second.get(key)) if key in doubted else result for key, result in first.items()}
    given = given_numbers(sources)
    return {units[key].path: whole_result(result, units[key], given) for key, result in results.items()}


def described_table(table: DataTable) -> dict:
    missing = list(map(str, gaps_in([table])))
    return table.described() | ({"missing": missing} if missing else {})


def whole_result(result: FigureResult, claim: Claim, given: set[str]) -> FigureResult:
    accounted = given | {number for calculation in result.calculations for text in (calculation.stated, *calculation.named) for number in numbers_in(text)}
    if result.status == VERIFIED and not numbers_in(claim.text) <= accounted:
        return FigureResult(UNSETTLED, result.calculations)
    return result


def given_numbers(sources: Sources) -> set[str]:
    texts = [*sources.request, *(attachment.text for attachment in sources.attachments if not attachment.tables)]
    return {number for text in texts for number in numbers_in(text)}


def agreed_result(first: FigureResult, second: FigureResult | None) -> FigureResult:
    if second is None or second.status != CONTRADICTED:
        return second or FigureResult(UNSETTLED)
    agreed = tuple(calculation for calculation in second.calculations if calculation.difference in first.differences)
    return FigureResult(CONTRADICTED, agreed) if agreed else FigureResult(UNSETTLED)


def can_be_calculated(text: str) -> bool:
    return any(character.isdigit() for character in text) or len(text.split()) >= STATEMENT_WORDS_MINIMUM


def second_look(first: dict[str, FigureResult], doubted: dict[str, Claim]) -> str:
    differences = {key: first[key].differences for key in doubted}
    return ("\nA first description of these units gave a different result. Describe again, from the unit's own words and place, the calculation the unit means; keep the first description when it was already what the unit means.\nFirst results: "
            + json.dumps(differences, ensure_ascii=False))


def calculated_units(prompt: str, tables: dict[str, DataTable], units: dict[str, Claim], addition: str) -> dict[str, FigureResult]:
    keys = list(units)
    batches = [{key: units[key] for key in keys[start:start + UNITS_PER_CALL]} for start in range(0, len(keys), UNITS_PER_CALL)]
    with ThreadPoolExecutor(max_workers=CALLS_AT_ONCE) as pool:
        results = list(pool.map(lambda batch: described_units(prompt, tables, batch, addition), batches))
    return {key: result for batch in results for key, result in batch.items()}


def described_units(prompt: str, tables: dict[str, DataTable], units: dict[str, Claim], addition: str) -> dict[str, FigureResult]:
    shown = {key: ({"at": claim.at} if claim.at else {}) | {"text": claim.text} for key, claim in units.items()}
    answer = script_host.generate(prompt + "\nUnits: " + json.dumps(shown, ensure_ascii=False) + addition, FIGURE_SCHEMA).get("answer")
    described = answer.get("units") if isinstance(answer, dict) else None
    if not isinstance(described, list):
        raise script_host.HostFailure(f"figures: the answer {answer!r} does not fit the schema")
    return {str(unit.get("key")): unit_result(tables, unit) for unit in described if isinstance(unit, dict) and str(unit.get("key")) in units}


def unit_result(tables: dict[str, DataTable], unit: dict) -> FigureResult:
    calculations = (*(calculated(figure_calculation, tables, figure) for figure in unit.get("figures") or ()), *(calculated(ranking_calculation, tables, ranking) for ranking in unit.get("rankings") or ()))
    settled = [calculation for calculation in calculations if calculation.is_settled]
    if any(not calculation.is_right for calculation in settled):
        return FigureResult(CONTRADICTED, calculations)
    if settled and len(settled) == len(calculations):
        return FigureResult(VERIFIED, calculations)
    return FigureResult(UNSETTLED, calculations)


def calculated(calculate: Callable[[dict[str, DataTable], dict], Calculation], tables: dict[str, DataTable], described: dict) -> Calculation:
    calculation = calculate(tables, described)
    if not calculation.is_settled or calculation.is_right:
        return calculation
    complete = without_gaps(tables[calculation.table])
    is_right_without_gaps = calculate(tables | {calculation.table: complete}, described).is_right
    return replace(calculation, found="") if is_right_without_gaps else calculation


def figure_calculation(tables: dict[str, DataTable], figure: dict) -> Calculation:
    stated = str(figure.get("stated") or "")
    statement = f"{stated} is stated"
    try:
        number, decimals = stated_number(stated)
        result = related(tables[str(figure["table"])], figure)
        is_multiple = figure["relation"] == TIMES_BASE
        value = result if is_multiple else nearest_reading(number, result, figure)
    except (NotCalculable, KeyError, TypeError, ValueError, ZeroDivisionError):
        return Calculation(statement, stated=stated)
    tolerance = min(rounding_of(decimals), number * MULTIPLE_TOLERANCE) if is_multiple else rounding_of(decimals)
    if is_wrong_scale(number, value, tolerance):
        return Calculation(statement, stated=stated)
    found = f"{value:.{MULTIPLE_DECIMALS}f} times" if is_multiple else f"{'-' if stated.strip().startswith(MINUS_SIGNS) else ''}{value:,.{decimals}f}"
    return Calculation(statement, found, math.isclose(number, value, abs_tol=tolerance), stated, named_values(figure), str(figure["table"]))


def named_values(figure: dict) -> tuple[str, ...]:
    return (*(str(test["value"]) for test in [*figure["filters"], *figure["baseFilters"]]), f"{abs(float(figure['ratePer'])):.0f}")


def rounding_of(decimals: int) -> float:
    return 0.5000001 * 10 ** -decimals


def stated_number(stated: str) -> tuple[float, int]:
    digits = stated.replace(",", "").strip()
    return abs(float(digits)), len(digits.partition(".")[2])


def nearest_reading(number: float, value: float, figure: dict) -> float:
    described = abs(float(figure["ratePer"]))
    scales = (1, PERCENT, described) if number else (described,)
    return min((abs(value) * scale / abs(float(figure["multiplier"])) for scale in scales), key=lambda reading: abs(reading - number))


def is_wrong_scale(number: float, value: float, tolerance: float) -> bool:
    return number != 0 and (value >= WRONG_SCALE * (number - tolerance) or number + tolerance >= WRONG_SCALE * value)


def related(table: DataTable, figure: dict) -> float:
    value = measured(table.where(figure["filters"]), figure["measure"])
    relation = figure["relation"]
    if relation == AS_MEASURED:
        return value
    base = measured(table.where(figure["baseFilters"]), figure["measure"])
    if relation == DIFFERENCE_FROM_BASE:
        return value - base
    return divided(value, base) - (1 if relation == CHANGE_FROM_BASE else 0)


def plain(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def ranking_calculation(tables: dict[str, DataTable], ranking: dict) -> Calculation:
    member, place = str(ranking.get("member") or ""), str(ranking.get("place") or "")
    statement = f"{member} is said to be {place}"
    try:
        table = tables[str(ranking["table"])].where(ranking["filters"])
        column = str(ranking["groupColumn"])
        groups = {group: measured(table.where([{"column": column, "comparison": "equals", "value": group}]), ranking["measure"]) for group in Counter(str(cell) for cell in table.cells(column))}
        value = next(value for group, value in groups.items() if group.casefold() == member.strip().casefold())
    except (NotCalculable, KeyError, TypeError, ValueError, StopIteration):
        return Calculation(statement)
    first = (max if place == HIGHEST else min)(groups, key=groups.get)
    return Calculation(statement, f"{first} is {place} with {plain(groups[first])} and {member} has {plain(value)}", math.isclose(value, groups[first], rel_tol=1e-9), table=str(ranking["table"]))
