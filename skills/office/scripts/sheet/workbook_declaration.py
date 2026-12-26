from __future__ import annotations

from core.office_result import ERROR, WARNING, IssueKind
from core.office_schema import Boolean, CellValue, Choice, Field, ListOf, MapOf, Number, Record, Text
from schemas.typed_values import NUMBER_TYPES
from sheet.declared.vocabulary import CHART_OPERATIONS, COMBINATIONS, MEANINGS, PERIOD


COLUMN_TYPES = ("text", "date", *NUMBER_TYPES)
MOST_PERIODS = 600
LONGEST_SENTENCE = 240
MOST_SENTENCES = 3
UNIT_DESCRIPTION = "amount: a currency code such as USD, or the source's unit such as 백만원; quantity: what is counted"

DECLARED_COLUMN = Record("column", "one column of a table", (
    Field("name", Text(non_empty=True), "the header, in the reader's words; formulas use it as it is", required=True),
    Field("type", Choice(COLUMN_TYPES), "default text, also for a number that only names or ranks, such as a floor; a formula's type is worked out"),
    Field("formula", Text(non_empty=True), "what every row computes, such as Quantity * Unit price; rows hold no cell for it"),
    Field("role", Choice(("dimension", "measure")), "dimension: what rows are grouped by; measure: what a view combines; default by type: numbers are measures"),
    Field("unit", Text(), UNIT_DESCRIPTION),
    Field("combine", Choice(COMBINATIONS), "how a view combines records, default sum; average for a reading or a score, count to count records; a computed ratio is worked out again"),
    Field("ordered", Boolean(), "keep the order of the rows, as for stages or sizes"),
))

DECLARED_TABLE = Record("table", "one row per record as the source gives it, or one row per thing that is calculated, with a formula column for each step", (
    Field("name", Text(non_empty=True), "its heading and its sheet's name", required=True),
    Field("columns", ListOf(DECLARED_COLUMN, non_empty=True), "in order", required=True),
    Field("rows", ListOf(ListOf(CellValue())), "the records the request's text gives, names and codes spelled as it spells them; one cell per column without a formula, null for unknown, 0 for none; a number in another unit than its column's with that unit, such as \"4%\" in a column of dollars"),
    Field("csvPath", Text(non_empty=True), "an attached CSV or TSV, read as it is; its rows, counts and sums are never typed out: formula columns stand beside its own, such as TEXT(Sent, \"yyyy-mm\") to group by month"),
    Field("blankRows", Number(minimum=1, maximum=200, integer=True), "empty rows after the records for a person to fill in, as in a log or a form; what it adds up by, such as each site, is a table of its own that lists the sites, with a column sum(Log.Hours), and no view"),
))

VIEW_COLUMN = Record("added column", "compares the view's members", (
    Field("name", Text(non_empty=True), "the header", required=True),
    Field("expression", Text(non_empty=True), "percentChange, change or share of (measure, dimension); arithmetic is a column's formula", required=True),
))

DECLARED_MARK = Record("mark", "a comparison whose cells are colored", (
    Field("when", Text(non_empty=True), "such as Actual > Budget or Yield = lowest(Yield); colors the cells of its first name", required=True),
    Field("means", Choice(MEANINGS), "problem only for bad news, such as an overrun; default notice"),
))
MARKS_FIELD = Field("marks", ListOf(DECLARED_MARK), "the limits, budgets and targets to watch")

SENTENCE = Text(non_empty=True, maximum_length=LONGEST_SENTENCE)
DECLARED_VIEW = Record("view", "a summary of a table; one whose rows name every record is the table itself, inputs and all", (
    Field("title", Text(non_empty=True), "without the unit", required=True),
    Field("table", Text(non_empty=True), "default the first table that has the view's columns"),
    Field("rows", ListOf(Text(non_empty=True), non_empty=True), "the dimension down the side; a second splits each member further, such as city within country; without rows the measures go down the side, as the steps of a calculation"),
    Field("columns", Text(non_empty=True), "the dimension across the top, for X by Y"),
    Field("measure", Text(non_empty=True), "with rows and columns: what each cell shows"),
    Field("measures", ListOf(Text(non_empty=True)), "the columns shown, typed or computed, in the order the request names them"),
    Field("totals", Boolean(), "a total row, and across columns a total column"),
    Field("add", ListOf(VIEW_COLUMN), "shares and changes"),
    MARKS_FIELD,
    Field("says", ListOf(SENTENCE), "one to three sentences above it, the answer first; see Sentences"),
))

DOCUMENT_FACT = Record("fact", "one line of a document's head", (
    Field("name", Text(non_empty=True), "the label, such as Bill to or Valid until", required=True),
    Field("value", CellValue(), "text, a date or a number; a computed figure in braces, such as {Amount due}, or {Issued + 30} from a fact that is a date; null when the request does not give it"),
))

TOTAL_STEP = Record("total step", "one line under the items; the last is the grand total", (
    Field("name", Text(non_empty=True), "the label, which later steps, tables and facts use", required=True),
    Field("formula", Text(non_empty=True), "such as sum(Charges.Amount), or SUMIFS(Charges.Amount, Charges.Kind, \"Labour\") for some of the lines, then Subtotal * VAT rate; a rate that is an assumption shows beside its step", required=True),
    Field("type", Choice(COLUMN_TYPES), "as a column's"),
    Field("unit", Text(), "as a column's"),
))

DECLARED_DOCUMENT = Record("document", "a sheet a person sends or prints, such as a quotation, invoice, order, settlement or claim", (
    Field("title", Text(non_empty=True), "what it is", required=True),
    Field("from", Text(non_empty=True), "who sends it, as the request names them; stands beside the title and in no fact"),
    Field("facts", ListOf(DOCUMENT_FACT), "the head: to whom, when, where, terms"),
    Field("items", DECLARED_TABLE, "the lines; the table stands only here", required=True),
    Field("groupBy", Text(non_empty=True), "a text column of items that heads the groups, each with its subtotal"),
    Field("totals", ListOf(TOTAL_STEP), "from the items to the grand total"),
    Field("tables", ListOf(DECLARED_TABLE), "tables under the totals, such as a payment plan"),
    Field("notes", ListOf(Text(non_empty=True)), "terms the request gives for its reader that stand nowhere else on it; never how it calculates or where to change it, which the workbook says itself"),
))

DECLARED_ASSUMPTION = Record("assumption", "one input a person may change; formulas read it by name", (
    Field("name", Text(non_empty=True), "the label", required=True),
    Field("value", CellValue(), "null when the request does not give it"),
    Field("type", Choice((*NUMBER_TYPES, PERIOD)), "default quantity; period: a month or year, written the way firstPeriod is"),
    Field("unit", Text(), "as a column's"),
    Field("note", Text(), "where the value comes from, when the request says so"),
))

SCHEDULE_LINE = Record("schedule row", "one line item, the same formula in every period", (
    Field("name", Text(non_empty=True), "the label, which other formulas use", required=True),
    Field("formula", Text(non_empty=True), "assumptions and rows of the same period, such as previous(Closing cash, Opening cash) + Revenue - Costs; previous(row, first value): the period before; in(period, x): x in that one period; from(period, x): x from it on; first(x, y): x in the first period, y after it; also + - * / ( ), min, max, round, if(a > b, x, y), payment(rate, periods, principal)", required=True),
    Field("type", Choice(NUMBER_TYPES), "default what its formula gives"),
    Field("unit", Text(), "as a column's"),
    Field("total", Boolean(), "add it up over the periods, with the rows it adds up: a flow such as revenue, never a balance"),
))

DECLARED_SCHEDULE = Record("schedule", "a forecast, model or repayment plan: line items over periods", (
    Field("title", Text(non_empty=True), "without the unit", required=True),
    Field("firstPeriod", CellValue(), "\"2026-01\", \"Jan 2026\", \"2026 Q1\", 2026 or \"Month 1\"; the rest are counted on", required=True),
    Field("periods", Number(minimum=1, maximum=MOST_PERIODS, integer=True), "how many", required=True),
    Field("rows", ListOf(SCHEDULE_LINE, non_empty=True), "the line items, in reading order", required=True),
    MARKS_FIELD,
    Field("says", ListOf(SENTENCE), "as a view's; its names are the rows, and where gives the period"),
))

DECLARED_CHART = Record("chart", "a chart under its view; one series per measure, column member or result row", (
    Field("view", Text(non_empty=True), "the title of a view or schedule", required=True),
    Field("type", Choice(tuple(CHART_OPERATIONS)), "line for change over time, column or bar to compare, stacked for parts of a total, pie for shares of one", required=True),
    Field("title", Text(), "default the view's"),
    Field("series", ListOf(Text(non_empty=True)), "only these; needed when units differ, and series that nearly coincide show nothing: draw their difference"),
))

SCENARIO = Record("scenario", "one case; every figure that depends on what it sets is written once per case, side by side", (
    Field("name", Text(non_empty=True), "such as After the rise", required=True),
    Field("set", MapOf(CellValue(), "an assumption, or Table.Column of typed values,"), "what differs in this case, a value or worked out from the inputs as in Rent * (1 + Rent rise); left out by the case that keeps the declared values"),
))

WORKBOOK_DECLARATION = Record("workbook declaration", "the document, or else the first view or schedule, opens the workbook and answers the request; the rest follows", (
    Field("kind", Choice(("workbook",)), "workbook", required=True),
    Field("title", Text(), "at the top of its first sheet"),
    Field("language", Choice(("ko", "en")), "of the words the compiler writes, such as Total"),
    Field("documents", ListOf(DECLARED_DOCUMENT), "sheets to send or print"),
    Field("tables", ListOf(DECLARED_TABLE), "the records, and the lists other tables look values up in"),
    Field("assumptions", ListOf(DECLARED_ASSUMPTION), "single values a person may change: a rate, a price, a target"),
    Field("scenarios", ListOf(SCENARIO), "two or more cases to compare, such as before and after; each formula is written once, as if there were one case; Cost (Before) is that case's figure, as in Cost (After) - Cost (Before)"),
    Field("views", ListOf(DECLARED_VIEW), "the summaries; the first holds the columns the request asks for, and one more may answer what its reader asks next, such as why, or what would change it; a document needs none"),
    Field("schedules", ListOf(DECLARED_SCHEDULE), "the forecasts, models and repayment plans"),
    Field("charts", ListOf(DECLARED_CHART), "the charts"),
    Field("notes", ListOf(Text(non_empty=True)), "what the request says a reader must know; never how the workbook works, which it says itself"),
))


def formula_lines() -> list[str]:
    return [
        "  names are the labels themselves, spaces included: a column of the same row, or an assumption; never a cell address or a range",
        "  Table.Column: the value in the row of another table that matches this row by the column both have, such as Hours * Crew.Hourly rate; IFERROR(Rises.Rise, 0) where none may match",
        "  sum, count, average, min, max of Table.Column: over that table's rows that match this row, such as sum(Lines.Cost) in a table of products; of its own column: over all rows",
        "  a table of one row holds single figures, such as a break-even: it adds up whole tables, its columns are read by name anywhere, and it stands as a short list under the first view",
        "  + - * / & ( ), 4%, \"text\", if(a > b, x, y), round(x, digits), floor, min, max; previous(column, first value): the row above; previous(Reading, First reading, Meter): the row above of the same meter",
        "  any Excel function: ROUNDUP(Hours / 8, 0), LOOKUP(Sales, Tiers.From, Tiers.Rate) for a banded rate, TODAY() - Due, SUMIFS(Hours, Station, Station), where a range is a whole column and a criterion this row's value",
    ]


def sentence_lines() -> list[str]:
    return [
        "  the first is the answer itself: the total, price, name or month asked for, with its figure; each says a finding, never that the table shows one",
        "  every figure stands in braces and is computed; a typed figure is refused, and a sentence without one belongs in notes",
        "  {Target margin}: an assumption; {total(Fare)}, {lowest(Margin)}, {highest(Margin)}, {last(Closing cash)}, {sum(Table.Column)}: a figure; {whereLowest(Margin)}, {whereHighest(Margin)}, {whereFirst(Closing cash < 0)}: the row or period it stands in",
        "  {count(Margin < Target margin)} of {count()}, {which(Margin < Target margin)}: how many rows meet a comparison, and their names; when none may, name the row nearest the limit first",
        "  a verdict or a direction is computed too, {if(Yield >= Target yield, \"meets\", \"misses\")} or {if(Change < 0, \"down\", \"up\")}, so that the sentence stays right when an input changes",
    ]


DECLARATION_INVALID = IssueKind("DECLARATION_INVALID", ERROR, "a view, schedule, chart or expression names a table, column, dimension, measure or assumption the declaration does not have, or uses one in the wrong role", "use the names the declaration gives, a dimension where a dimension belongs and a measure where a measure belongs")
DECLARATION_REQUIRED = IssueKind("DECLARATION_REQUIRED", ERROR, "office create makes a new workbook only from a declaration of kind workbook; formulas, formats and charts are compiled from it, never written by hand", "write <title>.workbook.json with office guide create xlsx, reading an attached CSV or TSV through csvPath, and run office create <title>.xlsx <title>.workbook.json")
TYPED_SUM = IssueKind("TYPED_SUM", WARNING, "a typed figure is what a column adds up to, so it goes stale when a row changes", "write sum(Table.Column) in a formula, or keep a figure the request itself gives")
HOLDS_NOTHING = IssueKind("HOLDS_NOTHING", WARNING, "a sentence names a row there is none of now, or an input changes no figure", "write the text the message gives")
COMPILED_CELLS = IssueKind("COMPILED_CELLS", ERROR, "the edit changes cells compiled from a declaration", "change the declaration and run office create again")
