from __future__ import annotations

from core.office_result import ERROR, IssueKind
from core.office_schema import Boolean, CellValue, Choice, Field, ListOf, Number, Record, Text
from schemas.typed_values import NUMBER_TYPES
from sheet.declared.vocabulary import CHART_OPERATIONS, COMBINATIONS, EXTREMES, FIRST, MEANINGS, PERIOD


COLUMN_TYPES = ("text", "date", *NUMBER_TYPES)
MOST_PERIODS = 600
UNIT_DESCRIPTION = "amount: a currency code such as USD or KRW, or the unit the source states such as 백만원; quantity: the counted unit"

DECLARED_COLUMN = Record("declared column", "one column of a table", (
    Field("name", Text(non_empty=True), "the header, written for the reader; formulas use the same words", required=True),
    Field("type", Choice(COLUMN_TYPES), "default text; a percent is written as 4% or 0.04; what a formula gives is worked out, and its type is stated only to correct that, such as quantity for stock divided by daily sales"),
    Field("formula", Text(non_empty=True), "the column computed in every row, such as Quantity * Unit price; rows hold no cell for it; see Formulas"),
    Field("role", Choice(("dimension", "measure")), "dimension: what rows are grouped by, such as a year, region or product; measure: a number a view combines. Default: amount, quantity and percent are measures, the rest dimensions"),
    Field("unit", Text(), UNIT_DESCRIPTION),
    Field("combine", Choice(COMBINATIONS), "measure: how the records of one view cell combine, default sum; average for a reading or a score, count on any column to count its records; a computed ratio is worked out again from the combined figures"),
    Field("ordered", Boolean(), "dimension: keep the members in the order the rows give them, for stages or sizes; without it periods go in time order and other members largest first"),
))

DECLARED_TABLE = Record("declared table", "one row per record exactly as the request or attachment gives it, or one row per thing that is calculated, with a formula column for each step", (
    Field("name", Text(non_empty=True), "the sheet's name", required=True),
    Field("columns", ListOf(DECLARED_COLUMN, non_empty=True), "the columns, in order", required=True),
    Field("rows", ListOf(ListOf(CellValue())), "the records the request's text gives, one list of cells per row, one cell per column without a formula; null for a value the source leaves unknown, 0 for none; a number whose unit differs from its column's is written with it, such as \"4%\" in a column of dollars; never an attached table typed out"),
    Field("csvPath", Text(non_empty=True), "the path of an attached CSV or TSV whose header row is followed by the records, read as it is instead of rows; an attached table is always read this way"),
))

VIEW_COLUMN = Record("added column", "a column computed from the view's own cells", (
    Field("name", Text(non_empty=True), "the header", required=True),
    Field("expression", Text(non_empty=True), "percentChange(measure, dimension), change(measure, dimension) or share(measure, dimension); arithmetic is a column's formula", required=True),
    Field("type", Choice(NUMBER_TYPES), "how the result is written; percentChange and share are percent"),
))

DECLARED_MARK = Record("declared mark", "a comparison whose cells are colored, and stay so when the data changes", (
    Field("when", Text(non_empty=True), "a comparison such as Actual > Budget or Temperature > 8; the cells of its first name that meet it are colored", required=True),
    Field("means", Choice(MEANINGS), "problem only when it is bad news that it holds, such as a budget overrun or cash below zero: a warning color, also on a figure find shows. Default notice, a calm highlight, which suits a payback or a target reached"),
))
MARKS_FIELD = Field("marks", ListOf(DECLARED_MARK), "the limits, budgets and targets to watch")

DECLARED_VIEW = Record("declared view", "a summary the compiler writes as live formulas over a table", (
    Field("sheet", Text(non_empty=True), "only when the request names the sheet; without it small views share one summary page and a wide or long one gets its own"),
    Field("title", Text(non_empty=True), "the title above it, without the unit, which is written under it", required=True),
    Field("table", Text(non_empty=True), "the source table's name, default the first that has the view's columns"),
    Field("rows", ListOf(Text(non_empty=True), non_empty=True), "the dimension down the side, one row per member. For X by Y put X here and Y in columns; a second name here only splits each member further, such as city within country", required=True),
    Field("columns", Text(non_empty=True), "the dimension across the top, one column per member, such as months; measure names the one measure shown"),
    Field("measure", Text(non_empty=True), "with columns: the measure in each cell"),
    Field("measures", ListOf(Text(non_empty=True)), "without columns: the measures shown side by side, typed or computed, in the order the request names them; a text column may stand among them when each row has one value of it"),
    Field("totals", Boolean(), "total both edges: a row under the view and, with columns that add up, a column at its right"),
    Field("totalColumn", Boolean(), "with columns: force or leave out the total column; by default totals leaves it out for years and beside added columns"),
    Field("add", ListOf(VIEW_COLUMN), "columns that compare the view's members"),
    MARKS_FIELD,
))

DECLARED_ASSUMPTION = Record("declared assumption", "one input a person may change, on the assumptions sheet; formulas read it by name", (
    Field("name", Text(non_empty=True), "the name schedules, views and marks use", required=True),
    Field("value", CellValue(), "the number or period, or null when the request does not give it"),
    Field("type", Choice((*NUMBER_TYPES, PERIOD)), "default quantity; a percent is written as 4% or 0.04, and a period, the month a payment falls in or a change starts, the way firstPeriod is"),
    Field("unit", Text(), UNIT_DESCRIPTION),
    Field("note", Text(), "where the value comes from, when the request says so"),
))

SCHEDULE_LINE = Record("schedule row", "one line item, the same formula in every period", (
    Field("name", Text(non_empty=True), "the label, which other formulas use", required=True),
    Field("formula", Text(non_empty=True), "assumptions and rows of the same period with + - * / and parentheses, previous(row, first value) for the period before, in(period, x) for x in that one period, from(period, x) for x from it on, first(x, y) for x in the first period and y after it, and min, max, round(x, digits), if(a > b, x, y), payment(rate, periods, principal), such as previous(Closing cash, Opening cash) + Revenue - Costs or Payroll + from(Hiring month, New payroll)", required=True),
    Field("type", Choice(NUMBER_TYPES), "how the row is written, default what its formula gives"),
    Field("unit", Text(), UNIT_DESCRIPTION),
    Field("total", Boolean(), "add the row up over the periods, for flows such as revenue, not balances"),
))

SCHEDULE_FINDING = Record("schedule finding", "a line that names one period: where a row is lowest or highest, or the first where a comparison holds", (
    Field("find", Choice((*EXTREMES, FIRST)), "lowest or highest with row, first with when", required=True),
    Field("row", Text(non_empty=True), "lowest, highest: the row's name"),
    Field("when", Text(non_empty=True), "first: a comparison that starts with a row, such as Closing cash < 0 for when money runs out or Cumulative profit > 0 for when it pays back"),
))

DECLARED_SCHEDULE = Record("declared schedule", "a forecast, model or repayment plan: line items over periods, computed from the assumptions; a long one runs down the sheet", (
    Field("sheet", Text(non_empty=True), "only when the request names the sheet"),
    Field("title", Text(non_empty=True), "what it shows, without the unit", required=True),
    Field("firstPeriod", CellValue(), "the first period's label, counted on from there: \"2026-01\", \"Jan 2026\", \"2026 Q1\", 2026 or \"Month 1\"", required=True),
    Field("periods", Number(minimum=1, maximum=MOST_PERIODS, integer=True), "how many periods", required=True),
    Field("rows", ListOf(SCHEDULE_LINE, non_empty=True), "the line items, in reading order", required=True),
    Field("find", ListOf(SCHEDULE_FINDING), "the periods the request asks about, written above the schedule"),
    MARKS_FIELD,
))

DECLARED_CHART = Record("declared chart", "a chart under its view, without totals or added columns; a view with columns draws one series per column member, and a schedule its result rows", (
    Field("view", Text(non_empty=True), "the title of a view or schedule", required=True),
    Field("type", Choice(tuple(CHART_OPERATIONS)), "line for change over time, column or bar to compare, stacked for parts of a total, pie for shares of one total", required=True),
    Field("title", Text(), "the chart's title, default the view's"),
    Field("series", ListOf(Text(non_empty=True)), "only these measures, column members or schedule rows; needed when the view's measures are in different units"),
))

WORKBOOK_DECLARATION = Record("workbook declaration", "a workbook declared as typed source tables, assumptions, views, schedules and charts; office create compiles the formulas, number formats, chart ranges and page setup, and orders the sheets views first, then assumptions, then source tables", (
    Field("kind", Choice(("workbook",)), "workbook", required=True),
    Field("title", Text(), "the workbook's title, written at the top of its first sheet"),
    Field("language", Choice(("ko", "en")), "the language of the labels the compiler writes, such as the total row's"),
    Field("tables", ListOf(DECLARED_TABLE), "the records, and the lists other tables look values up in; a workbook that is only a schedule has none"),
    Field("assumptions", ListOf(DECLARED_ASSUMPTION), "the inputs a schedule, a view or a mark reads"),
    Field("views", ListOf(DECLARED_VIEW), "the summaries"),
    Field("schedules", ListOf(DECLARED_SCHEDULE), "the forecasts, models and repayment plans"),
    Field("charts", ListOf(DECLARED_CHART), "the charts"),
))


def formula_lines() -> list[str]:
    return [
        "  names are the labels themselves, spaces and Korean included: a column of the same row, or an assumption",
        "  Other table.Column: the value from the row of that table whose first column matches this row's column of the same name, such as Hours * Crew.Hourly rate; IFERROR(Rises.Rise, 0) gives 0 where no row matches",
        "  sum, count, average, min, max of Other table.Column: over the rows of that table that match this row, such as sum(Lines.Cost) in a table of products; of this table's own column: over all its rows",
        "  + - * / & ( ), numbers, 4%, \"text\"; if(a > b, x, y) with > >= < <= = <>; round(x, digits), floor(x), min, max; previous(column, first value) for the row above",
        "  any Excel function by its own name, such as ROUNDUP(Hours / 8, 0), LOOKUP(Sales, Tiers.From, Tiers.Rate) for a banded rate, SUMIFS(Hours, Station, Station) with whole columns where Excel takes a range and this row's value as the criterion, or TODAY() - Due",
        "  never a cell address, a sheet name or a range",
    ]


DECLARATION_INVALID = IssueKind("DECLARATION_INVALID", ERROR, "a view, schedule, chart or expression names a table, column, dimension, measure or assumption the declaration does not have, or uses one in the wrong role", "use the names the declaration gives, a dimension where a dimension belongs and a measure where a measure belongs")
DECLARATION_REQUIRED = IssueKind("DECLARATION_REQUIRED", ERROR, "office create makes a new workbook only from a declaration of kind workbook; formulas, formats and charts are compiled from it, never written by hand", "write <title>.workbook.json with office guide create xlsx, reading an attached CSV or TSV through csvPath, and run office create <title>.xlsx <title>.workbook.json")
COMPILED_CELLS = IssueKind("COMPILED_CELLS", ERROR, "the edit changes cells compiled from a declaration", "change the declaration and run office create again")
