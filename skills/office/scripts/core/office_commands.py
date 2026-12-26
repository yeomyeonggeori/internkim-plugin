from __future__ import annotations

from dataclasses import dataclass
import re
import shlex


BATCH_MODES = ("all", "best-effort", "stop-on-error")
WHERE_KINDS = ("formula", "error", "number", "text", "empty")
EVERY_KIND = "*"
SHELL_SPECIAL = re.compile(r"[\s'\"\\$`;&|()*?!#~]")


@dataclass(frozen=True)
class Kind:
    name: str
    label: str
    extensions: tuple[str, ...]
    summary: str
    definitions_module: str


@dataclass(frozen=True)
class Flag:
    name: str
    meaning: str
    value: str = ""
    repeatable: bool = False
    number: type | None = None
    choices: tuple[str, ...] = ()
    default: object = None

    @property
    def takes_value(self) -> bool:
        return bool(self.value)

    @property
    def destination(self) -> str:
        return self.name.removeprefix("--").replace("-", "_")


@dataclass(frozen=True)
class Verb:
    name: str
    positionals: tuple[str, ...]
    summary: str
    subject: str | None
    definitions_module: str | None = None

    @property
    def usage(self) -> str:
        return " ".join([self.name, *(f"<{positional}>" for positional in self.positionals)])


@dataclass(frozen=True)
class Route:
    verb: str
    kind: str
    module: str
    summary: str
    flags: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    label: str = ""
    needs_packages: bool = True

    @property
    def name(self) -> str:
        return self.verb if self.kind == EVERY_KIND else f"{self.verb} {self.kind}"

    @property
    def reads_its_kind(self) -> bool:
        return not self.label


@dataclass(frozen=True)
class Conversion:
    source: str
    target: str
    note: str
    module: str = "convert.convert_file"
    needs_packages: bool = True


@dataclass(frozen=True)
class Tool:
    name: str
    usage: str
    summary: str


KINDS = (
    Kind("docx", ".docx", (".docx", ".docm", ".dotx", ".dotm"), "Word documents", "doc.doc_definitions"),
    Kind("xlsx", ".xlsx", (".xlsx", ".xlsm", ".xltx", ".xltm"), "Excel workbooks", "sheet.sheet_definitions"),
    Kind("pptx", ".pptx", (".pptx", ".pptm", ".potx", ".potm"), "PowerPoint decks, as delivered", "powerpoint.definitions"),
    Kind("pdf", ".pdf", (".pdf",), "PDF files", "pdf.pdf_definitions"),
    Kind("md", ".md", (".md", ".markdown"), "Markdown, the source a document is written in", "doc.doc_definitions"),
    Kind("csv", ".csv .tsv", (".csv", ".tsv"), "delimited rows", "sheet.sheet_definitions"),
    Kind("slides", "outline.json", (".html", ".htm"), "a deck's outline.json, or the folder holding it", "deck.deck_definitions"),
    Kind("page", ".html", (".html", ".htm"), "one to a few printed pages people look at, such as a poster, a flyer or a datasheet, designed in HTML with its own CSS", "page.page_definitions"),
    Kind("look", "look.json", (".look.json",), "what a file looks like: the values taken from its subject, from which every color, size and space is derived", "look.look_definitions"),
    Kind("form", "a form", (".json",), "company forms and contracts, named <jurisdiction>/<form> such as kr/quote", "paperwork.paperwork_definitions"),
    Kind("schema", "a schema", (".schema.json",), "a document schema: the given fields a request fills, the values the runtime knows, the values merge derives, and the layout; bundled ones are named like kr/quote or report", "schemas.schema_definitions"),
)

FLAGS = (
    Flag("--output", "write the result to this copy and leave the file as it was", "PATH"),
    Flag("--dry-run", "check and plan every operation, report the changes, and write nothing"),
    Flag("--mode", "all (default) writes the batch whole or not at all; best-effort writes every operation that applies and reports the others; stop-on-error writes the operations before the first that does not apply", "MODE", choices=BATCH_MODES, default=BATCH_MODES[0]),
    Flag("--track", "write text, paragraph, row and block edits as tracked changes others can accept or reject"),
    Flag("--author", "author of tracked changes", "NAME"),
    Flag("--allow-loss", "save even when content the editor cannot carry, such as form controls, would be dropped"),
    Flag("--blank", "a claim path from the file's snapshot to leave blank when the file is made again from that snapshot; repeat for each; the host passes these, never the model", "PATH", repeatable=True),
    Flag("--replace", "PATH=TEXT: a claim path from the file's snapshot and the text it takes when the file is made again from that snapshot; repeat for each; the host passes these, never the model", "PATH=TEXT", repeatable=True),
    Flag("--required-text", "a source fact that must appear, matched whole, commas included; repeat the flag for each fact", "TEXT", repeatable=True),
    Flag("--forbidden-text", "text that must not appear, such as an unsupported claim; repeat for each", "TEXT", repeatable=True),
    Flag("--slide-count", "the slide count the user asked for; a different count is an error", "N", number=int),
    Flag("--template", "a company's own .pptx or .potx to set the deck on: its layouts, logo, colors and fonts instead of a look; kept in the deck's folder as template.pptx, so later builds need no flag", "PATH"),
    Flag("--minimum-pages", "the fewest pages the file may have", "N", number=int),
    Flag("--maximum-pages", "the most pages the file may have", "N", number=int),
    Flag("--minimum-text-length", "the fewest characters of extractable text", "N", number=int),
    Flag("--required-font", "text that some embedded font's name must contain", "NAME"),
    Flag("--pages", "pages to use, such as 2,4-6; a deck's pages are its slides", "PAGES"),
    Flag("--start", "the first item to show: a block index from 0, or a page number from 1", "N", number=int),
    Flag("--limit", "the most items to show: blocks, pages or rows", "N", number=int),
    Flag("--sheet", "only this sheet", "NAME"),
    Flag("--range", "a range such as A1:F40; default the whole sheet", "RANGE"),
    Flag("--columns", "only these columns of the range, such as A,C:E", "COLUMNS"),
    Flag("--where", "list only the cells that hold a formula, an error, a number, text, or nothing", "KIND", choices=WHERE_KINDS),
    Flag("--stats", "per column: its header, value types, and count, min, max, sum and mean of the numbers"),
    Flag("--formats", "each formatted cell's number format, font, fill, border and alignment, with column widths and row heights"),
    Flag("--revisions", "list every tracked change with its id, type, author, date, block and text"),
    Flag("--styles", "also list every paragraph and table style name the document defines"),
    Flag("--detail", "add each paragraph's runs with where every style value comes from, fills, outlines, crops and animated shape ids"),
    Flag("--ocr", "read pages that have no text layer from their image by OCR"),
    Flag("--password", "the password that opens the PDF, when it has one", "PASSWORD"),
    Flag("--output-directory", "where the images go; default <name>-preview beside the file", "DIRECTORY"),
    Flag("--no-preview", "measure only, without drawing the pages"),
    Flag("--scale", "pixels per point; 1 is 72 dpi", "N", number=float),
    Flag("--look", "a look.json another file already has, so the two look alike; default <output stem>.look.json beside the output, written there when it is missing", "PATH"),
    Flag("--font", "the one font family of the file, only when the person asked for it by name", "NAME"),
    Flag("--font-size", "body size in points, only when the person asked for it", "N", number=float),
    Flag("--font-path", "a font file to draw a .pdf with instead of the shipped one; a Bold file beside it is used for bold", "PATH"),
    Flag("--count", "how many candidates to save", "N", number=int),
)
FLAGS_BY_NAME = {flag.name: flag for flag in FLAGS}
BATCH_FLAGS = ("--output", "--dry-run", "--mode")
TEXT_FLAGS = ("--required-text", "--forbidden-text")

POSITIONALS = {
    "output": "the file to write; its extension names the format",
    "source": "what the new file is made from",
    "file": "the file",
    "operations": "a JSON file holding the list of operations",
    "template": "a .docx, .xlsx or .pptx with {{ placeholders }}, or a bundled form such as kr/quote",
    "values": "a JSON object holding each placeholder's value",
    "input": "the file to convert",
    "query": "a concrete English scene, such as \"harbor cranes at dawn\"; one or two words find more",
}

VERBS = (
    Verb("create", ("output", "source"), "make a new file; the source decides how", "source"),
    Verb("read", ("file",), "list what a file holds, with the indexes apply takes", "file"),
    Verb("apply", ("file", "operations"), "apply a batch of edits, whole or not at all unless --mode says otherwise", "file"),
    Verb("merge", ("template", "values", "output"), "fill a template's {{ placeholders }}, or a bundled form, from a values file", "template"),
    Verb("check", ("file",), "find what is wrong with a file before it is delivered", "file"),
    Verb("render", ("file",), "draw page images and a contact sheet to look at; never a deliverable", "file"),
    Verb("convert", ("input", "output"), "turn a file into another format; the two extensions pick the route", "input", "convert.convert_definitions"),
    Verb("image", ("query", "output"), "download up to three public-domain photos for an English search query", None, "deck.deck_definitions"),
)

ROUTES = (
    Route("create", "md", "doc.export_document", "a document written in Markdown, the usual way to make one", ("--look", "--font", "--font-size", "--font-path"), (".docx", ".pdf", ".html")),
    Route("create", "slides", "deck.build_deck", "a deck: checked first, then drawn, with a verdict and review images", ("--slide-count", "--template", "--blank", "--replace") + TEXT_FLAGS, (".pdf", ".pptx", ".html")),
    Route("create", "page", "page.create_page", "a printed page you design in HTML and its own CSS, each <section> in <body> one page: checked as it is drawn, with an image of each", TEXT_FLAGS, (".pdf",)),
    Route("create", "docx", "doc.create_docx", "exact page setup and column widths", ("--look",), (".docx",), label="JSON spec"),
    Route("create", "xlsx", "sheet.create_xlsx", "a new workbook compiled from its declaration: typed source tables, views, forecasts and charts; formulas, formats, chart ranges and page setup are written for you", ("--look", "--blank", "--replace"), (".xlsx",), label="workbook declaration"),
    Route("create", "pdf", "pdf.create_pdf", "sections and tables placed on the page", ("--look",), (".pdf",), label="JSON spec"),
    Route("create", "csv", "convert.import_table", "the table printed with typed cells under its header; a new .xlsx is refused, because a workbook is compiled from a declaration whose table reads the file through csvPath", outputs=(".xlsx", ".pdf")),
    Route("read", "docx", "doc.read_docx", "blocks, headers, footers, comments, charts and tracked changes by index", ("--start", "--limit", "--revisions", "--styles")),
    Route("read", "xlsx", "sheet.read_xlsx", "sheets, charts and features; a range's values, formulas, stats or formats", ("--sheet", "--range", "--columns", "--limit", "--where", "--stats", "--formats")),
    Route("read", "pptx", "powerpoint.read_pptx", "each slide's shapes with index, box, text and style, tables, charts and notes", ("--pages", "--detail")),
    Route("read", "pdf", "pdf.read_pdf", "text and tables by page, page sizes, and which pages are scans", ("--start", "--limit", "--ocr", "--password")),
    Route("apply", "docx", "doc.apply_docx", "text, blocks, tables, pictures, styles, sections, comments and tracked changes", BATCH_FLAGS + ("--track", "--author")),
    Route("apply", "xlsx", "sheet.apply_xlsx", "cells, formulas, formats, rules, rows, sheets, charts and pivots", BATCH_FLAGS + ("--allow-loss",)),
    Route("apply", "pptx", "powerpoint.apply_pptx", "text, shapes, tables, charts and slides, reporting the layout problems left", BATCH_FLAGS),
    Route("apply", "pdf", "pdf.apply_pdf", "section pages appended at the end", BATCH_FLAGS + ("--password",)),
    Route("merge", "docx", "doc.merge_docx", "a filled .docx; a paragraph or row naming a list repeats per item"),
    Route("merge", "xlsx", "sheet.merge_xlsx", "a filled .xlsx; a cell that is one placeholder takes the value's type"),
    Route("merge", "pptx", "powerpoint.merge_pptx", "a filled .pptx"),
    Route("merge", "schema", "schemas.merge_schema", "a document drawn from a schema and its given values, with the runtime's known values and the derived ones", ("--look", "--blank", "--replace"), (".pdf", ".docx", ".html", ".xlsx"), label="<schema>"),
    Route("merge", "form", "paperwork.merge_form", "a form on letterhead to .pdf, or a contract to .docx", outputs=(".pdf", ".docx"), label="<jurisdiction>/<form>"),
    Route("check", "docx", "doc.check_docx", "placeholders, references, contents list, fonts, pictures, comments, layout, required text", TEXT_FLAGS),
    Route("check", "xlsx", "sheet.check_xlsx", "formula errors, broken names, numbers stored as text, wide numbers, frozen headers, filters and required text", TEXT_FLAGS),
    Route("check", "pdf", "pdf.check_pdf", "pages, extractable text, text that draws nothing, embedded fonts and required text", TEXT_FLAGS + ("--minimum-pages", "--maximum-pages", "--minimum-text-length", "--required-font", "--password")),
    Route("check", "pptx", "powerpoint.check_pptx", "text overflowing, shapes off the slide and overlaps, slide count and required text, with slide images", ("--slide-count",) + TEXT_FLAGS + ("--pages", "--output-directory", "--no-preview")),
    Route("check", "slides", "deck.check_deck", "a deck's outline, with every page placed and measured", ("--slide-count", "--template") + TEXT_FLAGS),
    Route("check", "form", "paperwork.check_form", "a form's row amounts, totals, tax and amount in words, and a contract's terms and clauses, never rewriting it", label="form values", needs_packages=False),
    Route("render", "docx", "doc.render_docx", "pages as Word lays them out, with a PDF", ("--output-directory",)),
    Route("render", "xlsx", "sheet.render_xlsx", "each sheet as printed pages, with a PDF", ("--sheet", "--output-directory")),
    Route("render", "pdf", "pdf.render_pdf", "the pages as they are", ("--pages", "--scale", "--output-directory", "--password")),
    Route("render", "pptx", "powerpoint.render_pptx", "the slides as PowerPoint draws them", ("--pages", "--output-directory")),
    Route("convert", EVERY_KIND, "convert.convert_file", "", ("--sheet", "--ocr", "--password")),
    Route("image", EVERY_KIND, "deck.fetch_image", "saved as <output>, then <output stem>-2 and -3, each with its licence and source", ("--count",)),
)

CONVERSIONS = (
    Conversion("docx", "pdf", "each page as render lays it out: page size, margins, styles, tables, pictures, headers and footers"),
    Conversion("docx", "md", "final text with tracked changes accepted; images saved beside the output; comments, notes, fields and layout dropped"),
    Conversion("docx", "html", "one self-contained page; the same content as docx to md"),
    Conversion("xlsx", "pdf", "each visible sheet as render prints it: print area, scaling, number formats, fills, borders and charts"),
    Conversion("xlsx", "csv", "cached values; one file per sheet unless --sheet picks one; UTF-8 with BOM so Excel reads Korean"),
    Conversion("xlsx", "tsv", "the same as xlsx to csv, tab-separated"),
    Conversion("pptx", "pdf", "each slide as render draws it: shapes, text, pictures, tables and charts"),
    Conversion("pdf", "docx", "text PDFs only: paragraphs, headings by font size, lists, tables drawn with lines or laid out in aligned columns, images and two-column reading order; page layout is reflowed"),
    Conversion("pdf", "md", "the same content as pdf to docx"),
    Conversion("pdf", "xlsx", "each table, drawn with lines or laid out in aligned columns, as a sheet; a table whose header repeats on the next page continues; numbers, percents and dates typed; text outside tables is left out"),
    Conversion("pdf", "pptx", "one slide per page at the page's size: text lines as text boxes, tables as tables, images as pictures; a page with drawn shapes or no text becomes one picture with its text in the notes"),
    Conversion("html", "docx", "headings, paragraphs, lists, tables, bold, italic, links and images"),
    Conversion("html", "md", "the same content as html to docx"),
    Conversion("html", "pdf", "the same content as html to docx, laid out as a document; the page's own CSS and scripts are not applied, which office create <name>.pdf <page>.html does"),
    Conversion("html", "html", "a delivered deck .html back to the small slides.html it was built from: the kit, viewer and vendored fonts removed, inlined images and fonts pointing at their files again", "deck.restore_source", needs_packages=False),
    Conversion("docx", "json", "a company form's schema: each empty cell beside or under a label becomes a field, and a table of empty numbered rows a list; name the output <form>.schema.json and set each field's type once", "schemas.derive_form"),
    Conversion("xlsx", "json", "the same as docx to json, for a form kept as a workbook", "schemas.derive_form"),
    Conversion("xls", "xlsx", "values, dates and merged cells; formulas kept as their values; fonts, colors, borders and widths dropped"),
    Conversion("ods", "xlsx", "the same as xls to xlsx"),
    Conversion("xlsb", "xlsx", "the same as xls to xlsx; formulas kept as their saved values"),
)
EXTENSION_ALIASES = {"markdown": "md", "htm": "html", "xlsm": "xlsx"}

TOOLS = (
    Tool("guide", "guide [reference] | [verb] [kind] [operation]", "print a reference whole, or what a verb or kind takes: fields, operations, rules and issue codes"),
    Tool("setup", "setup", "install the Python environment, the renderer and the OCR engine into the skill, about 450 MB on disk; nothing else installs anything"),
    Tool("python", "python <script.py> [arguments]", "run a task-local Python script with the office packages"),
    Tool("delivery-check", "delivery-check <file>", "judge a file about to be delivered against the task and blank what nothing supports; the host runs it on every delivery, never the model"),
)


def command_text(words: list[str]) -> str:
    return " ".join(shlex.quote(word) if not word or SHELL_SPECIAL.search(word) else word for word in words)


def find_verb(name: str) -> Verb | None:
    return next((verb for verb in VERBS if verb.name == name), None)


def find_kind(name: str) -> Kind | None:
    return next((kind for kind in KINDS if kind.name == name), None)


def find_route(verb_name: str, kind_name: str) -> Route | None:
    return next((route for route in ROUTES if route.verb == verb_name and route.kind in (kind_name, EVERY_KIND)), None)


def verb_routes(verb_name: str) -> list[Route]:
    return [route for route in ROUTES if route.verb == verb_name]


def kind_routes(kind_name: str) -> list[Route]:
    return [route for route in ROUTES if route.kind == kind_name]


def route_label(route: Route) -> str:
    if route.label:
        return route.label
    kind = find_kind(route.kind)
    return kind.label if kind else route.verb


def normalized_extension(extension: str) -> str:
    lowered = extension.lower().lstrip(".")
    return EXTENSION_ALIASES.get(lowered, lowered)


def find_conversion(source: str, target: str) -> Conversion | None:
    return next((conversion for conversion in CONVERSIONS if (conversion.source, conversion.target) == (source, target)), None)


def conversion_sources() -> list[str]:
    return list(dict.fromkeys(conversion.source for conversion in CONVERSIONS))


def conversion_targets(source: str) -> list[str]:
    return [conversion.target for conversion in CONVERSIONS if conversion.source == source]


def definitions_modules() -> list[str]:
    modules = [kind.definitions_module for kind in KINDS] + [verb.definitions_module for verb in VERBS if verb.definitions_module]
    return list(dict.fromkeys(modules))
