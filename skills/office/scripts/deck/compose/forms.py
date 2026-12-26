from __future__ import annotations

from dataclasses import dataclass
import unicodedata

from core.office_schema import AnyOf, Choice, Field, ListOf, Number, Record, Shape, Text


WIDE_CHARACTER_WIDTH = 1.7
SHOWS = ("change", "ranking", "share")
CUTS = ("side", "round")


def written_width(text: str) -> float:
    return sum(WIDE_CHARACTER_WIDTH if unicodedata.east_asian_width(character) in "WF" else 1.0 for character in text)


@dataclass(frozen=True)
class TextLimit:
    latin: int

    @property
    def korean(self) -> int:
        return int(self.latin / WIDE_CHARACTER_WIDTH)

    def is_exceeded_by(self, text: str) -> bool:
        return written_width(text) > self.latin

    def __str__(self) -> str:
        return f"{self.latin} Latin or {self.korean} Korean characters"


@dataclass(frozen=True)
class ItemCount:
    least: int
    most: int
    advice: str

    def __str__(self) -> str:
        return f"{self.least} to {self.most}"


TEXT_LIMITS = {name: TextLimit(latin) for name, latin in {
    "title": 64, "lead": 170, "meta": 80, "caveat": 170, "notes": 600, "head": 56, "text": 190,
    "value": 16, "label": 48, "when": 28, "cell": 64, "reading": 200, "space": 48,
}.items()}

WORDS, REQUIRED_WORDS = Text(), Text(non_empty=True)
QUANTITY = AnyOf((Number(), REQUIRED_WORDS), "a number")
CELLS = ListOf(AnyOf((WORDS, Number()), "text"))

POINT = Record("point", "a fact and what it means", (Field("head", REQUIRED_WORDS, "the fact, or its name", required=True), Field("text", WORDS, "what it means or what follows from it")))
FIGURE = Record("figure", "a number that carries the page", (
    Field("value", QUANTITY, "one number with its unit, as it is read", required=True),
    Field("label", REQUIRED_WORDS, "what it measures", required=True),
    Field("text", WORDS, "what it means"),
))
TABLE = Record("table", "things compared on the same points", (
    Field("columns", CELLS, "the column heads", required=True),
    Field("rows", ListOf(CELLS), "one cell per column", required=True),
    Field("total", CELLS, "the row that adds up"),
    Field("mark", WORDS, "the first cell of the row the title is about"),
    Field("choice", WORDS, "the column the deck recommends"),
    Field("reading", WORDS, "what the table shows"),
))
SERIES = Record("series", "one line of values", (Field("name", WORDS, "whose values these are"), Field("values", ListOf(QUANTITY), "one per label", required=True)))
CHART = Record("chart", "values whose shape is the point", (
    Field("shows", Choice(SHOWS), "what the values show", required=True),
    Field("unit", WORDS, "the unit of every value"),
    Field("labels", CELLS, "one per value", required=True),
    Field("series", ListOf(SERIES), "one or more lines of values", required=True),
    Field("highlight", WORDS, "the label the title is about"),
    Field("reading", WORDS, "the sentence that says what the shape means"),
))
STEP = Record("step", "something that happens in its turn", (Field("when", WORDS, "a date, a time or a duration"), *POINT.fields))
POSITION = Record("position", "a place on the line", (Field("label", REQUIRED_WORDS, "its name", required=True), Field("at", QUANTITY, "how far along it is", required=True)))
LAYER = Record("layer", "one layer of a thing cut open", (*POINT.fields, Field("size", QUANTITY, "how thick it is")))
DRAWING = Record("drawing", "what leads to what, places at measured distances, or a thing cut open", (
    Field("links", ListOf(ListOf(REQUIRED_WORDS)), "pairs of names, from and to"),
    Field("positions", ListOf(POSITION), "places at measured distances"),
    Field("layers", ListOf(LAYER), "its layers, from the top down or from the outside in"),
    Field("cut", Choice(CUTS), "how the thing is cut open"),
    Field("unit", WORDS, "the unit of the positions or the sizes"),
    Field("accent", WORDS, "the one part the page is about"),
    Field("reading", WORDS, "what the drawing shows, in a sentence"),
))


@dataclass(frozen=True)
class Form:
    name: str
    shape: Shape
    count: ItemCount | None = None


FORMS = {form.name: form for form in (
    Form("points", ListOf(POINT), ItemCount(2, 6, "group them, or split the page")),
    Form("figures", ListOf(FIGURE), ItemCount(1, 4, "keep the ones the title needs; a longer list of numbers is a table")),
    Form("table", TABLE),
    Form("chart", CHART),
    Form("steps", ListOf(STEP), ItemCount(3, 6, "join steps that happen together, or split the page where the work changes hands")),
    Form("drawing", DRAWING),
    Form("asks", ListOf(POINT), ItemCount(1, 3, "ask for what this audience can decide now")),
)}
TABLE_COLUMNS = ItemCount(2, 6, "keep the columns the title needs")
TABLE_ROWS = ItemCount(2, 40, "keep the rows the title needs, or split the page by group")
CHART_LABELS = ItemCount(3, 12, "two values are figures; more than twelve are a table")
CHART_SERIES = ItemCount(1, 4, "chart the ones the title is about and join the rest as one")
DRAWING_PARTS = ItemCount(2, 9, "keep the parts the title is about")
LAYERS = ItemCount(2, 6, "join layers the title does not tell apart")

PAGE = Record("page", "what one page holds", (
    Field("title", REQUIRED_WORDS, "what the page proves, in a sentence", required=True),
    Field("lead", WORDS, "one sentence the title needs"),
    Field("meta", WORDS, "on the cover, who and when"),
    *(Field(form.name, form.shape, form.shape.label) for form in FORMS.values()),
    Field("photo", WORDS, "a listed path"),
    Field("space", WORDS, "what a person will add to the page by hand"),
    Field("caveat", WORDS, "a limit, an assumption, how a number was measured"),
    Field("notes", WORDS, "what the speaker says beyond the page"),
))
OUTLINE = Record("outline", "the whole deck", (
    Field("pages", ListOf(PAGE, non_empty=True), "the pages in order", required=True),
    Field("seconds", Number(minimum=1), "how long each slide stays before the show moves on by itself"),
))


@dataclass(frozen=True)
class Item:
    head: str
    text: str = ""
    when: str = ""


@dataclass(frozen=True)
class Figure:
    value: str
    label: str
    text: str = ""


@dataclass(frozen=True)
class TablePart:
    number: int
    count: int
    places: range

    @property
    def sign(self) -> str:
        return f"({self.number}/{self.count})"

    @property
    def is_last(self) -> bool:
        return self.number == self.count


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    total: tuple[str, ...] = ()
    mark: str = ""
    choice: str = ""
    reading: str = ""
    part: TablePart | None = None

    @property
    def every_row(self) -> tuple[tuple[str, ...], ...]:
        return (*self.rows, self.total) if self.total else self.rows

    @property
    def shown_places(self) -> range:
        return self.part.places if self.part else range(len(self.every_row))


@dataclass(frozen=True)
class Series:
    name: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class Chart:
    shows: str
    labels: tuple[str, ...]
    series: tuple[Series, ...]
    unit: str = ""
    highlight: str = ""
    reading: str = ""


@dataclass(frozen=True)
class Position:
    label: str
    at: str


@dataclass(frozen=True)
class Layer(Item):
    size: str = ""


@dataclass(frozen=True)
class Drawing:
    links: tuple[tuple[str, ...], ...] = ()
    positions: tuple[Position, ...] = ()
    layers: tuple[Layer, ...] = ()
    cut: str = ""
    unit: str = ""
    accent: str = ""
    reading: str = ""

    @property
    def parts(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(name for link in self.links for name in link)) or tuple(position.label for position in self.positions) or tuple(layer.head for layer in self.layers)


Body = tuple[Item, ...] | tuple[Figure, ...] | Table | Chart | Drawing | None


@dataclass(frozen=True)
class Page:
    title: str
    lead: str = ""
    meta: str = ""
    form: str = ""
    body: Body = None
    photo: str = ""
    space: str = ""
    caveat: str = ""
    notes: str = ""

    @property
    def part_sign(self) -> str:
        return self.body.part.sign if isinstance(self.body, Table) and self.body.part else ""

    @property
    def written_title(self) -> str:
        return " ".join(filter(None, (self.title, self.part_sign)))

    @property
    def holds_more_than_words(self) -> bool:
        return bool(self.form or self.photo or self.space or self.caveat)

    @property
    def said_beside_the_title(self) -> tuple[str, ...]:
        return tuple(filter(None, (self.lead, self.meta)))


@dataclass(frozen=True)
class Outline:
    pages: tuple[Page, ...]

    @property
    def title(self) -> str:
        return self.pages[0].title


def written(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "" if value is None else str(value).strip()


def cells(values: object) -> tuple[str, ...]:
    return tuple(written(value) for value in values or ())


def words(fields: dict, *names: str) -> dict[str, str]:
    return {name: written(fields.get(name)) for name in names}


def items(entries: list[dict]) -> tuple[Item, ...]:
    return tuple(Item(**words(entry, "head", "text", "when")) for entry in entries)


BODY_READERS = {
    "points": items,
    "steps": items,
    "asks": items,
    "figures": lambda entries: tuple(Figure(**words(entry, "value", "label", "text")) for entry in entries),
    "table": lambda fields: Table(cells(fields["columns"]), tuple(cells(row) for row in fields["rows"]), cells(fields.get("total")), **words(fields, "mark", "choice", "reading")),
    "chart": lambda fields: Chart(labels=cells(fields["labels"]), series=tuple(Series(written(entry.get("name")), cells(entry["values"])) for entry in fields["series"]), **words(fields, "shows", "unit", "highlight", "reading")),
    "drawing": lambda fields: Drawing(links=tuple(cells(link) for link in fields.get("links") or ()), positions=tuple(Position(**words(entry, "label", "at")) for entry in fields.get("positions") or ()), layers=tuple(Layer(**words(entry, "head", "text", "size")) for entry in fields.get("layers") or ()), **words(fields, "cut", "unit", "accent", "reading")),
}


def named_forms(fields: dict) -> list[str]:
    return [name for name in FORMS if fields.get(name)]


def page_of(fields: dict) -> Page:
    form = next(iter(named_forms(fields)), "")
    body = BODY_READERS[form](fields[form]) if form else None
    return Page(form=form, body=body, **words(fields, "title", "lead", "meta", "photo", "space", "caveat", "notes"))


def outline_of(document: dict) -> Outline:
    return Outline(tuple(page_of(fields) for fields in document["pages"]))
