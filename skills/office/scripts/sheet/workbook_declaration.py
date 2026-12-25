from __future__ import annotations

from core.office_result import ERROR, IssueKind
from core.office_schema import Boolean, CellValue, Choice, Field, ListOf, MapOf, Number, Record, Text
from schemas.typed_values import NUMBER_TYPES
from sheet.declared.vocabulary import CHART_OPERATIONS, COMBINATIONS, MEANINGS, PERIOD


COLUMN_TYPES = ("text", "date", *NUMBER_TYPES)
MOST_PERIODS = 600
LONGEST_SENTENCE = 240
MOST_SENTENCES = 3
UNIT_DESCRIPTION = "amount: a currency code such as USD, or the unit the source states such as 백만원; quantity: the counted unit"

DECLARED_COLUMN = Record("declared column", "one column of a table", (
    Field("name", Text(non_empty=True), "the header, in the reader's words; formulas use it as it is", required=True),
    Field("type", Choice(COLUMN_TYPES), "default text; a percent is written as 4% or 0.04; a formula's type is worked out: state it only to correct it"),
    Field("formula", Text(non_empty=True), "what every row computes, such as Quantity * Unit price; rows hold no cell for it; see Formulas"),
    Field("role", Choice(("dimension", "measure")), "dimension: what rows are grouped by; measure: what a view combines. Default: numbers are measures, the rest dimensions"),
    Field("unit", Text(), UNIT_DESCRIPTION),
    Field("combine", Choice(COMBINATIONS), "how a view combines records, default sum; average for a reading or a score, count to count records; a computed ratio is worked out again from the combined figures"),
    Field("ordered", Boolean(), "keep the order of the rows, for stages or sizes; otherwise periods run in time order and members largest first"),
))

DECLARED_TABLE = Record("declared table", "one row per record as the request or attachment gives it, or one row per thing that is calculated, with a formula column for each step", (
    Field("name", Text(non_empty=True), "its heading and its sheet's name", required=True),
    Field("columns", ListOf(DECLARED_COLUMN, non_empty=True), "the columns, in order", required=True),
    Field("rows", ListOf(ListOf(CellValue())), "the records the request's text gives, names and codes spelled and capitalized as it spells them, one cell per column without a formula; null for a value the source leaves unknown, 0 for none; a number in another unit than its column's is written with it, such as \"4%\" in a column of dollars"),
    Field("csvPath", Text(non_empty=True), "an attached CSV or TSV, read as it is and never typed out, not even its counts or sums; formula columns stand beside its own, such as TEXT(Sent, \"yyyy-mm\") to group by month"),
    Field("blankRows", Number(minimum=1, maximum=200, integer=True), "empty rows after the records for a person to fill in, as in a log, a tracker or a form"),
))

VIEW_COLUMN = Record("added column", "a column computed from the view's own cells", (
    Field("name", Text(non_empty=True), "the header", required=True),
    Field("expression", Text(non_empty=True), "percentChange(measure, dimension), change(measure, dimension) or share(measure, dimension); arithmetic is a column's formula", required=True),
))

DECLARED_MARK = Record("declared mark", "a comparison whose cells are colored, now and when the data changes", (
    Field("when", Text(non_empty=True), "such as Actual > Budget, Temperature > 8 or Yield = lowest(Yield); the cells of its first name that meet it are colored", required=True),
    Field("means", Choice(MEANINGS), "problem only when it is bad news that it holds, such as a budget overrun or cash below zero; default notice, a calm highlight"),
))
MARKS_FIELD = Field("marks", ListOf(DECLARED_MARK), "the limits, budgets and targets to watch")

SENTENCE = Text(non_empty=True, maximum_length=LONGEST_SENTENCE)
DECLARED_VIEW = Record("declared view", "a summary written as live formulas over a table; one whose rows name every record is the table itself, inputs and all, and needs no second one", (
    Field("title", Text(non_empty=True), "the title above it, without the unit", required=True),
    Field("table", Text(non_empty=True), "the table's name, default the first that has the view's columns"),
    Field("rows", ListOf(Text(non_empty=True), non_empty=True), "the dimension down the side: for X by Y put X here and Y in columns; a second name splits each member further, such as city within country. Without rows the measures go down the side, as the steps of a calculation"),
    Field("columns", Text(non_empty=True), "the dimension across the top, one column per member"),
    Field("measure", Text(non_empty=True), "with rows and columns: the measure in each cell"),
    Field("measures", ListOf(Text(non_empty=True)), "the columns shown, typed or computed, in the order the request names them; a text column may stand among them when each row has one value of it"),
    Field("totals", Boolean(), "a total row, and with columns that add up a total column"),
    Field("add", ListOf(VIEW_COLUMN), "columns that compare the view's members"),
    MARKS_FIELD,
    Field("says", ListOf(SENTENCE), "one to three sentences above the view, the answer first; see Sentences"),
))

DOCUMENT_FACT = Record("fact", "one line of a document's head", (
    Field("name", Text(non_empty=True), "the label, such as Bill to or Valid until", required=True),
    Field("value", CellValue(), "text, a date or a number; a computed figure in braces, such as {Amount due}; null when the request does not give it"),
))

TOTAL_STEP = Record("total step", "one line under the items; the last is the grand total", (
    Field("name", Text(non_empty=True), "the label, which later steps, tables and facts use", required=True),
    Field("formula", Text(non_empty=True), "such as sum(Charges.Amount), then Subtotal * VAT rate; an assumption that is a rate is shown beside its step", required=True),
    Field("type", Choice(COLUMN_TYPES), "as a column's"),
    Field("unit", Text(), "as a column's"),
))

DECLARED_DOCUMENT = Record("document", "a sheet a person sends or prints, such as a quotation, invoice, order, settlement or claim: head, items, totals and notes on one page", (
    Field("title", Text(non_empty=True), "the document's title", required=True),
    Field("facts", ListOf(DOCUMENT_FACT), "the head: who, to whom, when, where, terms"),
    Field("items", DECLARED_TABLE, "the lines, a table like any other; it stands only here", required=True),
    Field("groupBy", Text(non_empty=True), "a text column of items whose values head the groups, each with its subtotal"),
    Field("totals", ListOf(TOTAL_STEP), "the steps from the items to the grand total"),
    Field("tables", ListOf(DECLARED_TABLE), "tables under the totals, such as a payment plan"),
    Field("notes", ListOf(Text(non_empty=True)), "terms and remarks the request gives"),
))

DECLARED_ASSUMPTION = Record("declared assumption", "one input a person may change; formulas read it by name", (
    Field("name", Text(non_empty=True), "the label, which formulas use", required=True),
    Field("value", CellValue(), "the number or period, or null when the request does not give it"),
    Field("type", Choice((*NUMBER_TYPES, PERIOD)), "default quantity; period: the month a payment falls in or a change starts, written the way firstPeriod is"),
    Field("unit", Text(), "as a column's"),
    Field("note", Text(), "where the value comes from, when the request says so"),
))

SCHEDULE_LINE = Record("schedule row", "one line item, the same formula in every period", (
    Field("name", Text(non_empty=True), "the label, which other formulas use", required=True),
    Field("formula", Text(non_empty=True), "assumptions and rows of the same period with + - * / ( ), previous(row, first value) for the period before, in(period, x) for x in that one period, from(period, x) for x from it on, first(x, y) for x in the first period and y after it, min, max, round(x, digits), if(a > b, x, y), payment(rate, periods, principal); such as previous(Closing cash, Opening cash) + Revenue - Costs", required=True),
    Field("type", Choice(NUMBER_TYPES), "how the row is written, default what its formula gives"),
    Field("unit", Text(), "as a column's"),
    Field("total", Boolean(), "add the row up over the periods, with the rows it adds up: a flow such as revenue, never a balance"),
))

DECLARED_SCHEDULE = Record("declared schedule", "a forecast, model or repayment plan: line items over periods, computed from the assumptions", (
    Field("title", Text(non_empty=True), "what it shows, without the unit", required=True),
    Field("firstPeriod", CellValue(), "the first period's label, counted on from there: \"2026-01\", \"Jan 2026\", \"2026 Q1\", 2026 or \"Month 1\"", required=True),
    Field("periods", Number(minimum=1, maximum=MOST_PERIODS, integer=True), "how many periods", required=True),
    Field("rows", ListOf(SCHEDULE_LINE, non_empty=True), "the line items, in reading order", required=True),
    MARKS_FIELD,
    Field("says", ListOf(SENTENCE), "as a view's; its names are the rows, and where gives the period"),
))

DECLARED_CHART = Record("declared chart", "a chart under its view; a view with columns draws one series per column member, and a schedule its result rows", (
    Field("view", Text(non_empty=True), "the title of a view or schedule", required=True),
    Field("type", Choice(tuple(CHART_OPERATIONS)), "line for change over time, column or bar to compare, stacked for parts of a total, pie for shares of one total", required=True),
    Field("title", Text(), "the chart's title, default the view's"),
    Field("series", ListOf(Text(non_empty=True)), "only these measures, column members or schedule rows; needed when they are in different units"),
))

SCENARIO = Record("scenario", "one case; every figure that depends on what it sets is written once per case, side by side", (
    Field("name", Text(non_empty=True), "the case, such as After the rise", required=True),
    Field("set", MapOf(CellValue(), "an assumption, or Table.Column of typed values,"), "what differs in this case; left out by the case that keeps the declared values"),
))

WORKBOOK_DECLARATION = Record("workbook declaration", "the document, or else the first view or schedule, opens the workbook and answers the request; the rest follows", (
    Field("kind", Choice(("workbook",)), "workbook", required=True),
    Field("title", Text(), "the workbook's title, at the top of its first sheet"),
    Field("language", Choice(("ko", "en")), "the language of the words the compiler writes, such as Total"),
    Field("documents", ListOf(DECLARED_DOCUMENT), "a sheet to send or print; it opens the workbook"),
    Field("tables", ListOf(DECLARED_TABLE), "the records, and the lists other tables look values up in"),
    Field("assumptions", ListOf(DECLARED_ASSUMPTION), "single values a person may change: a rate, a price, a target"),
    Field("scenarios", ListOf(SCENARIO), "two or more cases to compare, such as before and after; each formula is written once, as if there were one case. Cost (Before) is that case's figure anywhere, such as in Cost (After) - Cost (Before); in a sentence Cost alone is the last case's"),
    Field("views", ListOf(DECLARED_VIEW), "the summaries; the first holds the columns the request asks for; a document needs none"),
    Field("schedules", ListOf(DECLARED_SCHEDULE), "the forecasts, models and repayment plans"),
    Field("charts", ListOf(DECLARED_CHART), "the charts"),
    Field("notes", ListOf(Text(non_empty=True)), "what the request says a reader must know, such as a condition; never how the workbook works, which it says itself"),
))


def formula_lines() -> list[str]:
    return [
        "  names are the labels themselves, spaces included: a column of the same row, or an assumption",
        "  Table.Column: the value from the row of another table that this row's column of the same name matches, such as Hours * Crew.Hourly rate; IFERROR(Rises.Rise, 0) gives 0 where no row matches",
        "  sum, count, average, min, max of Table.Column: over the rows of that table that match this row, such as sum(Lines.Cost) in a table of products; of this table's own column: over all its rows",
        "  a table of one row holds single figures, such as a break-even: its formulas add up whole other tables, other formulas and sentences use its columns by name, and it stands as a short list under the first view",
        "  + - * / & ( ), 4%, \"text\"; if(a > b, x, y) with > >= < <= = <>; round(x, digits), floor(x), min, max; previous(column, first value) for the row above, previous(Reading, First reading, Meter) for the row above of the same meter",
        "  any Excel function, such as ROUNDUP(Hours / 8, 0), LOOKUP(Sales, Tiers.From, Tiers.Rate) for a banded rate, SUMIFS(Hours, Station, Station) with whole columns where Excel takes a range and this row's value as the criterion, or TODAY() - Due",
        "  never a cell address, a sheet name or a range",
    ]


def sentence_lines() -> list[str]:
    return [
        "  the first sentence is the answer itself: the total, price, name or month asked for, with its figure; whether a limit holds is told by the row nearest it, such as {whereLowest(Yield)} yields least, {lowest(Yield)}, and a count of the rows that miss it comes after",
        "  every figure stands in braces and is computed; a typed figure is refused, and a sentence without one belongs in notes",
        "  {Target margin}: an assumption; {total(Fare)}, {lowest(Margin)}, {highest(Margin)}, {last(Closing cash)}: a figure the view shows; {whereLowest(Margin)}, {whereHighest(Margin)}: the row or period it stands in",
        "  {count(Margin rate < Target margin)} of {count()} and {which(Margin rate < Target margin)}: how many rows meet a comparison, and their names; {whereFirst(Closing cash < 0)}: the first that does; {sum(Table.Column)}: a whole column",
        "  a verdict is computed too: the batch {if(Yield >= Target yield, \"meets\", \"misses\")} its target; a sentence reads right whatever its figures become",
    ]


DECLARATION_INVALID = IssueKind("DECLARATION_INVALID", ERROR, "a view, schedule, chart or expression names a table, column, dimension, measure or assumption the declaration does not have, or uses one in the wrong role", "use the names the declaration gives, a dimension where a dimension belongs and a measure where a measure belongs")
DECLARATION_REQUIRED = IssueKind("DECLARATION_REQUIRED", ERROR, "office create makes a new workbook only from a declaration of kind workbook; formulas, formats and charts are compiled from it, never written by hand", "write <title>.workbook.json with office guide create xlsx, reading an attached CSV or TSV through csvPath, and run office create <title>.xlsx <title>.workbook.json")
COMPILED_CELLS = IssueKind("COMPILED_CELLS", ERROR, "the edit changes cells compiled from a declaration", "change the declaration and run office create again")
