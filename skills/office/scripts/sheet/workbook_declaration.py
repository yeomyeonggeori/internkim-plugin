from __future__ import annotations

from core.office_result import ERROR, WARNING, IssueKind
from core.office_schema import Boolean, CellValue, Choice, Field, ListOf, MapOf, Number, Record, Text
from schemas.typed_values import NUMBER_TYPES
from sheet.declared.vocabulary import CHART_OPERATIONS, COMBINATIONS, MEANINGS, MOMENT_TYPES, PERIOD


COLUMN_TYPES = ("text", *MOMENT_TYPES, *NUMBER_TYPES)
MOST_PERIODS = 600
LONGEST_SENTENCE = 240
MOST_SENTENCES = 3
UNIT_DESCRIPTION = "amount: a currency code such as USD, or the source's unit such as 백만원; quantity: what is counted"

DECLARED_COLUMN = Record("column", "one column of a table", (
    Field("name", Text(non_empty=True), "the header, in the reader's words, as formulas use it", required=True),
    Field("type", Choice(COLUMN_TYPES), "default text, also for a number that only names or ranks, such as a floor; time: \"19:30\"; a formula's type is worked out"),
    Field("formula", Text(non_empty=True), "what every row computes, such as Quantity * Unit price; rows hold no cell for it"),
    Field("role", Choice(("dimension", "measure")), "what rows are grouped by, or what a view combines; default by type: numbers are measures"),
    Field("unit", Text(), UNIT_DESCRIPTION),
    Field("combine", Choice(COMBINATIONS), "how a view combines records, default sum; average for a reading or a score; a computed ratio is worked out again"),
    Field("ordered", Boolean(), "keep the order of the rows, as for stages or sizes"),
    Field("across", MapOf(ListOf(CellValue(), non_empty=True), "one name for the heads"), "one cell under each head, as in a rota, register, timetable or booking sheet: {\"Day\": [\"2026-09-01\", \"...\", \"2026-09-30\"]}, where ... counts on; a row may stop after the name, to be filled in"),
    Field("codes", MapOf(Text(), "each code its cells hold"), "what each means, such as {\"D\": \"desk, 09:00 to 17:00\"} or {\"Open\": \"\"}; a person picks one from the list"),
))

TOTAL_STEP = Record("total step", "one line under the items; the last is the grand total", (
    Field("name", Text(non_empty=True), "the label, which later steps, tables and facts use", required=True),
    Field("formula", Text(non_empty=True), "such as sum(Charges.Amount), or SUMIFS(Charges.Amount, Charges.Kind, \"Labour\") for some of the lines, then Subtotal * VAT rate", required=True),
    Field("type", Choice(COLUMN_TYPES), "as a column's"),
    Field("unit", Text(), "as a column's"),
))

DECLARED_TABLE = Record("table", "one row per record as the source gives it, or per thing that is calculated, with a formula column for each step", (
    Field("name", Text(non_empty=True), "its heading and its sheet's", required=True),
    Field("columns", ListOf(DECLARED_COLUMN, non_empty=True), "in order", required=True),
    Field("rows", ListOf(ListOf(CellValue())), "the records the request gives, spelled as it spells them; one cell per column without a formula, null for unknown, 0 for none; a number in another unit than its column's carries it, such as \"4%\" in a column of dollars"),
    Field("csvPath", Text(non_empty=True), "an attached CSV or TSV, never typed out; formula columns stand beside its own, such as TEXT(Sent, \"yyyy-mm\") to group by month"),
    Field("blankRows", Number(minimum=1, maximum=200, integer=True), "empty rows after the records for a person to fill in; what they add up by, such as each site, is a table of its own that lists the sites, with a column sum(Log.Hours), and no view"),
    Field("beneath", ListOf(TOTAL_STEP), "with across: a line per figure worked out under every head, count(Duty, \"D\"), and one for what is needed, if(WEEKDAY(Day, 2) > 5, 1, 2); a mark compares the two"),
))

VIEW_COLUMN = Record("added column", "compares the view's members", (
    Field("name", Text(non_empty=True), "the header", required=True),
    Field("expression", Text(non_empty=True), "percentChange, change or share of (measure, dimension); arithmetic is a column's formula", required=True),
))

DECLARED_MARK = Record("mark", "a comparison whose cells are colored", (
    Field("when", Text(non_empty=True), "such as Actual > Budget or Yield = lowest(Yield); colors the cells of its first name", required=True),
    Field("means", Choice(MEANINGS), "problem only for bad news; default notice"),
))
MARKS_FIELD = Field("marks", ListOf(DECLARED_MARK), "the limits, budgets and targets to watch")

SENTENCE = Text(non_empty=True, maximum_length=LONGEST_SENTENCE)
DECLARED_VIEW = Record("view", "a summary of a table; one whose rows name every record is the table itself", (
    Field("title", Text(non_empty=True), "without the unit", required=True),
    Field("table", Text(non_empty=True), "default the first table that has the view's columns"),
    Field("rows", ListOf(Text(non_empty=True), non_empty=True), "the dimension down the side, and any within it, such as country, city; without rows the measures go down the side, as the steps of a calculation"),
    Field("columns", Text(non_empty=True), "the dimension across the top, while its members fit across a page"),
    Field("measure", Text(non_empty=True), "with rows and columns: what each cell shows"),
    Field("measures", ListOf(Text(non_empty=True)), "the columns shown, typed or computed, in the order the request names them"),
    Field("totals", Boolean(), "a total row, and across columns a total column"),
    Field("add", ListOf(VIEW_COLUMN), "shares and changes"),
    Field("ranked", Text(non_empty=True), "a league table or ranking, always in order: highest(Points) or lowest(Place)"),
    Field("bars", ListOf(Text(non_empty=True)), "a plan: the columns a row starts and ends at, drawn as bars on a calendar beside the table"),
    MARKS_FIELD,
    Field("says", ListOf(SENTENCE), "one to three sentences above it; see Sentences"),
))

DOCUMENT_FACT = Record("fact", "one line of a document's head", (
    Field("name", Text(non_empty=True), "the label, such as Bill to or Valid until", required=True),
    Field("value", CellValue(), "text, a date or a number; a computed figure in braces, such as {Amount due}, or {Issued + 30}; null when the request does not give it"),
))

DECLARED_DOCUMENT = Record("document", "a sheet a person sends or prints, such as a quotation, invoice, order or claim", (
    Field("title", Text(non_empty=True), "what it is", required=True),
    Field("from", Text(non_empty=True), "who sends it, as the request names them; stands beside the title and in no fact"),
    Field("facts", ListOf(DOCUMENT_FACT), "the head: to whom, when, where, terms"),
    Field("items", DECLARED_TABLE, "the lines; the table stands only here", required=True),
    Field("groupBy", Text(non_empty=True), "a text column of items that heads the groups, each with its subtotal"),
    Field("totals", ListOf(TOTAL_STEP), "from the items to the grand total"),
    Field("tables", ListOf(DECLARED_TABLE), "tables under the totals, such as a payment plan"),
    Field("notes", ListOf(Text(non_empty=True)), "terms the request gives that stand nowhere else on it; never how it calculates"),
))

DECLARED_ASSUMPTION = Record("assumption", "one input, which formulas read by its name", (
    Field("name", Text(non_empty=True), "the label", required=True),
    Field("value", CellValue(), "null when the request does not give it"),
    Field("type", Choice((*NUMBER_TYPES, PERIOD)), "default quantity; period: a month, a year, a date or a time of day"),
    Field("unit", Text(), "as a column's"),
    Field("note", Text(), "where the value comes from, when the request says so"),
))

SCHEDULE_LINE = Record("schedule row", "one line item, the same formula in every period", (
    Field("name", Text(non_empty=True), "the label, which other formulas use", required=True),
    Field("formula", Text(non_empty=True), "assumptions and rows of the same period, such as previous(Closing cash, Opening cash) + Revenue - Costs; previous(row, first value): the period before; in(period, x): x in that one period; from(period, x): x from it on; first(x, y): x in the first period, y after it; also + - * / ( ), min, max, round, if(a > b, x, y), payment(rate, periods, principal)", required=True),
    Field("type", Choice(NUMBER_TYPES), "default what its formula gives"),
    Field("unit", Text(), "as a column's"),
    Field("total", Boolean(), "add it up over the periods: a flow such as revenue, never a balance"),
))

DECLARED_SCHEDULE = Record("schedule", "a forecast, model or repayment plan: line items over periods", (
    Field("title", Text(non_empty=True), "without the unit", required=True),
    Field("firstPeriod", CellValue(), "\"2026-01\", \"Jan 2026\", \"2026 Q1\", 2026 or \"Month 1\"", required=True),
    Field("periods", Number(minimum=1, maximum=MOST_PERIODS, integer=True), "how many", required=True),
    Field("rows", ListOf(SCHEDULE_LINE, non_empty=True), "the line items, in reading order", required=True),
    MARKS_FIELD,
    Field("says", ListOf(SENTENCE), "as a view's; its names are the rows, and where gives the period"),
))

DECLARED_CHART = Record("chart", "a chart under its view; one series per measure, column or result row", (
    Field("view", Text(non_empty=True), "the title of a view or schedule", required=True),
    Field("type", Choice(tuple(CHART_OPERATIONS)), "line over time", required=True),
    Field("title", Text(), "default the view's"),
    Field("series", ListOf(Text(non_empty=True)), "only these, needed when units differ; an assumption is drawn as a limit line, and the points a mark colors stand out; of series that nearly coincide draw the difference"),
))

SCENARIO = Record("scenario", "one case, beside the others", (
    Field("name", Text(non_empty=True), "such as After", required=True),
    Field("set", MapOf(CellValue(), "an assumption, or Table.Column of typed values,"), "what differs, a value or worked out as in Rent * (1 + Rent rise); the case that keeps the values leaves it out"),
))

WORKBOOK_DECLARATION = Record("workbook declaration", "the document, or else the first view or schedule, opens the workbook and answers the main question; the rest follow in order of importance", (
    Field("kind", Choice(("workbook",)), "workbook", required=True),
    Field("title", Text(), "at the top of its first sheet"),
    Field("language", Choice(("ko", "en")), "of the compiler's own words"),
    Field("documents", ListOf(DECLARED_DOCUMENT), "sheets to send or print"),
    Field("tables", ListOf(DECLARED_TABLE), "the records, and the lists formulas look values up in"),
    Field("assumptions", ListOf(DECLARED_ASSUMPTION), "single values a person may change: a rate, a price, a target"),
    Field("scenarios", ListOf(SCENARIO), "two or more cases to compare; each formula is written once, and Cost (After) - Cost (Before) compares them"),
    Field("views", ListOf(DECLARED_VIEW), "the summaries; what the request asks to know or see marked is a measure or total of one, never only a sentence; one more may answer what its reader asks next"),
    Field("schedules", ListOf(DECLARED_SCHEDULE), "forecasts and repayment plans"),
    Field("charts", ListOf(DECLARED_CHART), "the charts"),
    Field("notes", ListOf(Text(non_empty=True)), "what the request says a reader must know; never how the workbook works"),
))


def formula_lines() -> list[str]:
    return [
        "  names are the labels themselves, spaces included: a column of the same row, or an assumption; never a cell address",
        "  Table.Column: the value in the row of another table that matches this row by the column both have, such as Hours * Crew.Hourly rate; IFERROR(Rises.Rise, 0) where none may match",
        "  sum, count, average, min, max of Table.Column: over that table's rows that match this row, such as sum(Lines.Cost) in a table of products; of its own column: over all rows",
        "  a table of one row holds single figures: it adds up whole tables, and its columns are read by name anywhere",
        "  + - * / & ( ), if(a > b, x, y), round(x, digits), floor, min, max; previous(column, first value): the row above; previous(Reading, First reading, Meter): the row above of the same meter",
        "  across: count(Duty, \"D\", \"S\"), sum(Hours), mostPerWeek(Duty, \"D\"); longest(Duty, \"D\"): the longest run; follows(Duty, \"S\", \"D\"): how often D comes right after S",
        "  latest(End, After, Begins): the latest End of the rows After names, split by commas, as in WORKDAY(latest(End, After, Begins), 1, Holidays.Date); hours are (Finish - Start) * 24",
        "  any Excel function: LOOKUP(Sales, Tiers.From, Tiers.Rate) for a banded rate, TODAY() - Due, SUMIFS(Hours, Station, Station), where a range is a whole column and a criterion this row's value",
    ]


def sentence_lines() -> list[str]:
    return [
        "  the first answers the main question, with the figure and, for a change, its direction and size; each says a finding",
        "  every figure stands in braces; a typed one is refused, and a sentence without one belongs in notes",
        "  {Target margin}, {total(Fare)}, {lowest(Margin)}, {highest(Margin)}, {last(Closing cash)}, {sum(Table.Column)}: a figure; {whereLowest(Margin)}, {whereHighest(Margin)}, {whereFirst(Closing cash < 0)}: the row or period it stands in",
        "  {count(Margin < Target margin)} of {count()}, {which(Margin < Target margin)}: how many rows meet a comparison, and which; if none may, two whole sentences: {if(count(Margin < 0) = 0, \"No fare loses.\", count(Margin < 0) & \" fares do.\")}",
        "  a verdict too: {if(Yield >= Target yield, \"meets\", \"misses\")}",
    ]


DECLARATION_INVALID = IssueKind("DECLARATION_INVALID", ERROR, "a view, schedule, chart or expression names a table, column, dimension, measure or assumption the declaration does not have, or uses one in the wrong role", "use the names the declaration gives, a dimension where a dimension belongs and a measure where a measure belongs")
DECLARATION_REQUIRED = IssueKind("DECLARATION_REQUIRED", ERROR, "office create makes a new workbook only from a declaration of kind workbook; formulas, formats and charts are compiled from it, never written by hand", "write <title>.workbook.json with office guide create xlsx, reading an attached CSV or TSV through csvPath, and run office create <title>.xlsx <title>.workbook.json")
TYPED_SUM = IssueKind("TYPED_SUM", WARNING, "a typed figure is a sum or count of other cells and goes stale when one changes", "write it as a formula, or keep a figure the request itself gives")
HOLDS_NOTHING = IssueKind("HOLDS_NOTHING", WARNING, "a sentence names a row there is none of now, or an input changes no figure", "write the text the message gives")
COMPILED_CELLS = IssueKind("COMPILED_CELLS", ERROR, "the edit changes cells compiled from a declaration", "change the declaration and run office create again")
